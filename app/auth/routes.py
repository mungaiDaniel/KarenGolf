from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
import logging

from app.utils.responses import (
    m_return,
    SUCCESS,
    REGISTRATION_COMPLETED,
    NOT_FOUND_404,
    ALREADY_EXIST,
    INVALID_INPUT_422,
    NO_INPUT_400,
    CREDENTIALS_ERROR_999,
    PERMISSION_DENIED,
    NOT_ADMIN,
    SERVER_ERROR_500,)
from app.auth.controllers import UserController
from app.utils.decorators import role_required, admin_required

logger = logging.getLogger(__name__)
auth_bp = Blueprint('auth', __name__, url_prefix='/auth')
# ─────────────────────────────────────────────────────────────────────────────
#  POST /auth/register
#
#  Open endpoint — no token required.
#  Creates a new user account.
#
#  Required body fields:
#    email, password, full_name, role
#  Optional:
#    date_of_birth  (required if role == STUDENT)
#    kcc_id         (required if role == STUDENT and age < 13)
#
#  Responses:
#    201 → account created successfully
#    400 → missing required fields
#    409 → email already exists
#    422 → invalid role or date format
#    500 → unexpected server error
# ─────────────────────────────────────────────────────────────────────────────

@auth_bp.route('/register', methods=['POST'])
def register():

    data = request.get_json(silent=True)

    # ── Guard: body must exist and be JSON ────────────────────────
    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    # ── Guard: required fields ────────────────────────────────────
    required = ['email', 'password', 'full_name', 'role']
    missing  = [f for f in required if not data.get(f, '').strip()]

    if missing:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = f"Missing required fields: {', '.join(missing)}."
        )

    # ── Guard: password length ────────────────────────────────────
    if len(data.get('password', '')) < 8:
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = "Password must be at least 8 characters."
        )

    # ── Delegate to controller ────────────────────────────────────
    try:
        user = UserController.create_user(data)

    except ValueError as e:
        # Duplicate email → 409
        if "already exists" in str(e):
            return m_return(
                http_code = ALREADY_EXIST['http_code'],
                code      = ALREADY_EXIST['code'],
                message   = str(e)
            )
        # Invalid role, bad date format, missing dob → 422
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = str(e)
        )

    except Exception as e:
        logger.error(f"Registration error: {str(e)}", exc_info=True)
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred during registration."
        )

    return m_return(
        http_code = REGISTRATION_COMPLETED['http_code'],
        code      = REGISTRATION_COMPLETED['code'],
        message   = REGISTRATION_COMPLETED['message'],
        value     = user.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  POST /auth/login
#
#  Open endpoint — no token required.
#  Authenticates a user and returns JWT tokens.
#
#  Required body fields:
#    email, password
#
#  Responses:
#    200 → login successful, returns access_token + refresh_token + user
#    400 → missing fields
#    401 → wrong email or password
#    403 → account pending parental consent (under-13 student)
#    500 → unexpected server error
# ─────────────────────────────────────────────────────────────────────────────

@auth_bp.route('/login', methods=['POST'])
def login():

    data = request.get_json(silent=True)

    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    email    = data.get('email', '').strip()
    password = data.get('password', '').strip()

    if not email or not password:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Email and password are required."
        )

    try:
        access_token, refresh_token, user = UserController.login_user(
            email, password
        )

    except PermissionError as e:
        # Under-13 student — account not yet approved by parent
        return m_return(
            http_code = PERMISSION_DENIED['http_code'],
            code      = PERMISSION_DENIED['code'],
            message   = str(e)
        )

    except ValueError as e:
        # Wrong email or wrong password
        return m_return(
            http_code = CREDENTIALS_ERROR_999['http_code'],
            code      = CREDENTIALS_ERROR_999['code'],
            message   = str(e)
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred during login."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = {
            'access_token':  access_token,
            'refresh_token': refresh_token,
            'user':          user.to_dict(),
        }
    )


# ─────────────────────────────────────────────────────────────────────────────
#  POST /auth/refresh
#
#  Requires: valid REFRESH token in Authorization header.
#  Issues a new short-lived access token without re-login.
#
#  Responses:
#    200 → new access_token returned
#    401 → missing or invalid refresh token
# ─────────────────────────────────────────────────────────────────────────────

@auth_bp.route('/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():

    user_id = get_jwt_identity()
    user    = UserController.get_user_by_id(user_id)

    if not user:
        return m_return(
            http_code = NOT_FOUND_404['http_code'],
            code      = NOT_FOUND_404['code'],
            message   = "User not found."
        )

    from flask_jwt_extended import create_access_token
    new_access_token = create_access_token(
        identity=str(user.id),
        additional_claims={
            'role':  user.role.value,
            'email': user.email,
        }
    )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "Token refreshed successfully.",
        value     = { 'access_token': new_access_token }
    )


# ─────────────────────────────────────────────────────────────────────────────
#  POST /auth/logout
#
#  Requires: valid ACCESS token in Authorization header.
#  Revokes the token by storing its jti in TokenBlocklist.
#
#  Responses:
#    200 → logged out successfully
#    401 → missing or invalid access token
# ─────────────────────────────────────────────────────────────────────────────

