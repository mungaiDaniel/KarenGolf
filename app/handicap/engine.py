"""
app/handicap/engine.py

WHS 2024 Mathematical Engine — Karen Country Club Junior Golf Platform
======================================================================

This file contains ONLY pure Python functions.
  - NO Flask imports
  - NO SQLAlchemy imports
  - NO database calls
  - NO HTTP logic

It is the single source of truth for all WHS 2024 handicap mathematics.
Every other module that needs handicap math imports from here.

The scorecard controller calls these functions after a round is submitted
to verify the score differential and recalculate the handicap index.
The database has NO trigger for handicap math — this engine has exclusive
authority over all WHS calculations.

Formulas implemented per R&A / USGA 2024 Rules of Handicapping:
  Section 3.1  — Net Double Bogey score cap
  Section 5.1  — Score Differential
  Section 5.2  — Handicap Index Calculation (Best N of 20)
  Section 5.3  — Course Handicap
  Section 5.4  — Playing Conditions Calculation (PCC)
  Section 5.6  — Expected Score scaling for incomplete rounds
  Section 6.1  — Course Handicap
  Section 6.2  — Playing Handicap with format allowances

Dependencies:
  numpy   — sorting and averaging differential arrays
  decimal — financial-grade precision for ratings and differentials
  math    — floor() for WHS truncation rules (truncate ≠ round)

CHANGES FROM PREVIOUS VERSION:
  FIX 1 — calculate_pcc: baseline check changed to 'is not None'
           (0.0 course average was being ignored as falsy)
  FIX 2 — calculate_pcc: std_dev now used in PCC scaling logic
  FIX 3 — process_round: format_type validated directly against
           ALLOWANCES dict, not via a side-effect function call
  FIX 4 — detect_scoring_anomalies: expected_per_hole now used
           in the actual vs expected comparison
  FIX 5 — imports: removed unused ROUND_DOWN import
  FIX 6 — calculate_pcc: PCC=3 threshold corrected to >= 3.0
  FIX 7 — hole_scores dict: hole_number added to NDB cap docstring
           so controllers know to always include it
"""

import math
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Dict, Optional

import numpy as np


# ─────────────────────────────────────────────────────────────────────────────
#  WHS CONSTANTS
#  Fixed values defined by R&A / USGA Rules of Handicapping.
#  Do not change without a corresponding WHS rule change.
# ─────────────────────────────────────────────────────────────────────────────

# Standard slope of a course of average difficulty.
# All differentials are normalised against this value.
STANDARD_SLOPE = 113

# Neutral course rating for Expected Score calculations (WHS 5.6)
NEUTRAL_COURSE_RATING = Decimal('72.0')

# WHS 2024 intercept multiplier for Expected Score
EXPECTED_SCORE_MULTIPLIER = Decimal('1.04')

# Maximum Handicap Index (WHS Rule 5.3)
MAX_HANDICAP_INDEX = Decimal('54.0')

# PCC adjustment range
PCC_MIN = -1
PCC_MAX =  3

# Format allowances for Playing Handicap (WHS 6.2)
ALLOWANCES: Dict[str, Decimal] = {
    'strokeplay_competition': Decimal('0.95'),
    'strokeplay_casual'     : Decimal('1.00'),
    'stableford'            : Decimal('0.95'),
    'match_play'            : Decimal('1.00'),
}

# ─────────────────────────────────────────────────────────────────────────────
#  SLIDING SCALE — Best N differentials per round count
#  Per WHS 2024 Rules of Handicapping, Table 1
# ─────────────────────────────────────────────────────────────────────────────

