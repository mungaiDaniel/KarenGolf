import uuid
import datetime
from decimal import Decimal

from app.database.database import db
from app.tournament.model import Tournament, TournamentEntry
from app.auth.model import User, UserRole


class TournamentController:

    @staticmethod
    def create_tournament(creator_id: str, data: dict) -> Tournament:
        required = ['academy_id', 'title', 'date']
        missing  = [f for f in required if not data.get(f)]
        if missing:
            raise ValueError(f"Missing required fields: {', '.join(missing)}.")

        try:
            aid = uuid.UUID(data['academy_id'].strip())
            cid = uuid.UUID(creator_id)
            date = datetime.date.fromisoformat(data['date'])
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy_id, creator_id, or date format.")

        tournament = Tournament(
            academy_id     = aid,
            created_by     = cid,
            title          = data['title'].strip(),
            description    = data.get('description', '').strip() or None,
            location       = data.get('location', '').strip() or None,
            date           = date,
            type           = data.get('type', 'OPEN').upper(),
            required_hcp   = (
                Decimal(str(data['required_hcp']))
                if data.get('required_hcp') is not None else None
            ),
            required_level = (
                int(data['required_level'])
                if data.get('required_level') is not None else None
            ),
        )
        db.session.add(tournament)
        db.session.commit()
        return tournament

    @staticmethod
    def get_all(academy_id: str = None, upcoming_only: bool = True) -> list:
        query = Tournament.query.filter_by(is_active=True)
        if academy_id:
            try:
                aid = uuid.UUID(academy_id)
            except (ValueError, AttributeError):
                raise ValueError("Invalid academy_id format.")
            query = query.filter_by(academy_id=aid)
        if upcoming_only:
            query = query.filter(Tournament.date >= datetime.date.today())
        return [t.to_dict() for t in query.order_by(Tournament.date.asc()).all()]

    @staticmethod
    def get_tournament(tournament_id: str) -> Tournament:
        try:
            tid = uuid.UUID(tournament_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid tournament_id format.")
        t = Tournament.query.filter_by(id=tid, is_active=True).first()
        if not t:
            raise ValueError("Tournament not found.")
        return t

    @staticmethod
    def enter_tournament(tournament_id: str, student_id: str) -> dict:
        """
        Enter a student into a tournament after eligibility check.
        Checks: hcp index, evaluation level, consent.
        Blueprint: 'if not eligible, RSVP button is disabled/locked'.
        """
        try:
            tid = uuid.UUID(tournament_id)
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid IDs.")

        tournament = Tournament.query.filter_by(id=tid, is_active=True).first()
        if not tournament:
            raise ValueError("Tournament not found.")

        student = User.query.filter_by(
            id=sid, is_active=True, role=UserRole.STUDENT
        ).first()
        if not student:
            raise ValueError("Student not found.")

        if not student.is_consent_verified:
            raise PermissionError(
                "Your account is pending parental consent. "
                "You cannot enter tournaments until your account is verified."
            )

        # ── Eligibility gates ──────────────────────────────────────
        failures = []
        hcp = float(student.current_hcp_index)

        if tournament.required_hcp is not None:
            if hcp > float(tournament.required_hcp):
                failures.append(
                    f"Handicap Index {hcp:.1f} exceeds requirement "
                    f"(<= {float(tournament.required_hcp):.1f})."
                )

        if tournament.required_level is not None:
            from app.evaluation.model import Evaluation
            from sqlalchemy import func
            highest = (
                db.session.query(func.max(Evaluation.level))
                .filter_by(student_id=sid, passed=True)
                .scalar()
            ) or 0
            if highest < tournament.required_level:
                failures.append(
                    f"Evaluation level {highest} does not meet requirement "
                    f"(>= Level {tournament.required_level})."
                )

        if failures:
            raise PermissionError(
                "Not eligible: " + " | ".join(failures)
            )

        # ── Duplicate check ────────────────────────────────────────
        existing = TournamentEntry.query.filter_by(
            tournament_id=tid, student_id=sid
        ).first()
        if existing:
            raise ValueError("You have already entered this tournament.")

        entry = TournamentEntry(
            tournament_id = tid,
            student_id    = sid,
            hcp_at_entry  = student.current_hcp_index,
        )
        db.session.add(entry)
        db.session.commit()
        return entry.to_dict()

    @staticmethod
    def get_entries(tournament_id: str) -> list:
        try:
            tid = uuid.UUID(tournament_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid tournament_id format.")
        entries = TournamentEntry.query.filter_by(tournament_id=tid).all()
        return [e.to_dict() for e in entries]