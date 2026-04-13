"""
app/admin/ingestion.py

Excel / CSV roster parser for the KCC bulk member import pipeline.

Expected columns (case-insensitive):
    MemberNumber  — required
    FullName      — required
    Phone         — optional
    Email         — optional

Uses pandas for robust file parsing (handles .xlsx, .xls, .csv).
Returns validated, sanitised list of dicts ready for DB upsert.
"""

import io
from typing import List, Dict, Tuple

import pandas as pd


# Accepted column name variants (mapped to canonical names)
COLUMN_MAP = {
    'membernumber' : 'member_number',
    'member_number': 'member_number',
    'member number': 'member_number',
    'kcc_id'       : 'member_number',
    'kccid'        : 'member_number',

    'fullname'     : 'full_name',
    'full_name'    : 'full_name',
    'full name'    : 'full_name',
    'name'         : 'full_name',

    'phone'        : 'phone_number',
    'phone_number' : 'phone_number',
    'phonenumber'  : 'phone_number',
    'mobile'       : 'phone_number',
    'tel'          : 'phone_number',

    'email'        : 'email',
    'emailaddress' : 'email',
    'email_address': 'email',
}


def parse_roster_file(
    file_bytes: bytes,
    filename:   str,
) -> Tuple[List[Dict], List[str]]:
    """
    Parse an uploaded .xlsx, .xls, or .csv file into a list of
    validated member dicts, plus a list of error/warning strings.

    Args:
        file_bytes: raw bytes of the uploaded file
        filename:   original filename (used to detect format)

    Returns:
        (valid_members, errors)
        valid_members: list of dicts with keys:
            member_number, full_name, phone_number, email, is_active
        errors: list of human-readable error strings (row-level)

    Raises:
        ValueError: if the file format is unsupported or unparseable
    """
    filename_lower = filename.strip().lower()
    buf = io.BytesIO(file_bytes)

    # ── Parse into DataFrame ──────────────────────────────────────
    try:
        if filename_lower.endswith('.csv'):
            df = pd.read_csv(buf, dtype=str, keep_default_na=False)
        elif filename_lower.endswith('.xlsx'):
            df = pd.read_excel(buf, dtype=str, engine='openpyxl',
                               keep_default_na=False)
        elif filename_lower.endswith('.xls'):
            df = pd.read_excel(buf, dtype=str, engine='xlrd',
                               keep_default_na=False)
        else:
            raise ValueError(
                f"Unsupported file format: '{filename}'. "
                f"Please upload a .xlsx, .xls, or .csv file."
            )
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(
            f"Could not read file '{filename}': {str(e)}"
        )

    if df.empty:
        raise ValueError("The uploaded file contains no data.")

    # ── Normalise column headers ──────────────────────────────────
    df.columns = [str(c).strip().lower() for c in df.columns]
    rename = {}
    for raw_col in df.columns:
        canonical = COLUMN_MAP.get(raw_col)
        if canonical:
            rename[raw_col] = canonical
    df.rename(columns=rename, inplace=True)

    # ── Validate required columns exist ──────────────────────────
    if 'member_number' not in df.columns:
        raise ValueError(
            "Required column 'MemberNumber' (or 'member_number', 'kcc_id') "
            "not found in the file."
        )
    if 'full_name' not in df.columns:
        raise ValueError(
            "Required column 'FullName' (or 'full_name', 'name') "
            "not found in the file."
        )

    # ── Process rows ──────────────────────────────────────────────
    valid_members: List[Dict] = []
    errors:        List[str]  = []
    seen_numbers:  set        = set()

    for idx, row in df.iterrows():
        row_num = idx + 2  # 1-indexed + header row

        member_number = str(row.get('member_number', '')).strip().upper()
        full_name     = str(row.get('full_name', '')).strip()
        phone_number  = str(row.get('phone_number', '')).strip() or None
        email         = str(row.get('email', '')).strip().lower() or None

        # ── Required field validation ─────────────────────────────
        if not member_number or member_number in ('NAN', 'NONE', ''):
            errors.append(f"Row {row_num}: Missing MemberNumber — skipped.")
            continue

        if not full_name or full_name.lower() in ('nan', 'none', ''):
            errors.append(
                f"Row {row_num}: Missing FullName for "
                f"'{member_number}' — skipped."
            )
            continue

        # ── Duplicate within this batch ───────────────────────────
        if member_number in seen_numbers:
            errors.append(
                f"Row {row_num}: Duplicate MemberNumber '{member_number}' "
                f"in this file — skipped."
            )
            continue
        seen_numbers.add(member_number)

        # ── Email format sanity check (not strict) ────────────────
        if email and '@' not in email:
            errors.append(
                f"Row {row_num}: Email '{email}' for '{member_number}' "
                f"looks invalid — saved without email."
            )
            email = None

        valid_members.append({
            'member_number': member_number,
            'full_name'    : full_name,
            'phone_number' : phone_number,
            'email'        : email,
            'is_active'    : True,
        })

    return valid_members, errors