WHS_SLIDING_SCALE: List[Dict] = [
    {'min_rounds':  1, 'max_rounds':  3, 'use_best': 1, 'adjustment': Decimal('-2.0')},
    {'min_rounds':  4, 'max_rounds':  4, 'use_best': 1, 'adjustment': Decimal('-1.0')},
    {'min_rounds':  5, 'max_rounds':  5, 'use_best': 1, 'adjustment': Decimal('0.0')},
    {'min_rounds':  6, 'max_rounds':  6, 'use_best': 2, 'adjustment': Decimal('-1.0')},
    {'min_rounds':  7, 'max_rounds':  8, 'use_best': 2, 'adjustment': Decimal('0.0')},
    {'min_rounds':  9, 'max_rounds':  9, 'use_best': 3, 'adjustment': Decimal('-1.0')},
    {'min_rounds': 10, 'max_rounds': 11, 'use_best': 3, 'adjustment': Decimal('0.0')},
    {'min_rounds': 12, 'max_rounds': 12, 'use_best': 4, 'adjustment': Decimal('-1.0')},
    {'min_rounds': 13, 'max_rounds': 14, 'use_best': 4, 'adjustment': Decimal('0.0')},
    {'min_rounds': 15, 'max_rounds': 16, 'use_best': 5, 'adjustment': Decimal('0.0')},
    {'min_rounds': 17, 'max_rounds': 18, 'use_best': 6, 'adjustment': Decimal('0.0')},
    {'min_rounds': 19, 'max_rounds': 19, 'use_best': 7, 'adjustment': Decimal('0.0')},
    {'min_rounds': 20, 'max_rounds': 99, 'use_best': 8, 'adjustment': Decimal('0.0')},
]


# ─────────────────────────────────────────────────────────────────────────────
#  HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _to_decimal(value) -> Decimal:
    """
    Safely convert int, float, or string to Decimal.
    Decimal(str(value)) avoids float binary precision errors.
    e.g. Decimal(71.2) = 71.19999... but Decimal('71.2') = 71.2 exactly.
    """
    return Decimal(str(value))


def _validate_format_type(format_type: str) -> None:
    """
    FIX 3 — Validate format_type directly against ALLOWANCES dict.
    Raises ValueError with a clear message listing valid options.
    Called by process_round() and calculate_playing_handicap().
    """
    if format_type not in ALLOWANCES:
        valid = ', '.join(ALLOWANCES.keys())
        raise ValueError(
            f"Invalid format_type '{format_type}'. "
            f"Must be one of: {valid}"
        )


# ─────────────────────────────────────────────────────────────────────────────
#  1. ROUND VALIDITY CHECK  (WHS 5.1)
# ─────────────────────────────────────────────────────────────────────────────

def is_qualifying_round(holes_played: int) -> bool:
    """
    Returns True if the round qualifies for handicap purposes.
    Minimum 9 holes required. Rounds under 9 are saved as practice only.

    Args:
        holes_played: number of holes completed (1–18)

    Returns:
        True  if holes_played >= 9
        False if holes_played <  9
    """
    return holes_played >= 9


# ─────────────────────────────────────────────────────────────────────────────
#  2. EXPECTED SCORE  (WHS 5.6)
#
#  For incomplete rounds (9–17 holes), fills in the missing holes
#  statistically based on the player's Handicap Index.
#
#  Formula:
#    Expected = (holes_remaining / 18) * (72 + (hcp_index * 1.04))
# ─────────────────────────────────────────────────────────────────────────────

def calculate_expected_score(
    hcp_index:       float,
    holes_remaining: int,
) -> Decimal:
    """
    Calculate the Expected Score contribution for unplayed holes.

    Args:
        hcp_index:       player's current Handicap Index (e.g. 15.4)
        holes_remaining: holes NOT played (18 - holes_played)

    Returns:
        Decimal: expected score for missing holes, rounded to 1dp.

    Example:
        Index=15.4, 9 holes missing:
        Expected = (9/18) * (72 + (15.4 * 1.04))
                 = 0.5   * 88.016
                 = 44.0
    """
    index_d     = _to_decimal(hcp_index)
    remaining_d = _to_decimal(holes_remaining)

    ratio          = remaining_d / Decimal('18')
    expected_value = ratio * (
        NEUTRAL_COURSE_RATING + (index_d * EXPECTED_SCORE_MULTIPLIER)
    )

    return expected_value.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)


