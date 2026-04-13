from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from app.utils.responses import (
    m_return,
    SUCCESS,
    NOT_FOUND_404,
    ALREADY_EXIST,
    INVALID_INPUT_422,
    NO_INPUT_400,
    SERVER_ERROR_500,
)
from app.course.controllers import (
    CourseController,
    TeeController,
    HoleController,
)
from app.utils.decorators import role_required, admin_required


course_bp = Blueprint('course', __name__, url_prefix='/course')


# ═════════════════════════════════════════════════════════════════════════════
#  COURSE ROUTES
# ═════════════════════════════════════════════════════════════════════════════


# ─────────────────────────────────────────────────────────────────────────────
#  POST /course/
#  Create a new golf course
#  ADMIN only
#
#  Body (JSON):
#    name            string  required  e.g. "Karen Country Club"
#    location_city   string  optional  e.g. "Nairobi"
#    address         string  optional  e.g. "Karen Road, Nairobi"
#    description     string  optional
#    total_holes     int     optional  default 18
#    geo_coordinates object  optional  GeoJSON Point for clubhouse
#    map_bounds      object  optional  GeoJSON Polygon for course boundary
#
#  Responses:
#    201 → course created
#    400 → missing name
#    403 → not ADMIN
#    409 → course with same name + city already exists
#    500 → unexpected error
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route('/', methods=['POST'])
@jwt_required()
@admin_required
def create_course():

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
            message   = "Course name is required."
        )

    try:
        course = CourseController.create_course(data)

    except ValueError as e:
        if "already exists" in str(e):
            return m_return(
                http_code = ALREADY_EXIST['http_code'],
                code      = ALREADY_EXIST['code'],
                message   = str(e)
            )
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = str(e)
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while creating the course."
        )

    return m_return(
        http_code = 201,
        code      = SUCCESS['code'],
        message   = f"Course '{course.name}' created successfully.",
        value     = course.to_dict(include_tees=False)
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /course/
#  Get all active courses (lightweight list — no tees, no holes)
#  PUBLIC — no token required
#  Used by the mobile app's course picker screen
#
#  Responses:
#    200 → list of courses
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route('/', methods=['GET'])
def get_all_courses():

    try:
        courses = CourseController.get_all_courses()

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while fetching courses."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = courses
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /course/<course_id>
#  Get a single course with all its tee sets
#  PUBLIC — no token required
#  Used when a student taps on a course to see its tee options
#
#  Responses:
#    200 → course + tee list (no holes)
#    404 → course not found
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route('/<string:course_id>', methods=['GET'])
def get_course(course_id):

    try:
        course = CourseController.get_course_by_id(course_id)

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
            message   = "An unexpected error occurred while fetching the course."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = course.to_dict(include_tees=True)
    )


# ─────────────────────────────────────────────────────────────────────────────
#  PATCH /course/<course_id>
#  Update a course's details
#  ADMIN only
#
#  Body (JSON) — all fields optional, only sent fields are updated:
#    name, location_city, address, description,
#    total_holes, geo_coordinates, map_bounds
#
#  Responses:
#    200 → course updated
#    403 → not ADMIN
#    404 → course not found
#    422 → invalid data
#    500 → unexpected error
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route('/<string:course_id>', methods=['PATCH'])
@jwt_required()
@admin_required
def update_course(course_id):

    data = request.get_json(silent=True)

    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    try:
        course = CourseController.update_course(course_id, data)

    except ValueError as e:
        if "not found" in str(e).lower():
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = str(e)
            )
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = str(e)
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while updating the course."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = f"Course '{course.name}' updated successfully.",
        value     = course.to_dict(include_tees=True)
    )


# ─────────────────────────────────────────────────────────────────────────────
#  DELETE /course/<course_id>
#  Soft-delete a course (sets is_active = False)
#  ADMIN only
#
#  Responses:
#    200 → course deactivated
#    403 → not ADMIN
#    404 → course not found
#    500 → unexpected error
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route('/<string:course_id>', methods=['DELETE'])
@jwt_required()
@admin_required
def delete_course(course_id):

    try:
        CourseController.delete_course(course_id)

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
            message   = "An unexpected error occurred while deleting the course."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "Course deactivated successfully."
    )


# ═════════════════════════════════════════════════════════════════════════════
#  TEE ROUTES
# ═════════════════════════════════════════════════════════════════════════════


