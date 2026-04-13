import uuid
import datetime
from typing import Optional

from app.database.database import db
from app.event.model import Event, Attendance, EventRSVP
from app.auth.model import User, UserRole


class EventController:

    @staticmethod
    def create_event(creator_id: str, data: dict) -> Event:
        """Create a new academy event. COACH or ADMIN."""
        academy_id  = data.get('academy_id', '').strip()
        title       = data.get('title', '').strip()
        start_str   = data.get('start_time', '').strip()
        end_str     = data.get('end_time', '').strip()

        if not all([academy_id, title, start_str, end_str]):
            raise ValueError(
                "academy_id, title, start_time, and end_time are required."
            )

        try:
            start_time = datetime.datetime.fromisoformat(start_str)
            end_time   = datetime.datetime.fromisoformat(end_str)
        except ValueError:
            raise ValueError(
                "start_time and end_time must be ISO format "
                "(e.g. 2026-04-12T14:00:00)."
            )

        if end_time <= start_time:
            raise ValueError("end_time must be after start_time.")

        try:
            aid = uuid.UUID(academy_id)
            cid = uuid.UUID(creator_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy_id or creator_id format.")

        event = Event(
            academy_id  = aid,
            created_by  = cid,
            title       = title,
            description = data.get('description', '').strip() or None,
            location    = data.get('location', '').strip() or None,
            start_time  = start_time,
            end_time    = end_time,
            event_type  = data.get('event_type', 'CLASS').upper(),
        )
        db.session.add(event)
        db.session.commit()
        return event

    @staticmethod
    def get_academy_events(
        academy_id: str,
        upcoming_only: bool = True,
        limit: int = 50,
    ) -> list:
        """Return events for an academy."""
        try:
            aid = uuid.UUID(academy_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy_id format.")

        query = Event.query.filter_by(academy_id=aid, is_active=True)
        if upcoming_only:
            query = query.filter(
                Event.start_time >= datetime.datetime.utcnow()
            )
        events = (
            query
            .order_by(Event.start_time.asc())
            .limit(limit).all()
        )
        return [e.to_dict() for e in events]

    @staticmethod
    def get_event(event_id: str) -> Event:
        try:
            eid = uuid.UUID(event_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid event_id format.")
        event = Event.query.filter_by(id=eid, is_active=True).first()
        if not event:
            raise ValueError("Event not found.")
        return event

    @staticmethod
    def update_event(event_id: str, data: dict) -> Event:
        event = EventController.get_event(event_id)
        updatable = ['title', 'description', 'location', 'event_type']
        for field in updatable:
            if field in data:
                setattr(event, field, data[field])
        if 'start_time' in data:
            event.start_time = datetime.datetime.fromisoformat(data['start_time'])
        if 'end_time' in data:
            event.end_time = datetime.datetime.fromisoformat(data['end_time'])
        event.updated_at = datetime.datetime.utcnow()
        db.session.commit()
        return event

    @staticmethod
    def delete_event(event_id: str) -> bool:
        event = EventController.get_event(event_id)
        event.is_active  = False
        event.updated_at = datetime.datetime.utcnow()
        db.session.commit()
        return True

    @staticmethod
    def rsvp(event_id: str, student_id: str) -> EventRSVP:
        """Student RSVPs to an event."""
        try:
            eid = uuid.UUID(event_id)
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid event_id or student_id format.")

        event = Event.query.filter_by(id=eid, is_active=True).first()
        if not event:
            raise ValueError("Event not found.")

        existing = EventRSVP.query.filter_by(
            event_id=eid, student_id=sid
        ).first()
        if existing:
            raise ValueError("You have already RSVP'd to this event.")

        rsvp = EventRSVP(event_id=eid, student_id=sid)
        db.session.add(rsvp)
        db.session.commit()
        return rsvp

    @staticmethod
    def cancel_rsvp(event_id: str, student_id: str) -> bool:
        try:
            eid = uuid.UUID(event_id)
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid IDs.")
        rsvp = EventRSVP.query.filter_by(
            event_id=eid, student_id=sid
        ).first()
        if not rsvp:
            raise ValueError("RSVP not found.")
        db.session.delete(rsvp)
        db.session.commit()
        return True

    @staticmethod
    def bulk_save_attendance(
        event_id:   str,
        coach_id:   str,
        attendance_data: list,
    ) -> dict:
        """
        Coach saves attendance for an entire roster in one request.
        attendance_data: [{ student_id, status }]
        Uses UPSERT pattern: insert or update per student.
        """
        try:
            eid = uuid.UUID(event_id)
            cid = uuid.UUID(coach_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid event_id or coach_id format.")

        event = Event.query.filter_by(id=eid, is_active=True).first()
        if not event:
            raise ValueError("Event not found.")

        saved = 0
        valid_statuses = ['PRESENT', 'ABSENT', 'EXCUSED']

        for row in attendance_data:
            sid_str = row.get('student_id', '').strip()
            status  = row.get('status', 'ABSENT').strip().upper()

            if status not in valid_statuses:
                continue
            try:
                sid = uuid.UUID(sid_str)
            except (ValueError, AttributeError):
                continue

            existing = Attendance.query.filter_by(
                event_id=eid, student_id=sid
            ).first()
            if existing:
                existing.status      = status
                existing.recorded_by = cid
                existing.recorded_at = datetime.datetime.utcnow()
            else:
                db.session.add(Attendance(
                    event_id    = eid,
                    student_id  = sid,
                    status      = status,
                    recorded_by = cid,
                ))
            saved += 1

        db.session.commit()
        return {'saved': saved, 'event_id': str(eid)}

    @staticmethod
    def get_attendance(event_id: str) -> list:
        try:
            eid = uuid.UUID(event_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid event_id format.")
        records = (
            Attendance.query.filter_by(event_id=eid)
            .order_by(Attendance.recorded_at.asc()).all()
        )
        return [r.to_dict() for r in records]

    @staticmethod
    def generate_ics(event_id: str) -> bytes:
        """
        Generate a .ics calendar file for an event.
        Uses the icalendar library from requirements.txt.
        Returns raw bytes ready to be sent as a file download.
        """
        from icalendar import Calendar, Event as ICSEvent
        import pytz

        event = EventController.get_event(event_id)

        cal = Calendar()
        cal.add('prodid', '-//KCC Junior Golf//karengolf.co.ke//')
        cal.add('version', '2.0')
        cal.add('calscale', 'GREGORIAN')
        cal.add('method', 'PUBLISH')

        ics_event = ICSEvent()
        ics_event.add('summary', event.title)
        ics_event.add('description', event.description or '')
        ics_event.add('location', event.location or 'Karen Country Club, Nairobi')
        ics_event.add('dtstart', event.start_time.replace(
            tzinfo=pytz.timezone('Africa/Nairobi')
        ))
        ics_event.add('dtend', event.end_time.replace(
            tzinfo=pytz.timezone('Africa/Nairobi')
        ))
        ics_event.add('uid', f'{str(event.id)}@karengolf.co.ke')
        ics_event.add('organizer', 'mailto:academy@karencountryclub.org')
        ics_event.add('status', 'CONFIRMED')

        cal.add_component(ics_event)
        return cal.to_ical()