# ─────────────────────────────────────────────────────────────────────────────
#  3. NET DOUBLE BOGEY CAP  (WHS 3.1)
#
#  Caps each hole score at: par + 2 + strokes_received_on_that_hole
#  Prevents one bad hole from destroying a junior's differential.
#
#  FIX 7: hole_scores dict MUST include hole_number so controllers
#  can build the same structure for both this function and
#  detect_scoring_anomalies(). Required keys:
#    hole_number, strokes, par, stroke_index
# ─────────────────────────────────────────────────────────────────────────────

def apply_net_double_bogey_cap(
    hole_scores:     List[Dict],
    course_handicap: int,
) -> int:
    """
    Apply the Net Double Bogey (NDB) cap to each hole and return
    the adjusted gross score.

    Each hole in hole_scores must be a dict with:
        hole_number  : int  — hole number 1–18 (for audit trail)
        strokes      : int  — actual strokes taken
        par          : int  — hole par (3/4/5)
        stroke_index : int  — hole difficulty rank 1–18

    Args:
        hole_scores:     list of hole dicts (see above)
        course_handicap: player's course handicap (strokes received total)

    Returns:
        int: adjusted gross score after NDB cap per hole.

    Example:
        Par 4, stroke_index=1, course_handicap=18 → receives 1 stroke
        NDB = 4 + 2 + 1 = 7
        Player took 10 → capped at 7
    """
    adjusted_total = 0

    for hole in hole_scores:
        strokes      = int(hole['strokes'])
        par          = int(hole['par'])
        stroke_index = int(hole['stroke_index'])

        # Strokes received on this specific hole
        strokes_received = 0
        if course_handicap >= stroke_index:
            strokes_received = 1
        # High handicap players (CH > 18) receive 2 strokes on some holes
        if course_handicap >= (stroke_index + 18):
            strokes_received = 2

        ndb_cap = par + 2 + strokes_received
        adjusted_total += min(strokes, ndb_cap)

    return adjusted_total


# ─────────────────────────────────────────────────────────────────────────────
#  4. SCORE DIFFERENTIAL  (WHS 5.1)
#
#  Core WHS formula. Normalises score against course difficulty.
#
#  Formula:
#    Differential = (113 / slope) * (adjusted_gross - course_rating - PCC)
#
#  For 9–17 holes: adjusted_gross = gross + expected_score(missing_holes)
#  For 18 holes:   adjusted_gross = gross
#  For < 9 holes:  raises ValueError
# ─────────────────────────────────────────────────────────────────────────────

def calculate_score_differential(
    gross_score:   int,
    holes_played:  int,
    hcp_index:     float,
    course_rating: float,
    slope_rating:  int,
    pcc:           int = 0,
) -> Decimal:
    """
    Calculate the WHS 2024 Score Differential for a round.

    Args:
        gross_score:   strokes taken (after NDB cap applied by controller)
        holes_played:  holes completed (must be >= 9)
        hcp_index:     current Handicap Index (e.g. 15.4)
        course_rating: tee's WHS course rating (e.g. 71.2)
        slope_rating:  tee's WHS slope rating (55–155)
        pcc:           Playing Conditions Calculation (-1 to +3), default 0

    Returns:
        Decimal: score differential rounded to 1 decimal place.

    Raises:
        ValueError: holes_played < 9, slope out of range, pcc out of range

    Example (18 holes):
        gross=85, holes=18, CR=71.2, SR=128, PCC=0
        Differential = (113/128) * (85 - 71.2 - 0) = 12.2
    """
    if not is_qualifying_round(holes_played):
        raise ValueError(
            f"Only {holes_played} holes played. "
            f"Minimum 9 required for a qualifying round."
        )

    if not (55 <= slope_rating <= 155):
        raise ValueError(
            f"slope_rating {slope_rating} outside valid WHS range (55–155)."
        )

    if not (PCC_MIN <= pcc <= PCC_MAX):
        raise ValueError(
            f"PCC value {pcc} outside valid range ({PCC_MIN} to {PCC_MAX})."
        )

    gross_d = _to_decimal(gross_score)
    cr_d    = _to_decimal(course_rating)
    slope_d = _to_decimal(slope_rating)
    pcc_d   = _to_decimal(pcc)

    # Scale incomplete rounds with Expected Score
    adjusted_gross = gross_d
    if holes_played < 18:
        holes_remaining = 18 - holes_played
        expected        = calculate_expected_score(hcp_index, holes_remaining)
        adjusted_gross  = gross_d + expected

    differential = (
        (_to_decimal(STANDARD_SLOPE) / slope_d)
        * (adjusted_gross - cr_d - pcc_d)
    )

    return differential.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)


