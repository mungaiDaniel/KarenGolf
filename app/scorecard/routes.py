from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt

from app.utils.responses import (
    m_return,
    SUCCESS,
    NOT_FOUND_404,
    ALREADY_EXIST,
    INVALID_INPUT_422,
    NO_INPUT_400,
    PERMISSION_DENIED,
    SERVER_ERROR_500,
)
from app.scorecard.controllers import ScorecardController
from app.utils.decorators import (
    role_required,
    consent_required,
    admin_required,
)


scorecard_bp = Blueprint('scorecard', __name__, url_prefix='/scorecard')


# ─────────────────────────────────────────────────────────────────────────────
#  POST /scorecard/sync
#  Submit a completed round
#  STUDENT only | consent_required enforced
#
#  Body (JSON):
#    tee_id       string  required  UUID of the tee played
#    holes_played int     required  9–18
#    gross_score  int     required  total strokes
#    hole_scores  list    required  [{hole_number, strokes}, ...]
#    format_type  string  optional  default 'strokeplay_casual'
#    pcc          int     optional  default 0
#    played_at    string  optional  ISO date YYYY-MM-DD
#    notes        string  optional
#
#  Responses:
#    201 → scorecard saved, returns diff + new handicap index
#    400 → missing required fields
#    403 → consent not verified (under-13 student)
#    404 → tee not found
#    422 → invalid data
#    500 → unexpected error
# ─────────────────────────────────────────────────────────────────────────────

