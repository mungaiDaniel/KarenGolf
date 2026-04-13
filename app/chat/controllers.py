import uuid
import datetime

from app.database.database import db
from app.chat.model import Channel, Message
from app.auth.model import User, UserRole
from app.academy.model import AcademyMember, AcademyCoach


class ChatController:

    @staticmethod
    def create_channel(creator_id: str, data: dict) -> Channel:
        """ADMIN/COACH creates a channel. ADMIN only in practice."""
        academy_id = data.get('academy_id', '').strip()
        name       = data.get('name', '').strip()
        if not academy_id or not name:
            raise ValueError("academy_id and name are required.")
        try:
            aid = uuid.UUID(academy_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy_id format.")

        channel = Channel(
            academy_id = aid,
            name       = name,
            type       = data.get('type', 'ACADEMY').upper(),
        )
        db.session.add(channel)
        db.session.commit()
        return channel

    @staticmethod
    def _check_access(user_id: str, channel_id: uuid.UUID) -> str:
        """
        Return 'write', 'read', or raise PermissionError.
        COACH/STUDENT in the academy: read+write.
        PARENT whose child is in the academy: read only.
        Others: no access.
        """
        try:
            uid = uuid.UUID(user_id)
        except (ValueError, AttributeError):
            raise PermissionError("Invalid user ID.")

        channel = Channel.query.filter_by(id=channel_id).first()
        if not channel:
            raise ValueError("Channel not found.")

        user = User.query.filter_by(id=uid, is_active=True).first()
        if not user:
            raise PermissionError("User not found.")

        if user.role == UserRole.ADMIN:
            return 'write'

        if user.role == UserRole.COACH:
            coach_link = AcademyCoach.query.filter_by(
                academy_id=channel.academy_id, coach_id=uid
            ).first()
            if coach_link:
                return 'write'

        if user.role == UserRole.STUDENT:
            member_link = AcademyMember.query.filter_by(
                academy_id=channel.academy_id, student_id=uid
            ).first()
            if member_link:
                return 'write'

        if user.role == UserRole.PARENT:
            from app.consent.model import ParentChildMap
            children = ParentChildMap.query.filter_by(parent_id=uid).all()
            child_ids = [c.child_id for c in children]
            for cid in child_ids:
                m = AcademyMember.query.filter_by(
                    academy_id=channel.academy_id, student_id=cid
                ).first()
                if m:
                    return 'read'

        raise PermissionError(
            "You do not have access to this channel."
        )

    @staticmethod
    def get_channels(academy_id: str, user_id: str) -> list:
        try:
            aid = uuid.UUID(academy_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy_id format.")
        channels = Channel.query.filter_by(academy_id=aid).all()
        result = []
        for ch in channels:
            try:
                access = ChatController._check_access(user_id, ch.id)
                d = ch.to_dict()
                d['access'] = access
                result.append(d)
            except PermissionError:
                pass  # silently exclude channels with no access
        return result

    @staticmethod
    def send_message(
        channel_id: str,
        sender_id:  str,
        content:    str,
    ) -> Message:
        """Send a message. PARENT role is blocked at this level."""
        try:
            cid = uuid.UUID(channel_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid channel_id format.")

        access = ChatController._check_access(sender_id, cid)
        if access != 'write':
            raise PermissionError(
                "Parents can monitor this channel but cannot send messages."
            )

        content = content.strip()
        if not content:
            raise ValueError("Message content cannot be empty.")

        msg = Message(
            channel_id = cid,
            sender_id  = uuid.UUID(sender_id),
            content    = content,
        )
        db.session.add(msg)
        db.session.commit()
        return msg

    @staticmethod
    def get_messages(
        channel_id: str,
        user_id:    str,
        limit:      int = 50,
        before_id:  str = None,
    ) -> list:
        """Fetch messages (both read and write users can read)."""
        try:
            cid = uuid.UUID(channel_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid channel_id format.")

        ChatController._check_access(user_id, cid)  # raises if no access

        query = Message.query.filter_by(channel_id=cid)
        if before_id:
            try:
                bid = uuid.UUID(before_id)
                pivot = Message.query.filter_by(id=bid).first()
                if pivot:
                    query = query.filter(Message.created_at < pivot.created_at)
            except (ValueError, AttributeError):
                pass

        messages = (
            query
            .order_by(Message.created_at.desc())
            .limit(limit).all()
        )
        return [m.to_dict() for m in reversed(messages)]