# ─────────────────────────────────────────────────────────────────────────────
#  5. HANDICAP INDEX  (WHS 5.2 — Best N of 20)
#
#  Average of the BEST N differentials from most recent 20 rounds.
#  N determined by the WHS sliding scale (Table 1).
#  Result is TRUNCATED (not rounded) to 1 decimal place.
#  Capped at 54.0. Minimum 0.0 for junior development.
# ─────────────────────────────────────────────────────────────────────────────

def calculate_handicap_index(differentials: List[float]) -> Decimal:
    """
    Calculate WHS 2024 Handicap Index from a list of differentials.

    Uses numpy for sorting and averaging.
    Applies the full WHS 2024 sliding scale (13 rows).
    TRUNCATES to 1 decimal (never rounds up).

    Args:
        differentials: qualifying round differentials (up to 20 most recent)

    Returns:
        Decimal: Handicap Index truncated to 1dp. Max 54.0, min 0.0.

    Examples:
        [18.5]              → best 1, adj -2.0 → 16.5
        [12.1,14.3,11.8...] → sliding scale applied
        20 differentials    → best 8, no adjustment
    """
    if not differentials:
        return Decimal('0.0')

    if not isinstance(differentials, list):
        raise ValueError("differentials must be a list of numeric values.")

    try:
        diff_array = np.array(differentials, dtype=np.float64)
    except (TypeError, ValueError) as e:
        raise ValueError(f"differentials contains non-numeric values: {e}")

    n = len(diff_array)

    # Find the applicable sliding scale row
    scale_row = None
    for row in WHS_SLIDING_SCALE:
        if row['min_rounds'] <= n <= row['max_rounds']:
            scale_row = row
            break

    if scale_row is None:
        scale_row = WHS_SLIDING_SCALE[-1]  # fallback: best 8

    use_best   = scale_row['use_best']
    adjustment = scale_row['adjustment']

    # numpy sort ascending → take the lowest N (best differentials)
    sorted_diffs = np.sort(diff_array)
    best_diffs   = sorted_diffs[:use_best]

    # numpy mean for precision
    average = np.mean(best_diffs)

    # Apply WHS adjustment for low round counts
    index = _to_decimal(float(average)) + adjustment

    # TRUNCATE to 1 decimal (WHS rule — not round)
    # math.floor(15.96 * 10) / 10 = 15.9 (not 16.0)
    index_truncated = Decimal(
        math.floor(float(index) * 10)
    ) / Decimal('10')

    # Apply WHS caps
    if index_truncated > MAX_HANDICAP_INDEX:
        return MAX_HANDICAP_INDEX

    if index_truncated < Decimal('0.0'):
        return Decimal('0.0')

    return index_truncated


# ─────────────────────────────────────────────────────────────────────────────
#  6. COURSE HANDICAP  (WHS 6.1)
#
#  Strokes a player receives on a specific tee set.
#  Formula: CH = (Index * (Slope / 113)) + (CR - Par)
#  Rounded to nearest whole number, minimum 0.
# ─────────────────────────────────────────────────────────────────────────────