# ─────────────────────────────────────────────────────────────────────────────
#  POST /course/<course_id>/tees
#  Add a tee set to a course
#  ADMIN only
#
#  Body (JSON):
#    color          string   required  e.g. "Red", "White", "Blue"
#    label          string   optional  e.g. "Red Tees (Junior)"
#    course_rating  float    required  e.g. 71.2  (WHS field)
#    slope_rating   int      required  e.g. 128   (WHS field, 55–155)
#    par            int      optional  default 72
#    holes_count    int      optional  default 18
#
#  Responses:
#    201 → tee created
#    400 → missing required fields
#    403 → not ADMIN
#    404 → course not found
#    409 → same colour tee already exists on this course
#    422 → invalid slope_rating or course_rating
#    500 → unexpected error
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route('/<string:course_id>/tees', methods=['POST'])
@jwt_required()
@admin_required
def add_tee(course_id):

    data = request.get_json(silent=True)

    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    # ── Guard required WHS fields ─────────────────────────────────
    missing = [
        f for f in ['color', 'course_rating', 'slope_rating']
        if data.get(f) is None or str(data.get(f, '')).strip() == ''
    ]
    if missing:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = f"Missing required fields: {', '.join(missing)}."
        )

    try:
        tee = TeeController.add_tee(course_id, data)

    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = msg
            )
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
            message   = "An unexpected error occurred while adding the tee."
        )

    return m_return(
        http_code = 201,
        code      = SUCCESS['code'],
        message   = f"'{tee.color}' tee set added successfully.",
        value     = tee.to_dict(include_holes=False)
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /course/<course_id>/tees
#  Get all tee sets for a course
#  PUBLIC — no token required
#  Used by "Select Your Tee" screen in the mobile app
#
#  Responses:
#    200 → list of tees (no holes)
#    404 → course not found
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route('/<string:course_id>/tees', methods=['GET'])
def get_tees(course_id):

    try:
        tees = TeeController.get_tees_by_course(course_id)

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
            message   = "An unexpected error occurred while fetching tees."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = tees
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /course/<course_id>/tees/<tee_id>
#  Get a single tee with all 18 holes + full GeoJSON data
#  PUBLIC — no token required
#  This is the full payload the mobile app loads when a student
#  selects their tee and is about to start a round
#
#  Responses:
#    200 → tee + all 18 holes with GeoJSON
#    404 → course or tee not found
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route('/<string:course_id>/tees/<string:tee_id>', methods=['GET'])
def get_tee(course_id, tee_id):

    try:
        tee = TeeController.get_tee_with_holes(course_id, tee_id)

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
            message   = "An unexpected error occurred while fetching the tee."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = tee.to_dict(include_holes=True)
    )


# ─────────────────────────────────────────────────────────────────────────────
#  PATCH /course/<course_id>/tees/<tee_id>
#  Update a tee set's WHS rating fields or label
#  ADMIN only
#  Used when KGU publishes revised course ratings
#
#  Body (JSON) — all optional, only sent fields updated:
#    color, label, course_rating, slope_rating, par, holes_count
#
#  Responses:
#    200 → tee updated
#    400 → empty body
#    403 → not ADMIN
#    404 → course or tee not found
#    422 → invalid slope_rating range
#    500 → unexpected error
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route('/<string:course_id>/tees/<string:tee_id>', methods=['PATCH'])
@jwt_required()
@admin_required
def update_tee(course_id, tee_id):

    data = request.get_json(silent=True)

    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    try:
        tee = TeeController.update_tee(course_id, tee_id, data)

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
            message   = "An unexpected error occurred while updating the tee."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = f"'{tee.color}' tee updated successfully.",
        value     = tee.to_dict(include_holes=False)
    )


# ═════════════════════════════════════════════════════════════════════════════
#  HOLE ROUTES
# ═════════════════════════════════════════════════════════════════════════════


