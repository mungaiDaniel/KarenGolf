from functools import wraps

from flask import request
from flask_jwt_extended import verify_jwt_in_request, get_jwt, get_jwt_identity

from app.utils.responses import m_return, NOT_ADMIN, PERMISSION_DENIED, NOT_FOUND_404


# ─────────────────────────────────────────────────────────────────────────────
#  role_required(roles)
#
#  Protects a route so only users whose role is in the `roles` list
#  can access it.
#
#  Usage:
#    @role_required(['ADMIN'])
#    @role_required(['COACH', 'ADMIN'])
#    @role_required(['STUDENT', 'COACH', 'PARENT', 'ADMIN'])
#
#  How it works:
#    1. Verifies the JWT access token is present and valid
#    2. Reads the 'role' claim that was embedded at login
#    3. Checks the role is in the allowed list
#    4. If not → 403 using your NOT_ADMIN response constant
#
#  The role claim is set in UserController.login_user() inside:
#    additional_claims = { 'role': user.role.value, 'email': user.email }
# ─────────────────────────────────────────────────────────────────────────────

def role_required(roles: list):
    """
    Decorator factory. Pass a list of allowed role strings.
    Example: @role_required(['ADMIN', 'COACH'])
    """
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):

            # Step 1 — verify JWT is present and not expired/revoked
            verify_jwt_in_request()

            # Step 2 — read the role claim from the token payload
            claims      = get_jwt()
            user_role   = claims.get('role', '')

            # Step 3 — check role is allowed
            if user_role not in roles:
                return m_return(
                    http_code = NOT_ADMIN['http_code'],
                    code      = NOT_ADMIN['code'],
                    message   = (
                        f"Access denied. "
                        f"Required role(s): {', '.join(roles)}. "
                        f"Your role: {user_role}."
                    )
                )

            # Step 4 — all good, call the actual route
            return fn(*args, **kwargs)

        return wrapper
    return decorator


# ─────────────────────────────────────────────────────────────────────────────
#  consent_required
#
#  Protects routes that must not be accessible to a STUDENT
#  under 13 whose parent has not yet approved their account.
#
#  Usage:
#    @jwt_required()
#    @consent_required
#    def submit_scorecard():
#        ...
#
#  How it works:
#    1. Reads the JWT identity (user UUID string)
#    2. Fetches the user from the database
#    3. If user is a STUDENT, is_minor() is True, AND
#       is_consent_verified is False → 403
#
#  Apply this decorator to:
#    - POST /scorecard/sync
#    - POST /chat/message
#    - POST /evaluation/
#    - POST /event/<id>/rsvp
#    Any endpoint that collects or stores student data
# ─────────────────────────────────────────────────────────────────────────────

def consent_required(fn):
    """
    Blocks under-13 students whose account is not yet
    verified by a parent. Must be used AFTER @jwt_required().
    """
    @wraps(fn)
    def wrapper(*args, **kwargs):
        from app.auth.model import User, UserRole   # local import avoids circular

        user_id = get_jwt_identity()

        import uuid as _uuid
        try:
            uid = _uuid.UUID(user_id)
        except (ValueError, TypeError):
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = "User not found."
            )

        user = User.query.filter_by(id=uid, is_active=True).first()

        if not user:
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = "User not found."
            )

        # Only block STUDENT + minor + not yet verified
        if (
            user.role == UserRole.STUDENT
            and user.is_minor()
            and not user.is_consent_verified
        ):
            return m_return(
                http_code = PERMISSION_DENIED['http_code'],
                code      = PERMISSION_DENIED['code'],
                message   = (
                    "Your account is pending parental consent. "
                    "Ask your parent or guardian to approve your "
                    "account using their KCC membership number."
                )
            )

        return fn(*args, **kwargs)

    return wrapper


# ─────────────────────────────────────────────────────────────────────────────
#  admin_required
#
#  Shortcut for routes that only ADMIN can access.
#  Exactly the same as @role_required(['ADMIN']) but cleaner to read.
#
#  Usage:
#    @admin_required
#    def import_roster():
#        ...
# ─────────────────────────────────────────────────────────────────────────────

def admin_required(fn):
    """
    Shortcut decorator — allows ADMIN role only.
    Equivalent to @role_required(['ADMIN']).
    """
    @wraps(fn)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        claims    = get_jwt()
        user_role = claims.get('role', '')

        if user_role != 'ADMIN':
            return m_return(
                http_code = NOT_ADMIN['http_code'],
                code      = NOT_ADMIN['code'],
                message   = "Admin access required."
            )

        return fn(*args, **kwargs)

    return wrapper