def calculate_course_handicap(
    hcp_index:     float,
    slope_rating:  int,
    course_rating: float,
    par:           int,
) -> int:
    """
    Calculate strokes received on a specific tee.

    Displayed to student before round: "You receive X strokes."
    Strokes allocated starting from hole with stroke_index=1 (hardest).

    Args:
        hcp_index:     Handicap Index (e.g. 15.4)
        slope_rating:  tee's slope rating (55–155)
        course_rating: tee's course rating (e.g. 71.2)
        par:           tee's par (usually 72)

    Returns:
        int: course handicap, minimum 0.

    Example:
        Index=15.4, Slope=128, CR=71.2, Par=72
        CH = (15.4 * 128/113) + (71.2 - 72)
           = 17.44 - 0.8 = 16.64 → 17
    """
    if not (55 <= slope_rating <= 155):
        raise ValueError(
            f"slope_rating {slope_rating} outside valid WHS range (55–155)."
        )

    index_d = _to_decimal(hcp_index)
    slope_d = _to_decimal(slope_rating)
    cr_d    = _to_decimal(course_rating)
    par_d   = _to_decimal(par)

    ch = (index_d * (slope_d / _to_decimal(STANDARD_SLOPE))) + (cr_d - par_d)

    ch_rounded = int(ch.quantize(Decimal('1'), rounding=ROUND_HALF_UP))

    return max(0, ch_rounded)


# ─────────────────────────────────────────────────────────────────────────────
#  7. PLAYING CONDITIONS CALCULATION  (WHS 5.4)
#
#  Detects if course conditions were unusually easy or hard on a given day.
#  Compares the day's average differential against the course baseline.
#
#  FIX 1: baseline check uses 'is not None' (0.0 is a valid course average)
#  FIX 2: std_dev now actually used to scale PCC for extreme outliers
#  FIX 6: PCC=3 threshold corrected to >= 3.0 (was >= 3.5)
# ─────────────────────────────────────────────────────────────────────────────

def calculate_pcc(
    differentials:           List[float],
    course_avg_differential: Optional[float] = None,
) -> int:
    """
    Calculate the Playing Conditions Calculation (PCC) value.

    Analyzes if conditions were significantly easier or harder than
    expected. Used by COACH/ADMIN to adjust all rounds from a given day.

    Algorithm:
      1. Compute mean and std_dev of provided differentials
      2. Compare mean against course historical average (baseline)
      3. Use std_dev to detect extreme outlier conditions
      4. Return PCC in range -1 to +3

    Args:
        differentials:           all round differentials from the day/course
        course_avg_differential: historical average differential for this
                                 course. Pass None if not known (assumes
                                 conditions are normal → PCC = 0).

    Returns:
        int: PCC value (-1 easy, 0 normal, +1/+2/+3 hard)

    Raises:
        ValueError: if differentials is empty or contains non-numeric

    Example:
        diffs = [2.5, 3.1, 2.8] on a course where avg is 12.0
        delta = 2.8 - 12.0 = -9.2 → PCC = -1 (very easy day)
    """
    if not differentials:
        raise ValueError("differentials list cannot be empty.")

    try:
        diff_array = np.array(differentials, dtype=np.float64)
    except (TypeError, ValueError) as e:
        raise ValueError(f"differentials contains non-numeric values: {e}")

    mean_differential = float(np.mean(diff_array))
    std_dev           = float(np.std(diff_array))

    # FIX 1: use 'is not None' so 0.0 is treated as a valid baseline
    # (previously 'if course_avg_differential' treated 0.0 as missing)
    if course_avg_differential is not None:
        baseline = course_avg_differential
    else:
        # No historical data available — assume conditions are normal
        return 0

    delta = mean_differential - baseline

    # FIX 2: use std_dev to detect extreme outlier conditions.
    # High std_dev means scores were wildly inconsistent — this suggests
    # course-setup issues rather than weather, so we dampen the PCC.
    # Low std_dev (consistent scoring) = more confidence in PCC value.
    dampening = 1.0
    if std_dev > 4.0:
        # High variance — not a clean conditions signal, dampen PCC
        dampening = 0.5

    adjusted_delta = delta * dampening

    # FIX 6: Corrected thresholds (PCC=3 at +3.0, not +3.5)
    if adjusted_delta <= -2.5:
        return -1   # Conditions significantly easier than normal
    elif adjusted_delta >= 3.0:
        return 3    # Extremely hard conditions
    elif adjusted_delta >= 2.0:
        return 2    # Hard conditions
    elif adjusted_delta >= 1.0:
        return 1    # Slightly harder than normal
    else:
        return 0    # Normal conditions


