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
from app.academy.controllers import (
    AcademyController,
    AcademyCoachController,
    AcademyMemberController,
)
from app.utils.decorators import role_required, admin_required

academy_bp = Blueprint('academy', __name__, url_prefix='/academy')


# ═════════════════════════════════════════════════════════════════════════════
#  ACADEMY CRUD ROUTES
# ═════════════════════════════════════════════════════════════════════════════


# ─────────────────────────────────────────────────────────────────────────────
#  POST /academy/
#  Create a new academy
#  ADMIN only
#
#  Body: { name, location, description, contact_email }
#
#  Responses:
#    201 → academy created
#    400 → missing name
#    403 → not ADMIN
#    409 → name already exists
# ─────────────────────────────────────────────────────────────────────────────

@academy_bp.route('/', methods=['POST'])
@jwt_required()
@admin_required
def create_academy():

    data = request.get_json(silent=True)
    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    if not data.get('name', '').strip():
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Academy name is required."
        )

    try:
        academy = AcademyController.create_academy(data)

    except ValueError as e:
        msg = str(e)
        if "already exists" in msg.lower():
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
            message   = "An unexpected error occurred while creating the academy."
        )

    return m_return(
        http_code = 201,
        code      = SUCCESS['code'],
        message   = f"Academy '{academy.name}' created successfully.",
        value     = academy.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /academy/
#  List all active academies
#  PUBLIC — no auth required
#
#  Responses:
#    200 → list of academies
# ─────────────────────────────────────────────────────────────────────────────

@academy_bp.route('/', methods=['GET'])
def get_all_academies():

    try:
        academies = AcademyController.get_all_academies()

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while fetching academies."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = academies
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /academy/<academy_id>
#  Get a single academy with its coaches and members
#  Requires auth — any authenticated role
#
#  Responses:
#    200 → full academy detail
#    404 → not found
# ─────────────────────────────────────────────────────────────────────────────

@academy_bp.route('/<string:academy_id>', methods=['GET'])
@jwt_required()
def get_academy(academy_id):

    try:
        academy = AcademyController.get_academy(academy_id)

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
            message   = "An unexpected error occurred while fetching the academy."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = academy.to_dict(
            include_coaches=True,
            include_members=False   # members fetched separately (paginated)
        )
    )


# ─────────────────────────────────────────────────────────────────────────────
#  PATCH /academy/<academy_id>
#  Update academy details
#  ADMIN only
#
#  Body: any subset of { name, location, description, contact_email }
#
#  Responses:
#    200 → updated
#    400 → empty body
#    403 → not ADMIN
#    404 → not found
# ─────────────────────────────────────────────────────────────────────────────

@academy_bp.route('/<string:academy_id>', methods=['PATCH'])
@jwt_required()
@admin_required
def update_academy(academy_id):

    data = request.get_json(silent=True)
    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    try:
        academy = AcademyController.update_academy(academy_id, data)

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
            message   = "An unexpected error occurred while updating the academy."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = f"Academy '{academy.name}' updated successfully.",
        value     = academy.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  DELETE /academy/<academy_id>
#  Soft-delete an academy
#  ADMIN only
#
#  Responses:
#    200 → deactivated
#    403 → not ADMIN
#    404 → not found
# ─────────────────────────────────────────────────────────────────────────────

@academy_bp.route('/<string:academy_id>', methods=['DELETE'])
@jwt_required()
@admin_required
def delete_academy(academy_id):

    try:
        AcademyController.delete_academy(academy_id)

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
            message   = "An unexpected error occurred while deleting the academy."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "Academy deactivated successfully."
    )


# ═════════════════════════════════════════════════════════════════════════════
#  COACH MANAGEMENT ROUTES
# ═════════════════════════════════════════════════════════════════════════════


# ─────────────────────────────────────────────────────────────────────────────
#  POST /academy/<academy_id>/coaches
#  Assign a coach to an academy
#  ADMIN only
#
#  Body: { coach_id, is_head_coach (optional, default false) }
#
#  Responses:
#    201 → coach assigned
#    400 → missing coach_id
#    403 → not ADMIN
#    404 → academy or coach not found
#    409 → already assigned or head coach conflict
# ─────────────────────────────────────────────────────────────────────────────

@academy_bp.route('/<string:academy_id>/coaches', methods=['POST'])
@jwt_required()
@admin_required
def assign_coach(academy_id):

    data = request.get_json(silent=True)
    if not data or not data.get('coach_id', '').strip():
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "coach_id is required."
        )

    try:
        ac = AcademyCoachController.assign_coach(academy_id, data)

    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = msg
            )
        if "already" in msg.lower() or "head coach" in msg.lower():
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
            message   = "An unexpected error occurred while assigning the coach."
        )

    return m_return(
        http_code = 201,
        code      = SUCCESS['code'],
        message   = "Coach assigned to academy successfully.",
        value     = ac.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /academy/<academy_id>/coaches
#  Get all coaches in an academy
#  All authenticated roles
#
#  Responses:
#    200 → list of coaches
#    404 → academy not found
# ─────────────────────────────────────────────────────────────────────────────

@academy_bp.route('/<string:academy_id>/coaches', methods=['GET'])
@jwt_required()
def get_coaches(academy_id):

    try:
        coaches = AcademyCoachController.get_coaches(academy_id)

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
            message   = "An unexpected error occurred while fetching coaches."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = coaches
    )


