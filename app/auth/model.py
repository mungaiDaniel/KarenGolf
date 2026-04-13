import uuid
import datetime
from enum import Enum as PyEnum

from sqlalchemy import Column, String, DateTime, Boolean, Numeric, Enum
from sqlalchemy.dialects.postgresql import UUID
from flask_jwt_extended import create_access_token, create_refresh_token
from flask_bcrypt import generate_password_hash, check_password_hash
from sqlalchemy.orm import relationship

from app.database.database import db
from app.utils.encryption import EncryptedString  # AES-256-GCM field encryption


# ─────────────────────────────────────────────
#  Role Enum — matches the KCC blueprint exactly
#  STUDENT  → junior golfer
#  COACH    → academy coach
#  PARENT   → guardian (read-only on chat)
#  ADMIN    → KCC administrator (full access)
# ─────────────────────────────────────────────

class UserRole(str, PyEnum):
    STUDENT = 'STUDENT'
    COACH   = 'COACH'
    PARENT  = 'PARENT'
    ADMIN   = 'ADMIN'


# ─────────────────────────────────────────────
#  Token Blocklist — tracks invalidated JWTs
#  Used by the logout endpoint and the
#  jwt.token_in_blocklist_loader callback
# ─────────────────────────────────────────────

class TokenBlocklist(db.Model):
    __tablename__ = 'token_blocklist'

    id         = Column(db.Integer, primary_key=True, autoincrement=True)
    jti        = Column(String(36), nullable=False, unique=True, index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    def __repr__(self):
        return f'<TokenBlocklist jti={self.jti}>'


# ─────────────────────────────────────────────
#  User Model
# ─────────────────────────────────────────────

class User(db.Model):
    __tablename__ = 'users'

    # ── Primary Key ──────────────────────────
    # UUID instead of Integer — required by the
    # blueprint for all cross-table FK references
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # ── Identity Fields ──────────────────────
    # PII fields encrypted at rest with AES-256-GCM (Blueprint v3.0 §2.3).
    # The EncryptedString TypeDecorator encrypts on write and decrypts on read
    # transparently — no changes needed in controllers or routes.
    #
    # IMPORTANT: Because AES-GCM uses a random nonce, two identical plaintexts
    # produce different ciphertext. The DB-level UNIQUE index on `email` is
    # intentionally REMOVED — uniqueness is enforced in UserController.create_user()
    # via a full query + decrypt loop before insertion.
    full_name = Column(EncryptedString(300), nullable=False)
    email     = Column(EncryptedString(350), nullable=False, index=False)

    # password stored as bcrypt hash (never md5)
    # String(256) is enough for a bcrypt hash
    password_hash = Column(String(256), nullable=False)

    # ── Role ─────────────────────────────────
    # Uses the UserRole enum above.
    # SQLAlchemy Enum maps to a PostgreSQL ENUM type.
    role = Column(
        Enum(UserRole, name='user_role_enum'),
        nullable=False,
        default=UserRole.STUDENT
    )

    # ── KCC Membership ───────────────────────
    # Karen Country Club membership number.
    # Used for the Verifiable Parental Consent
    # (VPC) deferred-link flow — a student under
    # 13 provides their guardian's kcc_id at
    # registration to trigger the consent request.
    kcc_id = Column(String(20), unique=True, nullable=True)

    # ── COPPA / GDPR-K Consent Flag ──────────
    # Defaults to False for everyone.
    # Set to True automatically when:
    #   - role == STUDENT and age >= 13
    #   - A PARENT approves the pending request
    #     for a student under 13
    # While False, a STUDENT under 13 CANNOT:
    #   - submit scorecards
    #   - send chat messages
    #   - be tracked with GPS or photos
    is_consent_verified = Column(Boolean, default=False, nullable=False)

    # ── Date of Birth ─────────────────────────
    # Required for STUDENT role. Encrypted at rest.
    # Stored as 'YYYY-MM-DD' string so AES-GCM can encrypt it.
    # Decrypted back to string by EncryptedString on read;
    # is_minor() parses it with datetime.date.fromisoformat().
    date_of_birth = Column(EncryptedString(100), nullable=True)

    # ── WHS 2024 Handicap Index ───────────────
    # Updated exclusively by the handicap engine
    # (app/handicap/engine.py) after each round.
    # The database has NO trigger for this —
    # the API has sole authority over this value.
    current_hcp_index = Column(Numeric(4, 1), default=0.0, nullable=False)

    # ── Account Status ────────────────────────
    is_active = Column(Boolean, default=True, nullable=False)

    # ── Timestamps ────────────────────────────
    created_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        nullable=False
    )
    updated_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow,
        nullable=False
    )

    # ─────────────────────────────────────────
    #  PASSWORD METHODS
    # ─────────────────────────────────────────

    def set_password(self, password: str) -> None:
        """
        Hash the plain-text password with bcrypt and store it.
        Called during registration. Never store plain text.
        """
        hash_obj = generate_password_hash(password)
        self.password_hash = hash_obj if isinstance(hash_obj, str) else hash_obj.decode('utf-8')

    def check_password(self, password: str) -> bool:
        """
        Verify a plain-text password against the stored bcrypt hash.
        Returns True if correct, False otherwise.
        Called during login.
        """
        return check_password_hash(self.password_hash, password)

    # ─────────────────────────────────────────
    #  COPPA HELPER
    # ─────────────────────────────────────────

    def is_minor(self) -> bool:
        """
        Returns True if this user is under 13 years old.
        Used to enforce COPPA/GDPR-K consent requirements.
        Returns False if date_of_birth is not set or cannot be parsed.

        NOTE: date_of_birth is stored and decrypted as an ISO string
        ('YYYY-MM-DD') via EncryptedString. We parse it here with
        datetime.date.fromisoformat() before doing the age calculation.
        """
        if not self.date_of_birth:
            return False
        try:
            if isinstance(self.date_of_birth, datetime.date):
                dob = self.date_of_birth
            else:
                dob = datetime.date.fromisoformat(str(self.date_of_birth))
        except (ValueError, TypeError):
            return False

        today = datetime.date.today()
        age = (
            today.year - dob.year
            - ((today.month, today.day) < (dob.month, dob.day))
        )
        return age < 13

    # ─────────────────────────────────────────
    #  TOKEN GENERATION
    # ─────────────────────────────────────────

    def generate_auth_token(self) -> str:
        """
        Generate a short-lived JWT access token for this user.

        Identity  : str(self.id)  — the user's UUID as a string
        Claims    : role, email   — available in get_jwt() on every request

        The role claim is used by the role_required() decorator in
        app/common/decorators.py to protect endpoints by role.
        """
        additional_claims = {
            'role':  self.role.value,
            'email': self.email,
        }
        return create_access_token(
            identity=str(self.id),
            additional_claims=additional_claims
        )

    def generate_refresh_token(self) -> str:
        """
        Generate a long-lived JWT refresh token for this user.
        Used by POST /auth/refresh to issue a new access token
        without requiring the user to log in again.
        """
        return create_refresh_token(identity=str(self.id))

    # ─────────────────────────────────────────
    #  SERIALIZATION
    # ─────────────────────────────────────────

    def to_dict(self) -> dict:
        """
        Return a safe public representation of this user.
        NEVER includes password_hash.
        Used in API responses for /auth/register, /auth/login, /auth/me.
        """

        # date_of_birth may be a date object (from Python parse) or
        # a string (from decrypted DB field). Normalize to ISO string.
        dob_val = self.date_of_birth
        if dob_val is None:
            dob_iso = None
        elif hasattr(dob_val, 'isoformat'):
            dob_iso = dob_val.isoformat()
        else:
            dob_iso = str(dob_val)

        return {
            'id':                   str(self.id),
            'full_name':            self.full_name,
            'email':                self.email,
            'role':                 self.role.value,
            'kcc_id':               self.kcc_id,
            'is_consent_verified':  self.is_consent_verified,
            'date_of_birth':        dob_iso,
            'current_hcp_index':    float(self.current_hcp_index),
            'is_active':            self.is_active,
            'created_at':           self.created_at.isoformat(),
            'updated_at':           self.updated_at.isoformat(),
        }

    # ─────────────────────────────────────────
    #  RELATIONSHIPS
    # ─────────────────────────────────────────

    # One User (STUDENT) → many Scorecards
    # Cascade: delete user → delete their scorecards
    scorecards = relationship(
        'Scorecard',
        foreign_keys='Scorecard.student_id',
        back_populates='student',
        cascade='all, delete-orphan',
        lazy='dynamic'
    )

    # One User (STUDENT) → many Evaluations (as student being evaluated)
    # Back-popululates Evaluation.student — allows student.evaluations_received
    evaluations_received = relationship(
        'Evaluation',
        foreign_keys='Evaluation.student_id',
        back_populates='student',
        cascade='all, delete-orphan',
        lazy='dynamic'
    )

    # One User (COACH) → many Evaluations (as coach conducting evaluation)
    # Back-populates Evaluation.coach — allows coach.evaluations_given
    evaluations_given = relationship(
        'Evaluation',
        foreign_keys='Evaluation.coach_id',
        back_populates='coach',
        cascade='all, delete-orphan',
        lazy='dynamic'
    )

    # One User (COACH) → many CoachEvaluations (as coach being rated)
    # Back-populates CoachEvaluation.coach — allows coach.coach_ratings_received
    coach_ratings_received = relationship(
        'CoachEvaluation',
        foreign_keys='CoachEvaluation.coach_id',
        back_populates='coach',
        cascade='all, delete-orphan',
        lazy='dynamic'
    )

    # One User (STUDENT) → many CoachEvaluations (as author/rater)
    # Back-populates CoachEvaluation.author — allows user.coach_feedback_given
    coach_feedback_given = relationship(
        'CoachEvaluation',
        foreign_keys='CoachEvaluation.author_id',
        back_populates='author',
        cascade='all, delete-orphan',
        lazy='dynamic'
    )

    # One User (STUDENT) → many PendingApprovals (as the minor requesting consent)
    # Reverse side of PendingApproval.student in app/consent/model.py
    pending_approvals = relationship(
        'PendingApproval',
        foreign_keys='PendingApproval.student_id',
        back_populates='student',
        cascade='all, delete-orphan',
        lazy='dynamic'
    )

    # One User (PARENT) → many ParentChildMap entries (as the parent)
    # Reverse side of ParentChildMap.parent in app/consent/model.py
    children = relationship(
        'ParentChildMap',
        foreign_keys='ParentChildMap.parent_id',
        back_populates='parent',
        cascade='all, delete-orphan',
        lazy='dynamic'
    )

    # One User (STUDENT) → many ParentChildMap entries (as the child)
    # Reverse side of ParentChildMap.child in app/consent/model.py
    parents = relationship(
        'ParentChildMap',
        foreign_keys='ParentChildMap.child_id',
        back_populates='child',
        cascade='all, delete-orphan',
        lazy='dynamic'
    )

    def __repr__(self):
        return f'<User {self.email} | {self.role.value}>'