# ─────────────────────────────────────────────────────────────────────────────
#  8. PLAYING HANDICAP  (WHS 6.2)
#
#  Adjusts Course Handicap for the specific format of play.
#  Result is TRUNCATED (floor), not rounded.
#
#  FIX 3 dependency: validates format_type via _validate_format_type()
# ─────────────────────────────────────────────────────────────────────────────

def calculate_playing_handicap(
    course_handicap: int,
    format_type:     str = 'strokeplay_casual',
) -> int:
    """
    Apply the WHS allowance for the format of play.

    Args:
        course_handicap: from calculate_course_handicap()
        format_type:     'strokeplay_competition' (95%)
                         'strokeplay_casual'      (100%)  ← default
                         'stableford'             (95%)
                         'match_play'             (100%)

    Returns:
        int: playing handicap (truncated, never rounded up)

    Raises:
        ValueError: if format_type is not valid

    Example:
        CH=17, 'strokeplay_competition' → floor(17 * 0.95) = 16
    """
    # FIX 3: validate directly against ALLOWANCES, not via side-effect call
    _validate_format_type(format_type)

    allowance   = ALLOWANCES[format_type]
    playing_hcp = _to_decimal(course_handicap) * allowance

    return int(math.floor(float(playing_hcp)))


# ─────────────────────────────────────────────────────────────────────────────
#  9. STABLEFORD POINTS  (WHS 3.2)
#
#  Points awarded per hole in Stableford format competitions.
# ─────────────────────────────────────────────────────────────────────────────

def calculate_stableford_points(
    gross_strokes:    int,
    par:              int,
    strokes_received: int,
) -> int:
    """
    Calculate Stableford points for a single hole.

    Points table (net score vs par):
        +2 or worse → 0 points
        +1 (bogey)  → 1 point
        par         → 2 points
        -1 (birdie) → 3 points
        -2 (eagle)  → 4 points
        -3+         → 5 points

    Args:
        gross_strokes:    actual strokes on hole
        par:              hole par (3/4/5)
        strokes_received: handicap strokes on this hole (0, 1, or 2)

    Returns:
        int: Stableford points (0–5)

    Example:
        5 strokes, par 4, receives 1 stroke → net=4 = par → 2 points
    """
    net_vs_par = (gross_strokes - strokes_received) - par

    if net_vs_par <= -3:
        return 5
    elif net_vs_par == -2:
        return 4
    elif net_vs_par == -1:
        return 3
    elif net_vs_par == 0:
        return 2
    elif net_vs_par == 1:
        return 1
    else:
        return 0


# ─────────────────────────────────────────────────────────────────────────────
#  10. SCORE ANOMALY DETECTION
#
#  FIX 4: expected_per_hole now actually used in comparison logic.
#  Flags rounds where the score is implausibly good given the player's index.
# ─────────────────────────────────────────────────────────────────────────────

