import uuid
import datetime

from app.database.database import db
from app.announcement.model import Announcement


class AnnouncementController:

    @staticmethod
    def create(author_id: str, data: dict) -> Announcement:
        title     = data.get('title', '').strip()
        body      = data.get('body', '').strip()
        if not title or not body:
            raise ValueError("title and body are required.")

        try:
            aid = uuid.UUID(author_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid author_id.")

        academy_id_str = data.get('academy_id', None)
        academy_id = None
        if academy_id_str:
            try:
                academy_id = uuid.UUID(academy_id_str.strip())
            except (ValueError, AttributeError):
                raise ValueError("Invalid academy_id format.")

        ann = Announcement(
            author_id  = aid,
            academy_id = academy_id,
            title      = title,
            body       = body,
            type       = data.get('type', 'News'),
            priority   = data.get('priority', 'NORMAL').upper(),
            is_public  = bool(data.get('is_public', False)),
        )
        db.session.add(ann)
        db.session.commit()
        return ann

    @staticmethod
    def get_public(limit: int = 10) -> list:
        """Public landing page feed — no auth required."""
        anns = (
            Announcement.query
            .filter_by(is_public=True, is_active=True)
            .order_by(Announcement.created_at.desc())
            .limit(limit).all()
        )
        return [a.to_dict() for a in anns]

    @staticmethod
    def get_academy_feed(
        academy_id: str,
        limit: int = 30,
    ) -> list:
        """Authenticated academy feed — includes non-public posts."""
        try:
            aid = uuid.UUID(academy_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy_id format.")

        anns = (
            Announcement.query
            .filter(
                Announcement.is_active == True,
                db.or_(
                    Announcement.academy_id == aid,
                    Announcement.academy_id.is_(None),
                )
            )
            .order_by(
                # HIGH priority first, then newest
                db.case(
                    (Announcement.priority == 'HIGH', 0),
                    else_=1
                ),
                Announcement.created_at.desc()
            )
            .limit(limit).all()
        )
        return [a.to_dict() for a in anns]

    @staticmethod
    def delete(announcement_id: str) -> bool:
        try:
            aid = uuid.UUID(announcement_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid announcement_id format.")
        ann = Announcement.query.filter_by(id=aid, is_active=True).first()
        if not ann:
            raise ValueError("Announcement not found.")
        ann.is_active  = False
        ann.updated_at = datetime.datetime.utcnow()
        db.session.commit()
        return True