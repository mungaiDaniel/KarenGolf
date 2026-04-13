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
from app.evaluation.controllers import (
    EvaluationController,
    CoachEvaluationController,
)
from app.utils.decorators import (
    role_required,
    admin_required,
    consent_required,
)

evaluation_bp = Blueprint('evaluation', __name__, url_prefix='/evaluation')


# ═════════════════════════════════════════════════════════════════════════════
#  FORMAL EVALUATION ROUTES  (Coach → Student Level 1–8)
# ═════════════════════════════════════════════════════════════════════════════


# ─────────────────────────────────────────────────────────────────────────────
#  POST /evaluation/
#  Submit a Level 1–8 formal evaluation for a student
#  COACH only
#
#  Body (JSON):
#    student_id         string  required  UUID of the student
#    level              int     required  1–8
#    technical_metrics  dict    required  level-specific skill scores
#    etiquette_passed   bool    optional  default false
#    rules_passed       bool    optional  default false
#    passed             bool    optional  default false
#    remarks            string  optional  coach notes
#
#  Responses:
#    201 → evaluation saved
#    400 → missing required fields
#    403 → not a COACH
#    404 → student not found
#    422 → invalid level or metrics format
# ─────────────────────────────────────────────────────────────────────────────

@evaluation_bp.route('/', methods=['POST'])
@jwt_required()
@role_required(['COACH'])
def submit_evaluation():

    coach_id = get_jwt_identity()
    data     = request.get_json(silent=True)

    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    required = ['student_id', 'level', 'technical_metrics']
    missing  = [f for f in required if data.get(f) is None]
    if missing:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = f"Missing required fields: {', '.join(missing)}."
        )

    try:
        evaluation = EvaluationController.submit_evaluation(coach_id, data)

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
            message   = "An unexpected error occurred while saving the evaluation."
        )

    return m_return(
        http_code = 201,
        code      = SUCCESS['code'],
        message   = (
            f"Level {evaluation.level} evaluation submitted. "
            f"Student {'passed' if evaluation.passed else 'did not pass'} "
            f"this assessment."
        ),
        value     = evaluation.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /evaluation/student/<student_id>
#  Get all evaluations + progression summary for a student
#
#  Query params:
#    level  int  optional  filter by specific level (1–8)
#
#  Access:
#    STUDENT → own only
#    COACH   → any student (academy check handled in controller)
#    PARENT  → their child
#    ADMIN   → any student
#
#  Responses:
#    200 → evaluations list + progression summary + highest level passed
#    403 → access denied
#    404 → student not found
# ─────────────────────────────────────────────────────────────────────────────

@evaluation_bp.route('/student/<string:student_id>', methods=['GET'])
@jwt_required()
def get_student_evaluations(student_id):

    requesting_id  = get_jwt_identity()
    claims         = get_jwt()
    requester_role = claims.get('role', '')

    # ── Students can only see own evaluations ─────────────────────
    if requester_role == 'STUDENT' and requesting_id != student_id:
        return m_return(
            http_code = PERMISSION_DENIED['http_code'],
            code      = PERMISSION_DENIED['code'],
            message   = "You can only view your own evaluations."
        )

    # ── Parents can only see their child's evaluations ────────────
    if requester_role == 'PARENT':
        from app.consent.model import ParentChildMap
        import uuid as _uuid
        try:
            p_uid = _uuid.UUID(requesting_id)
            c_uid = _uuid.UUID(student_id)
        except ValueError:
            return m_return(
                http_code = INVALID_INPUT_422['http_code'],
                code      = INVALID_INPUT_422['code'],
                message   = "Invalid ID format."
            )
        link = ParentChildMap.query.filter_by(
            parent_id=p_uid, child_id=c_uid
        ).first()
        if not link:
            return m_return(
                http_code = PERMISSION_DENIED['http_code'],
                code      = PERMISSION_DENIED['code'],
                message   = "You can only view your child's evaluations."
            )

    # ── Optional level filter ─────────────────────────────────────
    level = request.args.get('level', None)
    if level is not None:
        try:
            level = int(level)
        except ValueError:
            return m_return(
                http_code = INVALID_INPUT_422['http_code'],
                code      = INVALID_INPUT_422['code'],
                message   = "level must be an integer between 1 and 8."
            )

    try:
        result = EvaluationController.get_student_evaluations(
            student_id = student_id,
            level      = level,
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
            message   = "An unexpected error occurred while fetching evaluations."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = result
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /evaluation/<evaluation_id>
#  Get a single evaluation record
#  Access rules enforced in controller
#
#  Responses:
#    200 → evaluation record
#    403 → access denied
#    404 → not found
# ─────────────────────────────────────────────────────────────────────────────

@evaluation_bp.route('/<string:evaluation_id>', methods=['GET'])
@jwt_required()
def get_evaluation(evaluation_id):

    requesting_id  = get_jwt_identity()
    claims         = get_jwt()
    requester_role = claims.get('role', '')

    try:
        evaluation = EvaluationController.get_evaluation(
            evaluation_id      = evaluation_id,
            requesting_user_id = requesting_id,
            requesting_role    = requester_role,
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
            message   = "An unexpected error occurred."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = evaluation.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  PATCH /evaluation/<evaluation_id>
#  Update an existing evaluation
#  COACH only — can only edit own evaluations
#
#  Body (JSON) — all optional, only sent fields updated:
#    technical_metrics, etiquette_passed, rules_passed, passed, remarks
#
#  Responses:
#    200 → evaluation updated
#    403 → not the coach who created it
#    404 → not found
#    422 → invalid data
# ─────────────────────────────────────────────────────────────────────────────

@evaluation_bp.route('/<string:evaluation_id>', methods=['PATCH'])
@jwt_required()
@role_required(['COACH'])
def update_evaluation(evaluation_id):

    coach_id = get_jwt_identity()
    data     = request.get_json(silent=True)

    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    try:
        evaluation = EvaluationController.update_evaluation(
            evaluation_id = evaluation_id,
            coach_id      = coach_id,
            data          = data,
        )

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
            message   = "An unexpected error occurred while updating the evaluation."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "Evaluation updated successfully.",
        value     = evaluation.to_dict()
    )


# ═════════════════════════════════════════════════════════════════════════════
#  ANONYMOUS COACH RATING ROUTES
# ═════════════════════════════════════════════════════════════════════════════


# ─────────────────────────────────────────────────────────────────────────────
#  POST /evaluation/coach-rating
#  Submit an anonymous rating for a coach
#  STUDENT and PARENT only
#
#  The response NEVER includes author_id — anonymity is always preserved.
#
#  Body (JSON):
#    coach_id  string  required  UUID of the coach being rated
#    rating    int     required  1–5 stars
#    feedback  string  optional  constructive feedback text
#
#  Responses:
#    201 → rating saved
#    400 → missing required fields
#    403 → COACH or ADMIN trying to rate (not allowed)
#    404 → coach not found
#    409 → already rated this coach
#    422 → invalid rating value
# ─────────────────────────────────────────────────────────────────────────────

@evaluation_bp.route('/coach-rating', methods=['POST'])
@jwt_required()
@consent_required
@role_required(['STUDENT', 'PARENT'])
def submit_coach_rating():

    author_id = get_jwt_identity()
    data      = request.get_json(silent=True)

    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    required = ['coach_id', 'rating']
    missing  = [f for f in required if data.get(f) is None]
    if missing:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = f"Missing required fields: {', '.join(missing)}."
        )

    try:
        coach_eval = CoachEvaluationController.submit_coach_rating(
            author_id = author_id,
            data      = data,
        )

    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = msg
            )
        if "already submitted" in msg.lower():
            return m_return(
                http_code = ALREADY_EXIST['http_code'],
                code      = ALREADY_EXIST['code'],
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
            message   = "An unexpected error occurred while saving your rating."
        )

    return m_return(
        http_code = 201,
        code      = SUCCESS['code'],
        message   = "Thank you. Your anonymous feedback has been recorded.",
        # NEVER include author_id in this response
        value     = coach_eval.to_dict(include_author=False)
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /evaluation/coach-rating/<coach_id>
#  Get ratings for a specific coach
#
#  COACH  → aggregate only (average + count + distribution)
#           author_id never included
#  ADMIN  → full individual reviews with author_id
#
#  Responses:
#    200 → ratings data
#    404 → coach not found
# ─────────────────────────────────────────────────────────────────────────────

@evaluation_bp.route('/coach-rating/<string:coach_id>', methods=['GET'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def get_coach_ratings(coach_id):

    claims         = get_jwt()
    requester_role = claims.get('role', '')
    requesting_id  = get_jwt_identity()

    # ── COACH can only see their OWN ratings ──────────────────────
    if requester_role == 'COACH' and requesting_id != coach_id:
        return m_return(
            http_code = PERMISSION_DENIED['http_code'],
            code      = PERMISSION_DENIED['code'],
            message   = "You can only view your own ratings."
        )

    try:
        result = CoachEvaluationController.get_coach_ratings(
            coach_id        = coach_id,
            requesting_role = requester_role,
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
            message   = "An unexpected error occurred while fetching ratings."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = result
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /evaluation/coach-rating/all
#  Get aggregate ratings summary for ALL coaches
#  ADMIN only — used in Admin Dashboard
#
#  Responses:
#    200 → list of all coaches with avg rating + review count
#    403 → not ADMIN
# ─────────────────────────────────────────────────────────────────────────────

@evaluation_bp.route('/coach-rating/all', methods=['GET'])
@jwt_required()
@admin_required
def get_all_coach_ratings():

    try:
        summaries = CoachEvaluationController.get_all_coach_ratings_summary()

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while fetching coach ratings."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = {
            'total_coaches': len(summaries),
            'coaches'      : summaries,
        }
    )