def detect_scoring_anomalies(
    hole_scores: List[Dict],
    hcp_index:   float,
) -> Dict:
    """
    Analyze a scorecard for suspicious scoring patterns.

    Each hole dict in hole_scores must contain:
        hole_number  : int  — 1–18
        strokes      : int  — actual strokes taken
        par          : int  — hole par (3/4/5)
        stroke_index : int  — hole difficulty rank 1–18

    Args:
        hole_scores: list of hole dicts (see above)
        hcp_index:   player's handicap index

    Returns:
        dict:
            has_anomalies : bool
            severity      : 'low' | 'medium' | 'high' | None
            flags         : list of issue descriptions
            recommendation: str

    Example:
        Player with index 15.4 shoots 9 birdies → flagged as suspicious.
    """
    if not hole_scores:
        return {
            'has_anomalies' : False,
            'severity'      : None,
            'flags'         : [],
            'recommendation': 'No holes recorded',
        }

    flags = []

    # FIX 4: expected_per_hole is now used in the comparison below
    # For a player with index X, expected net score vs par per hole
    # approaches 0 (par net) as index → 0, and degrades as index rises.
    # Threshold: if average score per hole is better than expected by >1.5 strokes,
    # it is suspicious.
    # Formula: expected_gross_per_hole = par_avg + (hcp_index / total_holes)
    total_holes = len(hole_scores)
    total_par   = sum(int(h.get('par', 4)) for h in hole_scores)
    avg_par     = total_par / total_holes
    expected_per_hole = avg_par + (hcp_index / total_holes)

    # ── Tally score types ─────────────────────────────────────────
    birdie_count       = 0
    eagle_count        = 0
    double_bogey_count = 0
    actual_strokes_total = 0

    for hole in hole_scores:
        strokes     = int(hole.get('strokes', 0))
        par         = int(hole.get('par', 4))
        net_vs_par  = strokes - par
        actual_strokes_total += strokes

        if net_vs_par == -1:
            birdie_count += 1
        elif net_vs_par <= -2:
            eagle_count += 1
        elif net_vs_par >= 2:
            double_bogey_count += 1

        # Flag quad bogey or worse
        if strokes > par + 3:
            flags.append(
                f"Hole {hole.get('hole_number', '?')}: "
                f"scored {strokes} on par {par} (quad bogey or worse)"
            )

    # ── FIX 4: Use expected_per_hole in actual comparison ─────────
    actual_per_hole = actual_strokes_total / total_holes
    if actual_per_hole < (expected_per_hole - 1.5):
        flags.append(
            f"Score significantly better than expected for index {hcp_index:.1f}: "
            f"avg {actual_per_hole:.2f} strokes/hole vs expected {expected_per_hole:.2f}"
        )

    # ── Birdie/eagle frequency check ──────────────────────────────
    under_par_count = birdie_count + eagle_count
    if under_par_count > (total_holes * 0.4) and hcp_index > 12:
        flags.append(
            f"Unusually high under-par scoring: {under_par_count}/{total_holes} "
            f"holes for handicap index {hcp_index:.1f}"
        )

    # ── Double bogey frequency check ─────────────────────────────
    if double_bogey_count > (total_holes * 0.3):
        flags.append(
            f"Many poor holes: {double_bogey_count} double bogeys or worse "
            f"out of {total_holes} holes"
        )

    # ── Score variance check using numpy ─────────────────────────
    score_vs_par = [
        int(h.get('strokes', 0)) - int(h.get('par', 4))
        for h in hole_scores
    ]
    if len(score_vs_par) > 1:
        variance = float(np.var(score_vs_par))
        if variance > 4.0:
            flags.append(
                f"Highly inconsistent scoring (variance: {variance:.2f}) — "
                f"possible entry error"
            )

    # ── Determine severity ────────────────────────────────────────
    has_anomalies = len(flags) > 0

    if len(flags) >= 3:
        severity       = 'high'
        recommendation = 'COACH review required — suspicious round'
    elif len(flags) == 2:
        severity       = 'medium'
        recommendation = 'Verify score entry — anomalies detected'
    elif len(flags) == 1:
        severity       = 'low'
        recommendation = 'Can approve — one minor flag only'
    else:
        severity       = None
        recommendation = 'Round looks normal — auto-approve'

    return {
        'has_anomalies' : has_anomalies,
        'severity'      : severity,
        'flags'         : flags,
        'recommendation': recommendation,
    }


# ─────────────────────────────────────────────────────────────────────────────
#  11. FULL ROUND PROCESSOR
#
#  Single entry point for scorecard/controllers.py.
#  Runs all WHS calculations in the correct order.
#  FIX 3: format_type validated via _validate_format_type() directly.
# ─────────────────────────────────────────────────────────────────────────────