# ─────────────────────────────────────────────────────────────────────────────
#  DELETE /academy/<academy_id>/coaches/<coach_id>
#  Remove a coach from an academy
#  ADMIN only
#
#  Responses:
#    200 → removed
#    403 → not ADMIN
#    404 → not found
# ─────────────────────────────────────────────────────────────────────────────

@academy_bp.route(
    '/<string:academy_id>/coaches/<string:coach_id>',
    methods=['DELETE']
)
@jwt_required()
@admin_required
def remove_coach(academy_id, coach_id):

    try:
        AcademyCoachController.remove_coach(academy_id, coach_id)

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
            message   = "An unexpected error occurred while removing the coach."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "Coach removed from academy successfully."
    )


# ═════════════════════════════════════════════════════════════════════════════
#  MEMBER (STUDENT) MANAGEMENT ROUTES
# ═════════════════════════════════════════════════════════════════════════════


# ─────────────────────────────────────────────────────────────────────────────
#  POST /academy/<academy_id>/members
#  Enrol a student into an academy
#  ADMIN and COACH
#
#  Body: { student_id }
#
#  Responses:
#    201 → enrolled
#    400 → missing student_id
#    403 → insufficient role
#    404 → academy or student not found
#    409 → already enrolled here or in another academy
# ─────────────────────────────────────────────────────────────────────────────

@academy_bp.route('/<string:academy_id>/members', methods=['POST'])
@jwt_required()
@role_required(['ADMIN', 'COACH'])
def enrol_student(academy_id):

    data = request.get_json(silent=True)
    if not data or not data.get('student_id', '').strip():
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "student_id is required."
        )

    try:
        member = AcademyMemberController.enrol_student(academy_id, data)

    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = msg
            )
        if "already" in msg.lower():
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
            message   = "An unexpected error occurred while enrolling the student."
        )

    return m_return(
        http_code = 201,
        code      = SUCCESS['code'],
        message   = "Student enrolled in academy successfully.",
        value     = member.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /academy/<academy_id>/members
#  Get all enrolled students — sorted by handicap index (best first)
#  COACH and ADMIN
#
#  Query params:
#    limit   int  optional  default 50
#    offset  int  optional  default 0
#
#  Responses:
#    200 → paginated member list with handicap indexes
#    403 → insufficient role
#    404 → academy not found
# ─────────────────────────────────────────────────────────────────────────────

@academy_bp.route('/<string:academy_id>/members', methods=['GET'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def get_members(academy_id):

    limit  = min(int(request.args.get('limit', 50)), 100)
    offset = int(request.args.get('offset', 0))

    try:
        result = AcademyMemberController.get_members(
            academy_id = academy_id,
            limit      = limit,
            offset     = offset,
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
            message   = "An unexpected error occurred while fetching members."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = result
    )


# ─────────────────────────────────────────────────────────────────────────────
#  DELETE /academy/<academy_id>/members/<student_id>
#  Remove a student from an academy
#  ADMIN only
#
#  Responses:
#    200 → removed
#    403 → not ADMIN
#    404 → not found
# ─────────────────────────────────────────────────────────────────────────────

@academy_bp.route(
    '/<string:academy_id>/members/<string:student_id>',
    methods=['DELETE']
)
@jwt_required()
@admin_required
def remove_member(academy_id, student_id):

    try:
        AcademyMemberController.remove_member(academy_id, student_id)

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
            message   = "An unexpected error occurred while removing the member."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "Student removed from academy successfully."
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /academy/my-academy
#  Get the academy the logged-in student belongs to
#  STUDENT only
#
#  Responses:
#    200 → academy + coaches + enrolled_at
#    200 → { value: null } if not enrolled in any academy
#    403 → not a STUDENT
# ─────────────────────────────────────────────────────────────────────────────

@academy_bp.route('/my-academy', methods=['GET'])
@jwt_required()
@role_required(['STUDENT'])
def get_my_academy():

    student_id = get_jwt_identity()

    try:
        result = AcademyMemberController.get_student_academy(student_id)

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
            message   = "An unexpected error occurred while fetching your academy."
        )

    if result is None:
        return m_return(
            http_code = SUCCESS['http_code'],
            code      = SUCCESS['code'],
            message   = "You are not currently enrolled in any academy.",
            value     = None
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = result
    )