# ─────────────────────────────────────────────────────────────────────────────
#  POST /course/<course_id>/tees/<tee_id>/holes
#  Add a single hole to a tee set
#  ADMIN only
#
#  Body (JSON):
#    hole_number      int     required  1–18
#    par              int     required  3, 4, or 5
#    stroke_index     int     required  1–18 (unique per tee)
#    yardage          int     optional
#    green_center     object  optional  GeoJSON Point
#    green_geometry   object  optional  GeoJSON Polygon
#    fairway_geometry object  optional  GeoJSON Polygon
#    bunker_geometry  object  optional  GeoJSON Polygon/MultiPolygon
#
#  Responses:
#    201 → hole created
#    400 → missing required fields
#    403 → not ADMIN
#    404 → course or tee not found
#    409 → hole_number already exists on this tee
#    422 → invalid par / stroke_index / hole_number
#    500 → unexpected error
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route('/<string:course_id>/tees/<string:tee_id>/holes', methods=['POST'])
@jwt_required()
@admin_required
def add_hole(course_id, tee_id):

    data = request.get_json(silent=True)

    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    missing = [
        f for f in ['hole_number', 'par', 'stroke_index']
        if data.get(f) is None
    ]
    if missing:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = f"Missing required fields: {', '.join(missing)}."
        )

    try:
        hole = HoleController.add_hole(course_id, tee_id, data)

    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = msg
            )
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
            message   = "An unexpected error occurred while adding the hole."
        )

    return m_return(
        http_code = 201,
        code      = SUCCESS['code'],
        message   = f"Hole {hole.hole_number} added successfully.",
        value     = hole.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  POST /course/<course_id>/tees/<tee_id>/holes/bulk
#  Add all 18 holes in a single request
#  ADMIN only
#  More practical than 18 separate POST requests
#
#  Body (JSON):
#    holes  array  required  list of hole objects (same fields as above)
#
#  Responses:
#    201 → all holes created
#    400 → missing holes array or empty list
#    403 → not ADMIN
#    404 → course or tee not found
#    409 → tee already has holes
#    422 → any validation error in any hole (all rolled back)
#    500 → unexpected error
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route('/<string:course_id>/tees/<string:tee_id>/holes/bulk', methods=['POST'])
@jwt_required()
@admin_required
def bulk_add_holes(course_id, tee_id):

    data = request.get_json(silent=True)

    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    holes_data = data.get('holes')

    if not holes_data or not isinstance(holes_data, list):
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "'holes' must be a non-empty list of hole objects."
        )

    try:
        holes = HoleController.bulk_add_holes(course_id, tee_id, holes_data)

    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = msg
            )
        if "already has" in msg.lower():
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
            message   = "An unexpected error occurred during bulk hole creation."
        )

    return m_return(
        http_code = 201,
        code      = SUCCESS['code'],
        message   = f"{len(holes)} holes added successfully.",
        value     = [h.to_dict() for h in holes]
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /course/<course_id>/tees/<tee_id>/holes
#  Get all holes for a tee ordered 1→18 with full GeoJSON
#  PUBLIC — no token required
#
#  Responses:
#    200 → list of 18 holes
#    404 → course or tee not found
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route('/<string:course_id>/tees/<string:tee_id>/holes', methods=['GET'])
def get_holes(course_id, tee_id):

    try:
        holes = HoleController.get_holes_by_tee(course_id, tee_id)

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
            message   = "An unexpected error occurred while fetching holes."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = holes
    )


# ─────────────────────────────────────────────────────────────────────────────
#  PATCH /course/<course_id>/tees/<tee_id>/holes/<hole_id>
#  Update a single hole — most commonly to add GeoJSON map data
#  ADMIN only
#
#  Body (JSON) — all optional, only sent fields updated:
#    par, stroke_index, yardage,
#    green_center, green_geometry,
#    fairway_geometry, bunker_geometry
#
#  Responses:
#    200 → hole updated
#    400 → empty body
#    403 → not ADMIN
#    404 → course, tee, or hole not found
#    422 → invalid par / stroke_index conflict
#    500 → unexpected error
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route(
    '/<string:course_id>/tees/<string:tee_id>/holes/<string:hole_id>',
    methods=['PATCH']
)
@jwt_required()
@admin_required
def update_hole(course_id, tee_id, hole_id):

    data = request.get_json(silent=True)

    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    try:
        hole = HoleController.update_hole(course_id, tee_id, hole_id, data)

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
            message   = "An unexpected error occurred while updating the hole."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = f"Hole {hole.hole_number} updated successfully.",
        value     = hole.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /course/<course_id>/tees/<tee_id>/holes/<hole_id>
#  Get a single hole with full GeoJSON data
#  PUBLIC — no token required
#
#  Responses:
#    200 → hole object with GeoJSON
#    404 → course, tee, or hole not found
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route(
    '/<string:course_id>/tees/<string:tee_id>/holes/<string:hole_id>',
    methods=['GET']
)
def get_hole(course_id, tee_id, hole_id):

    try:
        hole = HoleController.get_hole_by_id(course_id, tee_id, hole_id)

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
            message   = "An unexpected error occurred while fetching the hole."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = hole.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  DELETE /course/<course_id>/tees/<tee_id>/holes/<hole_id>
#  Delete a single hole from a tee set
#  ADMIN only
#
#  Responses:
#    200 → hole deleted
#    403 → not ADMIN
#    404 → course, tee, or hole not found
#    500 → unexpected error
# ─────────────────────────────────────────────────────────────────────────────

@course_bp.route(
    '/<string:course_id>/tees/<string:tee_id>/holes/<string:hole_id>',
    methods=['DELETE']
)
@jwt_required()
@admin_required
def delete_hole(course_id, tee_id, hole_id):

    try:
        HoleController.delete_hole(course_id, tee_id, hole_id)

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
            message   = "An unexpected error occurred while deleting the hole."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "Hole deleted successfully."
    )