@auth_bp.route('/logout', methods=['POST'])
@jwt_required()
def logout():

    jti = get_jwt().get('jti')
    UserController.logout_user(jti)

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "Logged out successfully."
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /auth/me
#
#  Requires: valid ACCESS token.
#  Returns the currently authenticated user's profile.
#
#  Responses:
#    200 → user profile
#    401 → not authenticated
#    404 → user not found or deactivated
# ─────────────────────────────────────────────────────────────────────────────

@auth_bp.route('/me', methods=['GET'])
@jwt_required()
def me():

    user_id = get_jwt_identity()
    user    = UserController.get_user_by_id(user_id)

    if not user:
        return m_return(
            http_code = NOT_FOUND_404['http_code'],
            code      = NOT_FOUND_404['code'],
            message   = "User not found."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = user.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /auth/users
#
#  ADMIN only — returns all active users.
#  Protected by @admin_required decorator.
#
#  Responses:
#    200 → list of all users
#    403 → not an admin
# ─────────────────────────────────────────────────────────────────────────────

@auth_bp.route('/users', methods=['GET'])
@jwt_required()
@admin_required
def get_all_users():

    users = UserController.get_all_users()

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = users
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /auth/users/role/<role_str>
#
#  ADMIN and COACH can call this.
#  Returns all active users of the given role.
#  e.g. GET /auth/users/role/STUDENT
#
#  Responses:
#    200 → list of users
#    403 → insufficient role
#    422 → invalid role string
# ─────────────────────────────────────────────────────────────────────────────

@auth_bp.route('/users/role/<string:role_str>', methods=['GET'])
@jwt_required()
@role_required(['ADMIN', 'COACH'])
def get_users_by_role(role_str):

    try:
        users = UserController.get_users_by_role(role_str)
    except ValueError as e:
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = str(e)
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = users
    )


# ─────────────────────────────────────────────────────────────────────────────
#  PATCH /auth/users/<user_id>/role
#
#  ADMIN only — changes a user's role.
#  Body: { "role": "COACH" }
#
#  Responses:
#    200 → role updated
#    400 → missing role in body
#    403 → not admin
#    404 → user not found
#    422 → invalid role value
# ─────────────────────────────────────────────────────────────────────────────

@auth_bp.route('/users/<string:user_id>/role', methods=['PATCH'])
@jwt_required()
@admin_required
def change_role(user_id):

    data     = request.get_json(silent=True) or {}
    new_role = data.get('role', '').strip()

    if not new_role:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Field 'role' is required in request body."
        )

    try:
        user = UserController.change_user_role(user_id, new_role)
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

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = f"Role updated to {user.role.value} successfully.",
        value     = user.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  DELETE /auth/users/<user_id>
#
#  ADMIN only — soft-deletes a user (sets is_active = False).
#  Data is preserved. The user can no longer log in.
#
#  Responses:
#    200 → user deactivated
#    403 → not admin
#    404 → user not found
# ─────────────────────────────────────────────────────────────────────────────

@auth_bp.route('/users/<string:user_id>', methods=['DELETE'])
@jwt_required()
@admin_required
def deactivate_user(user_id):

    try:
        UserController.deactivate_user(user_id)
    except ValueError as e:
        return m_return(
            http_code = NOT_FOUND_404['http_code'],
            code      = NOT_FOUND_404['code'],
            message   = str(e)
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "User deactivated successfully."
    )


# ─────────────────────────────────────────────────────────────────────────────
#  PATCH /auth/users/<user_id>/activate
#
#  ADMIN only — reactivates a deactivated user (sets is_active = True).
#  Allows the user to log in again.
#
#  Responses:
#    200 → user reactivated
#    403 → not admin
#    404 → user not found or already active
# ─────────────────────────────────────────────────────────────────────────────

@auth_bp.route('/users/<string:user_id>/activate', methods=['PATCH'])
@jwt_required()
@admin_required
def reactivate_user(user_id):

    try:
        user = UserController.reactivate_user(user_id)
    except ValueError as e:
        return m_return(
            http_code = NOT_FOUND_404['http_code'],
            code      = NOT_FOUND_404['code'],
            message   = str(e)
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "User reactivated successfully.",
        value     = user.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  PUT /auth/profile
#
#  Requires: valid ACCESS token.
#  Allows the logged-in user to update their OWN profile fields:
#    full_name, email, date_of_birth, kcc_id
#
#  Responses:
#    200 → profile updated
#    400 → missing body
#    401 → not authenticated
#    409 → email already taken by another account
#    500 → unexpected server error
# ─────────────────────────────────────────────────────────────────────────────

@auth_bp.route('/profile', methods=['PUT'])
@jwt_required()
def update_own_profile():

    user_id = get_jwt_identity()
    data    = request.get_json(silent=True)

    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    try:
        user = UserController.update_profile(user_id, data)
    except ValueError as e:
        msg = str(e)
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
    except Exception as e:
        logger.error(f"Profile update error: {str(e)}", exc_info=True)
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "Profile updated successfully.",
        value     = user.to_dict()
    )