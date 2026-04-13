from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt

from app.utils.responses import (
    m_return,
    SUCCESS,
    NOT_FOUND_404,
    INVALID_INPUT_422,
    NO_INPUT_400,
    PERMISSION_DENIED,
    NOT_ADMIN,
    SERVER_ERROR_500,
)
from app.handicap.controllers import HandicapController
from app.utils.decorators import role_required, admin_required

handicap_bp = Blueprint('handicap', __name__, url_prefix='/handicap')


# ─────────────────────────────────────────────────────────────────────────────
#  GET /handicap/<student_id>
#  Full handicap summary for a student
#
#  Returns: current index, trend chart data (last 20 rounds),
#           best/worst/average differential, rounds this year
#
#  Access:
#    STUDENT  → own summary only
#    COACH    → any student
#    PARENT   → their child only (enforced in controller)
#    ADMIN    → any student
#
#  Responses:
#    200 → full handicap summary
#    403 → student requesting another student's data
#    404 → student not found
# ─────────────────────────────────────────────────────────────────────────────

@handicap_bp.route('/<string:student_id>', methods=['GET'])
@jwt_required()
def get_handicap_summary(student_id):

    requesting_id = get_jwt_identity()
    claims        = get_jwt()
    requester_role = claims.get('role', '')

    # ── Students can only view their own handicap ─────────────────
    if requester_role == 'STUDENT' and requesting_id != student_id:
        return m_return(
            http_code = PERMISSION_DENIED['http_code'],
            code      = PERMISSION_DENIED['code'],
            message   = "You can only view your own handicap data."
        )

    # ── Parents can only view their child's handicap ──────────────
    if requester_role == 'PARENT':
        from app.auth.model import User
        from app.consent.model import ParentChildMap
        import uuid as _uuid
        try:
            parent_uuid = _uuid.UUID(requesting_id)
            child_uuid  = _uuid.UUID(student_id)
        except ValueError:
            return m_return(
                http_code = INVALID_INPUT_422['http_code'],
                code      = INVALID_INPUT_422['code'],
                message   = "Invalid ID format."
            )
        link = ParentChildMap.query.filter_by(
            parent_id=parent_uuid, child_id=child_uuid
        ).first()
        if not link:
            return m_return(
                http_code = PERMISSION_DENIED['http_code'],
                code      = PERMISSION_DENIED['code'],
                message   = "You can only view your own child's handicap data."
            )

    try:
        summary = HandicapController.get_handicap_summary(student_id)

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
            message   = "An unexpected error occurred while fetching handicap data."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = summary
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /handicap/<student_id>/course-handicap/<tee_id>
#  Calculate course handicap before a round starts
#
#  Called by the mobile app "Select Tee" screen.
#  Returns how many strokes the student receives on this tee
#  plus Playing Handicap for every format.
#
#  Access: STUDENT (own) | COACH | ADMIN
#
#  Responses:
#    200 → course handicap + playing handicaps per format
#    403 → student requesting for another student
#    404 → student or tee not found
# ─────────────────────────────────────────────────────────────────────────────

@handicap_bp.route(
    '/<string:student_id>/course-handicap/<string:tee_id>',
    methods=['GET']
)
@jwt_required()
def get_course_handicap(student_id, tee_id):

    requesting_id  = get_jwt_identity()
    claims         = get_jwt()
    requester_role = claims.get('role', '')

    if requester_role == 'STUDENT' and requesting_id != student_id:
        return m_return(
            http_code = PERMISSION_DENIED['http_code'],
            code      = PERMISSION_DENIED['code'],
            message   = "You can only calculate your own course handicap."
        )

    try:
        result = HandicapController.get_course_handicap(student_id, tee_id)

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
            message   = "An unexpected error occurred while calculating course handicap."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = result['message'],
        value     = result
    )


# ─────────────────────────────────────────────────────────────────────────────
#  POST /handicap/<student_id>/recalculate
#  Force-recalculate a student's Handicap Index from scratch
#  ADMIN only
#
#  Used after scorecard edits, PCC adjustments, or coach verifications.
#
#  Responses:
#    200 → old index, new index, differentials used
#    403 → not ADMIN
#    404 → student not found
# ─────────────────────────────────────────────────────────────────────────────

@handicap_bp.route('/<string:student_id>/recalculate', methods=['POST'])
@jwt_required()
@admin_required
def recalculate_index(student_id):

    try:
        result = HandicapController.recalculate_handicap_index(student_id)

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
            message   = "An unexpected error occurred during recalculation."
        )

    change_msg = (
        f"Index unchanged ({result['new_hcp_index']:.1f})"
        if result['index_change'] == 0 else
        f"Index changed by {result['index_change']:+.1f} "
        f"({result['old_hcp_index']:.1f} → {result['new_hcp_index']:.1f})"
    )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = f"Handicap Index recalculated. {change_msg}.",
        value     = result
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /handicap/leaderboard/<academy_id>
#  Academy leaderboard ranked by Handicap Index
#  ALL authenticated roles can view
#
#  Query params:
#    limit  int  optional  max students returned (default 50, max 100)
#
#  Responses:
#    200 → ranked list of students with index and round count
#    404 → academy not found or no members
# ─────────────────────────────────────────────────────────────────────────────

@handicap_bp.route('/leaderboard/<string:academy_id>', methods=['GET'])
@jwt_required()
def get_leaderboard(academy_id):

    limit = min(int(request.args.get('limit', 50)), 100)

    try:
        leaderboard = HandicapController.get_leaderboard(
            academy_id = academy_id,
            limit      = limit,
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
            message   = "An unexpected error occurred while fetching leaderboard."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = {
            'academy_id'  : academy_id,
            'total'       : len(leaderboard),
            'leaderboard' : leaderboard,
        }
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /handicap/<student_id>/eligibility
#  Check tournament/event eligibility for a student
#
#  Used by the tournament RSVP screen — if not eligible,
#  the RSVP button shows disabled with the reason.
#
#  Query params:
#    required_hcp    float  optional  maximum handicap index allowed
#    required_level  int    optional  minimum evaluation level required
#
#  Access: STUDENT (own) | COACH | ADMIN
#
#  Responses:
#    200 → { is_eligible, checks: { handicap, level, consent } }
#    403 → student requesting for another student
#    404 → student not found
# ─────────────────────────────────────────────────────────────────────────────

@handicap_bp.route('/<string:student_id>/eligibility', methods=['GET'])
@jwt_required()
def check_eligibility(student_id):

    requesting_id  = get_jwt_identity()
    claims         = get_jwt()
    requester_role = claims.get('role', '')

    if requester_role == 'STUDENT' and requesting_id != student_id:
        return m_return(
            http_code = PERMISSION_DENIED['http_code'],
            code      = PERMISSION_DENIED['code'],
            message   = "You can only check your own eligibility."
        )

    # ── Parse optional query params ───────────────────────────────
    required_hcp   = request.args.get('required_hcp', None)
    required_level = request.args.get('required_level', None)

    try:
        if required_hcp is not None:
            required_hcp = float(required_hcp)
        if required_level is not None:
            required_level = int(required_level)
    except (TypeError, ValueError):
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = "required_hcp must be a number and required_level must be an integer."
        )

    try:
        result = HandicapController.check_eligibility(
            student_id     = student_id,
            required_hcp   = required_hcp,
            required_level = required_level,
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
            message   = "An unexpected error occurred while checking eligibility."
        )

    status_msg = "Eligible" if result['is_eligible'] else "Not eligible"

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = status_msg,
        value     = result
    )