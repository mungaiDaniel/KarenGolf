import uuid
from app.database.database import db
from app.kcc_member.model import KccMember


class KccMemberController:

    @staticmethod
    def verify_kcc_id(kcc_id: str) -> dict:
        """
        Check if a KCC membership number exists and is active.
        Called during parent registration and consent flow.

        Returns dict with exists bool and member name (no sensitive data).
        Raises ValueError on invalid format.
        """
        if not kcc_id or not kcc_id.strip():
            raise ValueError("kcc_id is required.")

        member = KccMember.query.filter_by(
            member_number=kcc_id.strip().upper(),
            is_active=True
        ).first()

        if not member:
            return {
                'exists'     : False,
                'kcc_id'     : kcc_id.upper(),
                'member_name': None,
                'message'    : (
                    f"KCC ID '{kcc_id.upper()}' was not found "
                    f"in the membership registry."
                ),
            }

        return {
            'exists'     : True,
            'kcc_id'     : member.member_number,
            'member_name': member.full_name,
            'message'    : f"KCC ID '{member.member_number}' is valid.",
        }

    @staticmethod
    def get_all_members(limit: int = 100, offset: int = 0) -> dict:
        """Return paginated KCC members. ADMIN only."""
        total   = KccMember.query.count()
        members = (
            KccMember.query
            .order_by(KccMember.member_number.asc())
            .limit(limit).offset(offset).all()
        )
        return {
            'total'  : total,
            'limit'  : limit,
            'offset' : offset,
            'members': [m.to_dict() for m in members],
        }

    @staticmethod
    def upsert_member(data: dict) -> tuple:
        """
        Insert or update a single KCC member record.
        Returns (member, created_bool).
        Used by bulk import and single-record endpoints.
        """
        member_number = data.get('member_number', '').strip().upper()
        full_name     = data.get('full_name', '').strip()

        if not member_number or not full_name:
            raise ValueError("member_number and full_name are required.")

        existing = KccMember.query.filter_by(
            member_number=member_number
        ).first()

        if existing:
            existing.full_name    = full_name
            existing.phone_number = data.get('phone_number', '').strip() or None
            existing.email        = (
                data.get('email', '').strip().lower() or None
            )
            existing.is_active    = True
            db.session.commit()
            return existing, False

        member = KccMember(
            member_number = member_number,
            full_name     = full_name,
            phone_number  = data.get('phone_number', '').strip() or None,
            email         = data.get('email', '').strip().lower() or None,
        )
        db.session.add(member)
        db.session.commit()
        return member, True