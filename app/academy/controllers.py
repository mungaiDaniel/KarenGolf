import uuid
import datetime

from app.database.database import db
from app.academy.model import Academy, AcademyCoach, AcademyMember
from app.auth.model import User, UserRole


class AcademyController:

    # ─────────────────────────────────────────────────────────────
    #  CREATE ACADEMY
    #  Called by POST /academy/
    #  ADMIN only
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def create_academy(data: dict) -> Academy:
        """
        Create a new academy.

        Args:
            data: dict with name (required), location,
                  description, contact_email

        Returns:
            Saved Academy object

        Raises:
            ValueError: duplicate name or missing name
        """
        name          = data.get('name', '').strip()
        location      = data.get('location', '').strip() or None
        description   = data.get('description', '').strip() or None
        contact_email = data.get('contact_email', '').strip() or None

        if not name:
            raise ValueError("Academy name is required.")

        existing = Academy.query.filter(
            db.func.lower(Academy.name) == name.lower()
        ).first()
        if existing:
            raise ValueError(
                f"An academy named '{name}' already exists."
            )

        academy = Academy(
            name          = name,
            location      = location,
            description   = description,
            contact_email = contact_email,
        )
        db.session.add(academy)
        db.session.commit()
        return academy

    # ─────────────────────────────────────────────────────────────
    #  GET ALL ACADEMIES
    #  Called by GET /academy/
    #  PUBLIC — no auth required
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_all_academies() -> list:
        """Return all active academies as a list of dicts."""
        academies = Academy.query.filter_by(is_active=True).all()
        return [a.to_dict() for a in academies]

    # ─────────────────────────────────────────────────────────────
    #  GET ACADEMY BY ID
    #  Called by GET /academy/<academy_id>
    #  PUBLIC — no auth required
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_academy(academy_id: str) -> Academy:
        """
        Fetch an academy by ID including coaches and members.

        Raises:
            ValueError: not found
        """
        try:
            aid = uuid.UUID(academy_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy ID format.")

        academy = Academy.query.filter_by(id=aid, is_active=True).first()
        if not academy:
            raise ValueError("Academy not found.")
        return academy

    # ─────────────────────────────────────────────────────────────
    #  UPDATE ACADEMY
    #  Called by PATCH /academy/<academy_id>
    #  ADMIN only
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def update_academy(academy_id: str, data: dict) -> Academy:
        """
        Partially update an academy's details.

        Raises:
            ValueError: not found
        """
        try:
            aid = uuid.UUID(academy_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy ID format.")

        academy = Academy.query.filter_by(id=aid, is_active=True).first()
        if not academy:
            raise ValueError("Academy not found.")

        updatable = ['name', 'location', 'description', 'contact_email']
        for field in updatable:
            if field in data:
                value = data[field]
                if isinstance(value, str):
                    value = value.strip() or None
                setattr(academy, field, value)

        academy.updated_at = datetime.datetime.utcnow()
        db.session.commit()
        return academy

    # ─────────────────────────────────────────────────────────────
    #  DELETE ACADEMY (soft delete)
    #  Called by DELETE /academy/<academy_id>
    #  ADMIN only
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def delete_academy(academy_id: str) -> bool:
        """
        Soft-delete an academy.

        Raises:
            ValueError: not found
        """
        try:
            aid = uuid.UUID(academy_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy ID format.")

        academy = Academy.query.filter_by(id=aid, is_active=True).first()
        if not academy:
            raise ValueError("Academy not found.")

        academy.is_active  = False
        academy.updated_at = datetime.datetime.utcnow()
        db.session.commit()
        return True


# ─────────────────────────────────────────────────────────────────────────────


class AcademyCoachController:

    # ─────────────────────────────────────────────────────────────
    #  ASSIGN COACH TO ACADEMY
    #  Called by POST /academy/<academy_id>/coaches
    #  ADMIN only
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def assign_coach(academy_id: str, data: dict) -> AcademyCoach:
        """
        Assign a coach to an academy.

        Args:
            academy_id: UUID string
            data: { coach_id, is_head_coach (optional) }

        Returns:
            AcademyCoach record

        Raises:
            ValueError: academy/coach not found, duplicate, or
                        head coach already exists
        """
        coach_id_str  = data.get('coach_id', '').strip()
        is_head_coach = bool(data.get('is_head_coach', False))

        try:
            aid = uuid.UUID(academy_id)
            cid = uuid.UUID(coach_id_str)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy or coach ID format.")

        academy = Academy.query.filter_by(id=aid, is_active=True).first()
        if not academy:
            raise ValueError("Academy not found.")

        coach = User.query.filter_by(
            id=cid, is_active=True, role=UserRole.COACH
        ).first()
        if not coach:
            raise ValueError(
                "User not found or is not a COACH."
            )

        # ── Duplicate check ───────────────────────────────────────
        existing = AcademyCoach.query.filter_by(
            academy_id=aid, coach_id=cid
        ).first()
        if existing:
            raise ValueError(
                f"{coach.full_name} is already assigned to this academy."
            )

        # ── Head coach uniqueness ─────────────────────────────────
        if is_head_coach:
            current_head = AcademyCoach.query.filter_by(
                academy_id=aid, is_head_coach=True
            ).first()
            if current_head:
                raise ValueError(
                    "This academy already has a head coach. "
                    "Remove the current head coach before assigning a new one."
                )

        ac = AcademyCoach(
            academy_id    = aid,
            coach_id      = cid,
            is_head_coach = is_head_coach,
        )
        db.session.add(ac)
        db.session.commit()
        return ac

    # ─────────────────────────────────────────────────────────────
    #  GET ALL COACHES FOR ACADEMY
    #  Called by GET /academy/<academy_id>/coaches
    #  All authenticated roles
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_coaches(academy_id: str) -> list:
        """
        Return all coaches assigned to an academy.

        Raises:
            ValueError: academy not found
        """
        try:
            aid = uuid.UUID(academy_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy ID format.")

        academy = Academy.query.filter_by(id=aid, is_active=True).first()
        if not academy:
            raise ValueError("Academy not found.")

        coaches = AcademyCoach.query.filter_by(academy_id=aid).all()
        return [c.to_dict() for c in coaches]

    # ─────────────────────────────────────────────────────────────
    #  REMOVE COACH FROM ACADEMY
    #  Called by DELETE /academy/<academy_id>/coaches/<coach_id>
    #  ADMIN only
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def remove_coach(academy_id: str, coach_id: str) -> bool:
        """
        Remove a coach from an academy.

        Raises:
            ValueError: not found
        """
        try:
            aid = uuid.UUID(academy_id)
            cid = uuid.UUID(coach_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy or coach ID format.")

        ac = AcademyCoach.query.filter_by(
            academy_id=aid, coach_id=cid
        ).first()
        if not ac:
            raise ValueError(
                "This coach is not assigned to this academy."
            )

        db.session.delete(ac)
        db.session.commit()
        return True


# ─────────────────────────────────────────────────────────────────────────────


class AcademyMemberController:

    # ─────────────────────────────────────────────────────────────
    #  ENROL STUDENT INTO ACADEMY
    #  Called by POST /academy/<academy_id>/members
    #  ADMIN and COACH only
    #
    #  A student can belong to only ONE academy at a time.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def enrol_student(academy_id: str, data: dict) -> AcademyMember:
        """
        Enrol a student into an academy.

        A student can only be in ONE academy at a time.
        Attempting to enrol in a second raises ValueError.

        Args:
            academy_id: UUID string
            data: { student_id }

        Returns:
            AcademyMember record

        Raises:
            ValueError: academy/student not found, student already
                        enrolled in this or another academy
        """
        student_id_str = data.get('student_id', '').strip()

        try:
            aid = uuid.UUID(academy_id)
            sid = uuid.UUID(student_id_str)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy or student ID format.")

        academy = Academy.query.filter_by(id=aid, is_active=True).first()
        if not academy:
            raise ValueError("Academy not found.")

        student = User.query.filter_by(
            id=sid, is_active=True, role=UserRole.STUDENT
        ).first()
        if not student:
            raise ValueError(
                "User not found or is not a STUDENT."
            )

        # ── Already enrolled in THIS academy ──────────────────────
        existing = AcademyMember.query.filter_by(
            academy_id=aid, student_id=sid
        ).first()
        if existing:
            raise ValueError(
                f"{student.full_name} is already enrolled in this academy."
            )

        # ── Already enrolled in ANOTHER academy ───────────────────
        # A student can only belong to one academy at a time
        other = AcademyMember.query.filter_by(student_id=sid).first()
        if other:
            other_academy = Academy.query.get(other.academy_id)
            raise ValueError(
                f"{student.full_name} is already enrolled in "
                f"'{other_academy.name if other_academy else 'another academy'}'. "
                f"Remove them first before enrolling in a new academy."
            )

        member = AcademyMember(
            academy_id = aid,
            student_id = sid,
        )
        db.session.add(member)
        db.session.commit()
        return member

    # ─────────────────────────────────────────────────────────────
    #  GET ALL MEMBERS OF ACADEMY
    #  Called by GET /academy/<academy_id>/members
    #  COACH and ADMIN only
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_members(
        academy_id: str,
        limit:      int = 50,
        offset:     int = 0,
    ) -> dict:
        """
        Return all students enrolled in an academy.

        Includes current handicap index for each student.
        Sorted by current_hcp_index ascending (best player first).

        Returns:
            dict: { members, total, limit, offset }

        Raises:
            ValueError: academy not found
        """
        try:
            aid = uuid.UUID(academy_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy ID format.")

        academy = Academy.query.filter_by(id=aid, is_active=True).first()
        if not academy:
            raise ValueError("Academy not found.")

        total = AcademyMember.query.filter_by(academy_id=aid).count()

        members = (
            AcademyMember.query
            .filter_by(academy_id=aid)
            .join(User, AcademyMember.student_id == User.id)
            .order_by(User.current_hcp_index.asc())
            .limit(limit)
            .offset(offset)
            .all()
        )

        return {
            'academy_id': str(aid),
            'total'     : total,
            'limit'     : limit,
            'offset'    : offset,
            'members'   : [m.to_dict() for m in members],
        }

    # ─────────────────────────────────────────────────────────────
    #  REMOVE STUDENT FROM ACADEMY
    #  Called by DELETE /academy/<academy_id>/members/<student_id>
    #  ADMIN only
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def remove_member(academy_id: str, student_id: str) -> bool:
        """
        Remove a student from an academy.

        Raises:
            ValueError: not found
        """
        try:
            aid = uuid.UUID(academy_id)
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy or student ID format.")

        member = AcademyMember.query.filter_by(
            academy_id=aid, student_id=sid
        ).first()
        if not member:
            raise ValueError(
                "This student is not enrolled in this academy."
            )

        db.session.delete(member)
        db.session.commit()
        return True

    # ─────────────────────────────────────────────────────────────
    #  GET ACADEMY FOR A STUDENT
    #  Called by GET /academy/my-academy
    #  STUDENT only — returns the academy they belong to
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_student_academy(student_id: str) -> dict:
        """
        Return the academy a student is enrolled in.

        Returns:
            dict with academy + member details,
            or None if not enrolled in any academy

        Raises:
            ValueError: invalid student ID
        """
        try:
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid student ID format.")

        member = AcademyMember.query.filter_by(student_id=sid).first()
        if not member:
            return None

        academy = Academy.query.filter_by(
            id=member.academy_id, is_active=True
        ).first()
        if not academy:
            return None

        coaches = AcademyCoach.query.filter_by(
            academy_id=academy.id
        ).all()

        return {
            'academy'    : academy.to_dict(),
            'enrolled_at': member.enrolled_at.isoformat(),
            'coaches'    : [c.to_dict() for c in coaches],
        }