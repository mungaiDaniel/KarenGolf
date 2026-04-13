"""
app/event/ics_generator.py

Generate .ics (iCalendar) files for calendar integration.

Students can download events as .ics and import into Google Calendar, Outlook, etc.
"""

from app.event.model import Event
from datetime import datetime


def generate_ics(event: Event) -> str:
    """
    Generate RFC 5545 iCalendar format for an event.
    
    Args:
        event: Event object
    
    Returns:
        string in .ics format
    
    Example:
        ics_content = generate_ics(event)
        # Then serve to browser with:
        # Content-Type: text/calendar
        # Content-Disposition: attachment; filename="event.ics"
    """
    
    # RFC 5545 format timestamps (UTC, format: YYYYMMDDTHHMMSSZ)
    start = event.scheduled_at.strftime('%Y%m%dT%H%M%SZ')
    end = event.scheduled_end.strftime('%Y%m%dT%H%M%SZ') if event.scheduled_end else start
    dtstamp = datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
    
    # Escape special chars in ICS
    def escape_ics(text):
        if not text:
            return ''
        text = str(text)
        text = text.replace('\\', '\\\\')
        text = text.replace(',', '\\,')
        text = text.replace(';', '\\;')
        text = text.replace('\n', '\\n')
        return text
    
    location = escape_ics(event.location or '')
    title = escape_ics(event.title)
    description = escape_ics(event.description or '')
    
    ics = f"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Karen Country Club Golf//KCC Junior Golf Platform//EN
CALSCALE:GREGORIAN
METHOD:PUBLISH
BEGIN:VEVENT
UID:{event.id}@kccgolf.app
DTSTAMP:{dtstamp}
DTSTART:{start}
DTEND:{end}
SUMMARY:{title}
DESCRIPTION:{description}
LOCATION:{location}
STATUS:CONFIRMED
SEQUENCE:0
END:VEVENT
END:VCALENDAR"""
    
    return ics