def process_round(
    gross_score:   int,
    holes_played:  int,
    hcp_index:     float,
    course_rating: float,
    slope_rating:  int,
    par:           int,
    format_type:   str = 'strokeplay_casual',
    pcc:           int = 0,
) -> Dict:
    """
    Run a submitted round through the full WHS 2024 pipeline.

    CALLER MUST do NDB cap BEFORE calling this:
        1. Build hole_scores array with {hole_number, strokes, par, stroke_index}
        2. Call apply_net_double_bogey_cap(hole_scores, course_handicap)
        3. Pass the returned adjusted gross here as gross_score

    Args:
        gross_score:   strokes after NDB cap applied by caller
        holes_played:  holes completed (9–18 for qualifying)
        hcp_index:     current Handicap Index
        course_rating: tee's WHS course rating
        slope_rating:  tee's WHS slope rating
        par:           tee's par
        format_type:   play format (see ALLOWANCES keys)
        pcc:           Playing Conditions Calculation (-1 to +3)

    Returns:
        dict:
            is_qualifying      : bool
            holes_played       : int
            adjusted_gross     : float
            score_differential : float | None
            course_handicap    : int
            playing_handicap   : int | None
            format_type        : str
            pcc                : int

    Raises:
        ValueError: invalid format_type, slope, or PCC
    """
    # FIX 3: validate format_type cleanly before any calculations
    _validate_format_type(format_type)

    qualifying = is_qualifying_round(holes_played)

    if not qualifying:
        return {
            'is_qualifying'     : False,
            'holes_played'      : holes_played,
            'adjusted_gross'    : gross_score,
            'score_differential': None,
            'course_handicap'   : calculate_course_handicap(
                                    hcp_index, slope_rating,
                                    course_rating, par
                                  ),
            'playing_handicap'  : None,
            'format_type'       : format_type,
            'pcc'               : pcc,
        }

    differential = calculate_score_differential(
        gross_score   = gross_score,
        holes_played  = holes_played,
        hcp_index     = hcp_index,
        course_rating = course_rating,
        slope_rating  = slope_rating,
        pcc           = pcc,
    )

    course_hcp  = calculate_course_handicap(
        hcp_index, slope_rating, course_rating, par
    )
    playing_hcp = calculate_playing_handicap(course_hcp, format_type)

    adjusted = float(gross_score)
    if holes_played < 18:
        expected = calculate_expected_score(hcp_index, 18 - holes_played)
        adjusted = float(_to_decimal(gross_score) + expected)

    return {
        'is_qualifying'     : True,
        'holes_played'      : holes_played,
        'adjusted_gross'    : round(adjusted, 1),
        'score_differential': float(differential),
        'course_handicap'   : course_hcp,
        'playing_handicap'  : playing_hcp,
        'format_type'       : format_type,
        'pcc'               : pcc,
    }


# ─────────────────────────────────────────────────────────────────────────────
#  12. HANDICAP INDEX UPDATER
#
#  Called by scorecard/controllers.py after saving a new scorecard.
#  Controller fetches last 20 qualifying differentials → passes here →
#  stores result in user.current_hcp_index.
# ─────────────────────────────────────────────────────────────────────────────

def compute_new_handicap_index(
    recent_differentials: List[float],
) -> Decimal:
    """
    Compute the updated Handicap Index after a new round is saved.

    Controller workflow:
        1. Save scorecard with score_differential
        2. Query last 20 qualifying scorecards for this student
        3. Extract differentials as a list
        4. Call compute_new_handicap_index(differentials)
        5. Save returned Decimal to user.current_hcp_index

    Args:
        recent_differentials: up to 20 most recent qualifying differentials

    Returns:
        Decimal: new Handicap Index, truncated to 1dp, capped at 54.0
    """
    last_20 = recent_differentials[:20]
    return calculate_handicap_index(last_20)