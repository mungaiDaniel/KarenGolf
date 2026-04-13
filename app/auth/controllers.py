import uuid
from datetime import datetime, date

from flask import jsonify, make_response
from flask_jwt_extended import create_access_token, create_refresh_token, get_jwt

from app.database.database import db
from app.auth.model import User, UserRole, TokenBlocklist


class UserController:

    # ─────────────────────────────────────────────────────────────
    #  REGISTRATION
    #  Called by POST /auth/register
    #
    #  What it does:
    #   1. Checks the email is not already taken
    #   2. Validates the role is one of the four allowed values
    #   3. Parses date_of_birth if provided
    #   4. Applies COPPA rule:
    #        - STUDENT age >= 13  → is_consent_verified = True
    #        - STUDENT age <  13  → is_consent_verified = False
    #          (account locked until parent approves)
    #        - All other roles    → is_consent_verified = True
    #   5. Hashes the password with bcrypt via set_password()
    #   6. Saves to the database
    #   7. Returns the saved User object (route builds the response)
    # ─────────────────────────────────────────────────────────────

    @classmethod
    def create_user(cls, data: dict) -> User:
        """
        Register a new user.
        Raises ValueError on duplicate email or invalid role.
        Returns the created User object.
        """

        email     = data.get('email', '').strip().lower()
        password  = data.get('password', '')
        full_name = data.get('full_name', '').strip()
        role_str  = data.get('role', '').strip().upper()
        kcc_id    = data.get('kcc_id', None)
        dob_str   = data.get('date_of_birth', None) or data.get('dob', None)  # expected: "YYYY-MM-DD"

        # ── Validate role ─────────────────────────────────────────
        valid_roles = [r.value for r in UserRole]
        if role_str not in valid_roles:
            raise ValueError(
                f"Invalid role '{role_str}'. "
                f"Must be one of: {', '.join(valid_roles)}"
            )
        role = UserRole(role_str)

        # ── Check for duplicate email (EncryptedString cannot be queried by plaintext directly)
        # This loops users in app memory and compares decrypted email values.
        existing_user = User.query.filter(User.email.isnot(None)).all()
        for u in existing_user:
            if u.email and u.email.strip().lower() == email:
                raise ValueError("A user with that email already exists.")

        # ── Check for duplicate KCC ID (DB-level unique constraint exists)
        if kcc_id:
            existing_kcc = User.query.filter_by(kcc_id=kcc_id).first()
            if existing_kcc:
                raise ValueError("A user with that KCC ID already exists.")

        # ── Parse date_of_birth ───────────────────────────────────
        dob = None
        if dob_str:
            try:
                dob = date.fromisoformat(dob_str)   # "YYYY-MM-DD"
            except ValueError:
                raise ValueError(
                    "Invalid date_of_birth format. Use YYYY-MM-DD."
                )

        # ── COPPA consent rule ────────────────────────────────────
        # Students under 13 start with consent locked.
        # All other roles are verified immediately.
        if role == UserRole.STUDENT:
            if dob is None:
                raise ValueError(
                    "date_of_birth is required for STUDENT role."
                )
            today = date.today()
            age = (
                today.year - dob.year
                - ((today.month, today.day) < (dob.month, dob.day))
            )
            is_consent_verified = age >= 13
        else:
            is_consent_verified = True

        # ── Build the User object ─────────────────────────────────
        user = User(
            full_name           = full_name,
            email               = email,
            role                = role,
            kcc_id              = kcc_id if kcc_id else None,
            date_of_birth       = dob,
            is_consent_verified = is_consent_verified,
            is_active           = True,
        )

        # set_password() hashes with bcrypt — never stores plain text
        user.set_password(password)

        # ── Persist ───────────────────────────────────────────────
        db.session.add(user)
        db.session.commit()

        return user

    # ─────────────────────────────────────────────────────────────
    #  LOGIN
    #  Called by POST /auth/login
    #
    #  What it does:
    #   1. Looks up user by email
    #   2. Checks the account is active
    #   3. Verifies the password with bcrypt
    #   4. COPPA gate: blocks under-13 students whose parent
    #      has not yet approved their account
    #   5. Returns (access_token, refresh_token, user) tuple
    #      so the route can build the response directly
    # ─────────────────────────────────────────────────────────────

    @classmethod
    def login_user(cls, email: str, password: str) -> tuple:
        """
        Authenticate a user.
        Returns (access_token, refresh_token, user) on success.
        Raises ValueError for bad credentials.
        Raises PermissionError for unverified minor accounts.
        """

        email = email.strip().lower()

        # ── Fetch user from encrypted email field (cannot compare ciphertext directly)
        user = None
        for candidate in User.query.filter_by(is_active=True).all():
            if candidate.email and candidate.email.strip().lower() == email:
                user = candidate
                break

        # Use the same error for "not found" and "wrong password"
        # so attackers cannot enumerate valid emails
        if not user or not user.check_password(password):
            raise ValueError("Invalid email or password.")

        # ── COPPA gate ────────────────────────────────────────────
        # A STUDENT who is under 13 and has not yet had their
        # account approved by a parent must be blocked at login.
        # Returning the reason is intentional — the mobile app
        # needs to show the correct screen to the user.
        if (
            user.role == UserRole.STUDENT
            and user.is_minor()
            and not user.is_consent_verified
        ):
            raise PermissionError(
                "Your account is pending parental consent. "
                "Ask your parent or guardian to approve your "
                "account using their KCC membership number."
            )

        # ── Generate tokens ───────────────────────────────────────
        additional_claims = {
            'role':  user.role.value,
            'email': user.email,
        }

        access_token  = create_access_token(
            identity=str(user.id),
            additional_claims=additional_claims
        )
        refresh_token = create_refresh_token(
            identity=str(user.id)
        )

        return access_token, refresh_token, user

    # ─────────────────────────────────────────────────────────────
    #  LOGOUT
    #  Called by POST /auth/logout
    #
    #  Adds the current JWT's unique ID (jti) to the
    #  TokenBlocklist table. The is_token_revoked() loader
    #  in main.py checks this table on every request.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def logout_user(jti: str) -> bool:
        """
        Revoke the current access token by storing its jti
        in the TokenBlocklist table.
        Returns True on success.
        """
        blocked = TokenBlocklist(jti=jti)
        db.session.add(blocked)
        db.session.commit()
        return True

    # ─────────────────────────────────────────────────────────────
    #  TOKEN BLOCKLIST CHECKER
    #  Registered in main.py as:
    #    jwt.token_in_blocklist_loader(UserController.is_token_revoked)
    #
    #  Flask-JWT-Extended calls this automatically on every
    #  request that uses @jwt_required(). If it returns True,
    #  the request is rejected with 401.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def is_token_revoked(jwt_header: dict, jwt_payload: dict) -> bool:
        """
        Return True if this token has been revoked (logged out).
        Flask-JWT-Extended calls this on every protected request.
        """
        jti = jwt_payload.get('jti')
        return db.session.query(
            TokenBlocklist.query.filter_by(jti=jti).exists()
        ).scalar()

    # ─────────────────────────────────────────────────────────────
    #  GET USER BY ID
    #  Called by GET /auth/me and the role_required decorator
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_user_by_id(user_id: str) -> User | None:
        """
        Fetch an active user by their UUID string.
        Returns None if not found or account is inactive.
        """
        try:
            uid = uuid.UUID(user_id)
        except (ValueError, AttributeError):
            return None

        return User.query.filter_by(id=uid, is_active=True).first()

    # ─────────────────────────────────────────────────────────────
    #  GET ALL USERS  (ADMIN only — enforced at route level)
    #  Called by GET /auth/users
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_all_users() -> list:
        """
        Return all active users as a list of dicts.
        The route that calls this must be protected by
        @role_required(['ADMIN']) from app/common/decorators.py
        """
        users = User.query.filter_by(is_active=True).all()
        return [u.to_dict() for u in users]

    # ─────────────────────────────────────────────────────────────
    #  GET USERS BY ROLE  (ADMIN / COACH use)
    #  e.g. a coach fetching all STUDENTs in their academy
    #  (academy filtering is handled in app/academy/controllers.py)
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_users_by_role(role_str: str) -> list:
        """
        Return all active users of a given role as a list of dicts.
        Raises ValueError if role_str is not a valid UserRole.
        """
        valid_roles = [r.value for r in UserRole]
        if role_str.upper() not in valid_roles:
            raise ValueError(
                f"Invalid role '{role_str}'. "
                f"Must be one of: {', '.join(valid_roles)}"
            )

        role  = UserRole(role_str.upper())
        users = User.query.filter_by(role=role, is_active=True).all()
        return [u.to_dict() for u in users]

    # ─────────────────────────────────────────────────────────────
    #  CHANGE ROLE  (replaces promote_user / user_admin)
    #  ADMIN only — enforced at route level
    #
    #  The old code had separate promote_user() and user_admin()
    #  methods for each role change. One generic method is cleaner
    #  and works for all future role changes.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def change_user_role(user_id: str, new_role_str: str) -> User:
        """
        Change a user's role. Only callable by ADMIN.
        Raises ValueError if user not found or role invalid.
        Returns the updated User object.
        """
        valid_roles = [r.value for r in UserRole]
        if new_role_str.upper() not in valid_roles:
            raise ValueError(
                f"Invalid role '{new_role_str}'. "
                f"Must be one of: {', '.join(valid_roles)}"
            )

        try:
            uid = uuid.UUID(user_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid user ID format.")

        user = User.query.filter_by(id=uid, is_active=True).first()
        if not user:
            raise ValueError("User not found.")

        user.role = UserRole(new_role_str.upper())
        db.session.commit()

        return user

    # ─────────────────────────────────────────────────────────────
    #  DEACTIVATE USER  (soft delete — ADMIN only)
    #  Sets is_active = False instead of deleting the row.
    #  Preserves scorecard and evaluation history.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def deactivate_user(user_id: str) -> bool:
        """
        Soft-delete a user by setting is_active = False.
        Their data (scorecards, evaluations) is preserved.
        Returns True on success, raises ValueError if not found.
        """
        try:
            uid = uuid.UUID(user_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid user ID format.")

        user = User.query.filter_by(id=uid, is_active=True).first()
        if not user:
            raise ValueError("User not found.")

        user.is_active = False
        db.session.commit()

        return True

    # ─────────────────────────────────────────────────────────────
    #  REACTIVATE USER  (undo soft delete — ADMIN only)
    #  Sets is_active = True for a deactivated user.
    #  Allows them to log in again.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def reactivate_user(user_id: str) -> User:
        """
        Reactivate a deactivated user by setting is_active = True.
        Returns the reactivated User object.
        Raises ValueError if user not found or already active.
        """
        try:
            uid = uuid.UUID(user_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid user ID format.")

        user = User.query.filter_by(id=uid, is_active=False).first()
        if not user:
            raise ValueError("User not found or already active.")

        user.is_active = True
        db.session.commit()

        return user

    # ─────────────────────────────────────────────────────────────
    #  UPDATE OWN PROFILE
    #  Called by PUT /auth/profile
    #  Allows the logged-in user to update their own mutable fields.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def update_profile(user_id: str, data: dict) -> 'User':
        """
        Update a user's own profile fields.
        Only full_name, email, date_of_birth, kcc_id are mutable.
        Role, is_active, is_consent_verified are NOT changeable here.
        Raises ValueError if user not found or email taken.
        """
        try:
            uid = uuid.UUID(user_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid user ID format.")

        user = User.query.filter_by(id=uid, is_active=True).first()
        if not user:
            raise ValueError("User not found.")

        if 'full_name' in data and data['full_name']:
            user.full_name = data['full_name'].strip()

        if 'email' in data and data['email']:
            new_email = data['email'].strip().lower()
            current_email = (user.email.strip().lower() if user.email else '')
            if new_email != current_email:
                existing = None
                for candidate in User.query.filter(User.email.isnot(None)).all():
                    if candidate.id != user.id and candidate.email.strip().lower() == new_email:
                        existing = candidate
                        break
                if existing:
                    raise ValueError("That email is already in use by another account.")
                user.email = new_email

        if 'kcc_id' in data:
            user.kcc_id = data['kcc_id'] or None

        if 'date_of_birth' in data and data['date_of_birth']:
            try:
                from datetime import date as dt_date
                user.date_of_birth = dt_date.fromisoformat(data['date_of_birth'])
            except ValueError:
                raise ValueError("Invalid date_of_birth format. Use YYYY-MM-DD.")

        db.session.commit()
        return user


# ─────────────────────────────────────────────────────────────────
#  DEVELOPER ACTION REQUIRED — paste these two lines into main.py
#  directly after JWTManager(app):
#
#    from app.auth.controllers import UserController
#    jwt.token_in_blocklist_loader(UserController.is_token_revoked)
#
#  This makes Flask-JWT-Extended check the TokenBlocklist table
#  on every protected request automatically.
# ─────────────────────────────────────────────────────────────────


# ═══════════════════════════════════════════════════════════════════
#  MODULE-LEVEL WRAPPER FUNCTIONS FOR ROUTES
#  These are thin wrappers that allow routes.py to import functions
#  instead of using the UserController class directly.
# ═══════════════════════════════════════════════════════════════════

def register_user(email, password, full_name, role, date_of_birth=None, kcc_id=None):
    """
    Wrapper around UserController.create_user() for routes.
    """
    data = {
        'email': email,
        'password': password,
        'full_name': full_name,
        'role': role,
        'date_of_birth': date_of_birth,
        'kcc_id': kcc_id,
    }
    return UserController.create_user(data)


def login_user(email, password):
    """
    Wrapper around UserController.login_user() for routes.
    Returns (access_token, refresh_token, user) tuple.
    """
    return UserController.login_user(email, password)


def refresh_access_token(user_id):
    """
    Wrapper to get a user by ID for token refresh.
    """
    return UserController.get_user_by_id(user_id)


def logout_user(jti):
    """
    Wrapper around UserController.logout_user() for routes.
    """
    return UserController.logout_user(jti)


def get_user_by_id(user_id):
    """
    Wrapper around UserController.get_user_by_id() for routes.
    """
    return UserController.get_user_by_id(user_id)


def is_token_revoked(jwt_header, jwt_payload):
    """
    Wrapper for the token blocklist callback.
    Register with: jwt.token_in_blocklist_loader(is_token_revoked)
    """
    return UserController.is_token_revoked(jwt_header, jwt_payload)