@scorecard_bp.route('/sync', methods=['POST'])
@jwt_required()
@consent_required
@role_required(['STUDENT'])
def sync_scorecard():

    student_id = get_jwt_identity()

    data = request.get_json(silent=True)
    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    # ── Guard required fields ─────────────────────────────────────
    required = ['tee_id', 'holes_played', 'gross_score', 'hole_scores']
    missing  = [f for f in required if not data.get(f)]
    if missing:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = f"Missing required fields: {', '.join(missing)}."
        )

    try:
        result = ScorecardController.submit_scorecard(student_id, data)

    except PermissionError as e:
        return m_return(
            http_code = PERMISSION_DENIED['http_code'],
            code      = PERMISSION_DENIED['code'],
            message   = str(e)
        )

    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = msg
            )
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = msg
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while saving the scorecard."
        )

    return m_return(
        http_code = 201,
        code      = SUCCESS['code'],
        message   = (
            "Round submitted successfully. "
            f"New Handicap Index: {result['new_handicap_index']:.1f}"
        ),
        value     = {
            'scorecard'         : result['scorecard'],
            'new_handicap_index': result['new_handicap_index'],
            'anomaly_report'    : result['anomaly_report'],
        }
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /scorecard/history
#  Get scorecard history for the logged-in student
#  STUDENT → own history only
#
#  Query params:
#    qualifying_only  bool  optional  default false
#    limit            int   optional  default 20
#    offset           int   optional  default 0
#
#  Responses:
#    200 → paginated list of scorecards
#    401 → not authenticated
# ─────────────────────────────────────────────────────────────────────────────

@scorecard_bp.route('/history', methods=['GET'])
@jwt_required()
@role_required(['STUDENT'])
def get_own_history():

    student_id      = get_jwt_identity()
    qualifying_only = request.args.get('qualifying_only', 'false').lower() == 'true'
    limit           = min(int(request.args.get('limit', 20)), 100)
    offset          = int(request.args.get('offset', 0))

    try:
        result = ScorecardController.get_history(
            student_id      = student_id,
            qualifying_only = qualifying_only,
            limit           = limit,
            offset          = offset,
        )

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
            message   = "An unexpected error occurred while fetching history."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = result
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /scorecard/student/<student_id>/history
#  Get scorecard history for a specific student
#  COACH and ADMIN only — for reviewing student performance
#
#  Responses:
#    200 → paginated scorecard history
#    403 → insufficient role
#    404 → student not found
# ─────────────────────────────────────────────────────────────────────────────

@scorecard_bp.route('/student/<string:student_id>/history', methods=['GET'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def get_student_history(student_id):

    qualifying_only = request.args.get('qualifying_only', 'false').lower() == 'true'
    limit           = min(int(request.args.get('limit', 20)), 100)
    offset          = int(request.args.get('offset', 0))

    try:
        result = ScorecardController.get_history(
            student_id      = student_id,
            qualifying_only = qualifying_only,
            limit           = limit,
            offset          = offset,
        )

    except ValueError as e:
        return m_return(
            http_code = NOT_FOUND_404['http_code'],
            code      = NOT_FOUND_404['code'],
            message   = str(e)
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while fetching student history."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = result
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /scorecard/<scorecard_id>
#  Get a single scorecard with all 18 hole scores
#  STUDENT → own only | COACH/ADMIN → any
#
#  Responses:
#    200 → full scorecard with holes
#    403 → student viewing another student's scorecard
#    404 → not found
# ─────────────────────────────────────────────────────────────────────────────

@scorecard_bp.route('/<string:scorecard_id>', methods=['GET'])
@jwt_required()
def get_scorecard(scorecard_id):

    requesting_user_id = get_jwt_identity()

    try:
        scorecard = ScorecardController.get_scorecard(
            scorecard_id       = scorecard_id,
            requesting_user_id = requesting_user_id,
        )

    except PermissionError as e:
        return m_return(
            http_code = PERMISSION_DENIED['http_code'],
            code      = PERMISSION_DENIED['code'],
            message   = str(e)
        )

    except ValueError as e:
        return m_return(
            http_code = NOT_FOUND_404['http_code'],
            code      = NOT_FOUND_404['code'],
            message   = str(e)
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while fetching the scorecard."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = scorecard.to_dict(include_holes=True)
    )


# ─────────────────────────────────────────────────────────────────────────────
#  PATCH /scorecard/<scorecard_id>/verify
#  Coach verifies a round submission
#  COACH and ADMIN only
#
#  Body (JSON):
#    notes  string  optional  coach review notes
#
#  Responses:
#    200 → scorecard verified
#    400 → already verified
#    403 → insufficient role
#    404 → scorecard not found
# ─────────────────────────────────────────────────────────────────────────────

@scorecard_bp.route('/<string:scorecard_id>/verify', methods=['PATCH'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def verify_scorecard(scorecard_id):

    coach_id = get_jwt_identity()
    data     = request.get_json(silent=True) or {}
    notes    = data.get('notes', '').strip() or None

    try:
        scorecard = ScorecardController.verify_scorecard(
            scorecard_id = scorecard_id,
            coach_id     = coach_id,
            notes        = notes,
        )

    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = msg
            )
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = msg
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while verifying the scorecard."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "Scorecard verified successfully.",
        value     = scorecard.to_dict(include_holes=False)
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /scorecard/pending
#  Get all unverified scorecards for coach review
#  COACH and ADMIN only
#  Sorted: high anomaly → medium → low → none
#
#  Responses:
#    200 → list of unverified scorecards
#    403 → insufficient role
# ─────────────────────────────────────────────────────────────────────────────

@scorecard_bp.route('/pending', methods=['GET'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def get_pending():

    limit = min(int(request.args.get('limit', 50)), 200)

    try:
        scorecards = ScorecardController.get_pending_verification(limit=limit)

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while fetching pending scorecards."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = scorecards
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /scorecard/differentials/<student_id>
#  Get the last 20 qualifying differentials for the handicap trend chart
#  STUDENT → own | COACH/ADMIN → any student
#
#  Responses:
#    200 → list of differentials with dates
#    404 → student not found
# ─────────────────────────────────────────────────────────────────────────────

@scorecard_bp.route('/differentials/<string:student_id>', methods=['GET'])
@jwt_required()
def get_differentials(student_id):

    requesting_user_id = get_jwt_identity()
    claims             = get_jwt()
    requester_role     = claims.get('role', '')
    limit              = min(int(request.args.get('limit', 20)), 20)

    # Students can only view their own differentials
    if requester_role == 'STUDENT' and requesting_user_id != student_id:
        return m_return(
            http_code = PERMISSION_DENIED['http_code'],
            code      = PERMISSION_DENIED['code'],
            message   = "You can only view your own handicap history."
        )

    try:
        differentials = ScorecardController.get_differentials(
            student_id = student_id,
            limit      = limit,
        )

    except ValueError as e:
        return m_return(
            http_code = NOT_FOUND_404['http_code'],
            code      = NOT_FOUND_404['code'],
            message   = str(e)
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while fetching differentials."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = differentials
    )