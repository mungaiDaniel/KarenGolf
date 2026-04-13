from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from app.utils.responses import (
    m_return, SUCCESS, INVALID_INPUT_422,
    NO_INPUT_400, SERVER_ERROR_500,
)
from app.admin.controllers import AdminController
from app.utils.decorators import admin_required

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


# ─────────────────────────────────────────────────────────────────────────────
#  POST /admin/import-roster
#  Upload an Excel or CSV file to bulk-upsert KCC member records.
#  ADMIN only.
#
#  Request: multipart/form-data
#    file: the .xlsx / .xls / .csv file
#
#  Expected columns: MemberNumber, FullName, Phone (optional), Email (optional)
#
#  Responses:
#    200 → import summary: inserted, updated, skipped, errors
#    400 → no file attached
#    422 → unsupported format or missing required columns
#    500 → unexpected error
# ─────────────────────────────────────────────────────────────────────────────

@admin_bp.route('/import-roster', methods=['POST'])
@jwt_required()
@admin_required
def import_roster():

    if 'file' not in request.files:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = (
                "No file attached. "
                "Send a multipart/form-data request with field 'file'."
            )
        )

    uploaded_file = request.files['file']

    if not uploaded_file.filename:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Uploaded file has no filename."
        )

    allowed_extensions = {'.xlsx', '.xls', '.csv'}
    filename = uploaded_file.filename.strip()
    ext = '.' + filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''

    if ext not in allowed_extensions:
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = (
                f"File type '{ext}' is not supported. "
                f"Please upload a .xlsx, .xls, or .csv file."
            )
        )

    try:
        file_bytes = uploaded_file.read()
        result     = AdminController.import_roster(file_bytes, filename)

    except ValueError as e:
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = str(e)
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred during import."
        )

    summary_msg = (
        f"Import complete: "
        f"{result['inserted']} inserted, "
        f"{result['updated']} updated, "
        f"{result['skipped']} skipped."
    )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = summary_msg,
        value     = result
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /admin/stats
#  Platform-wide statistics for the admin dashboard.
#  ADMIN only.
#
#  Responses:
#    200 → live stats: users, consent, scorecards, kcc registry, ratings
# ─────────────────────────────────────────────────────────────────────────────

@admin_bp.route('/stats', methods=['GET'])
@jwt_required()
@admin_required
def get_stats():

    try:
        stats = AdminController.get_platform_stats()

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while fetching stats."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = stats
    )