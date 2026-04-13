"""
app/jobs/hcp_recalc.py

Nightly APScheduler job — recalculates Handicap Index for all
students who have submitted new qualifying rounds since the last run.

Blueprint requirement (Refactor Chapter 1):
  "The API routes will now have exclusive authority over WHS math."
  "The database has NO trigger for handicap math."

The scorecard submit endpoint already recalculates the index
in real-time on each submission. This nightly job acts as a
safety net to catch any drift caused by:
  - PCC values applied retroactively by a coach
  - Scorecards verified/unverified after submission
  - Edge cases from concurrent submissions

What this job does:
  1. Fetches ALL active students.
  2. For each student, pulls their last 20 qualifying differentials.
  3. Calls compute_new_handicap_index() from the WHS engine.
  4. Compares to current_hcp_index — updates only if changed.
  5. Commits all updates in one batch transaction.
  6. Returns a summary dict for logging.

Called by: app/jobs/scheduler.py  _run_hcp_recalculation()
Can also be triggered manually: POST /admin/jobs/hcp-recalc
"""

import datetime
import logging
from decimal import Decimal

from app.database.database import db
from app.auth.model import User, UserRole
from app.scorecard.model import Scorecard
from app.handicap.engine import compute_new_handicap_index

logger = logging.getLogger(__name__)


def run_hcp_recalculation() -> dict:
    """
    Nightly recalculation of Handicap Index for all active students.

    Returns:
        dict:
            recalculated  int  — indexes that actually changed
            unchanged     int  — indexes already correct
            no_rounds     int  — students with no qualifying rounds
            errors        int  — students that failed (logged)
            ran_at        str  — ISO timestamp
    """
    students = User.query.filter_by(
        role=UserRole.STUDENT,
        is_active=True,
    ).all()

    recalculated = 0
    unchanged    = 0
    no_rounds    = 0
    errors       = 0

    for student in students:
        try:
            # Fetch last 20 qualifying differentials
            recent = (
                Scorecard.query
                .filter_by(student_id=student.id, is_qualifying=True)
                .filter(Scorecard.score_differential.isnot(None))
                .order_by(Scorecard.played_at.desc())
                .limit(20)
                .all()
            )

            if not recent:
                no_rounds += 1
                continue

            differentials = [float(s.score_differential) for s in recent]

            # Run WHS engine
            new_index = compute_new_handicap_index(differentials)

            # Only write if value has changed (avoids unnecessary DB writes)
            current = Decimal(str(student.current_hcp_index))
            if new_index != current:
                student.current_hcp_index = new_index
                student.updated_at        = datetime.datetime.utcnow()
                recalculated += 1
                logger.debug(
                    f"[hcp_recalc] Student {student.id}: "
                    f"{float(current):.1f} → {float(new_index):.1f}"
                )
            else:
                unchanged += 1

        except Exception as e:
            errors += 1
            logger.error(
                f"[hcp_recalc] Failed for student {student.id}: {str(e)}",
                exc_info=True
            )

    # Commit all index updates in one transaction
    if recalculated > 0:
        db.session.commit()

    result = {
        'recalculated': recalculated,
        'unchanged'   : unchanged,
        'no_rounds'   : no_rounds,
        'errors'      : errors,
        'ran_at'      : datetime.datetime.utcnow().isoformat(),
    }

    logger.info(f"[hcp_recalc] Completed: {result}")
    return result