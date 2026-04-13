"""
app/event/schemas.py

Marshmallow schemas for event request/response validation.
"""

from marshmallow import Schema, fields, validate


class EventCreateSchema(Schema):
    """Validates POST /event/ request."""
    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    description = fields.String(allow_none=True)
    event_type = fields.String(
        load_default='CLASS',
        validate=validate.OneOf(['CLASS', 'CLINIC', 'TOURNAMENT', 'SOCIAL'])
    )
    academy_id = fields.UUID(allow_none=True)
    location = fields.String(allow_none=True, validate=validate.Length(max=150))
    scheduled_at = fields.DateTime(required=True)
    scheduled_end = fields.DateTime(allow_none=True)
    max_capacity = fields.Integer(load_default=30, validate=validate.Range(min=1, max=500))
    is_public = fields.Boolean(load_default=True)

    class Meta:
        strict = True


class EventResponseSchema(Schema):
    """Serialises Event object."""
    id = fields.UUID()
    title = fields.String()
    description = fields.String(allow_none=True)
    event_type = fields.String()
    academy_id = fields.UUID(allow_none=True)
    location = fields.String(allow_none=True)
    scheduled_at = fields.DateTime()
    scheduled_end = fields.DateTime(allow_none=True)
    max_capacity = fields.Integer()
    is_public = fields.Boolean()
    created_by = fields.UUID(allow_none=True)
    created_at = fields.DateTime()
    updated_at = fields.DateTime()

    class Meta:
        strict = True


class EventRSVPSchema(Schema):
    """Validates RSVP request."""
    status = fields.String(
        required=True,
        validate=validate.OneOf(['YES', 'NO', 'MAYBE'])
    )

    class Meta:
        strict = True


class AttendanceSchema(Schema):
    """Validates attendance record."""
    status = fields.String(
        required=True,
        validate=validate.OneOf(['PRESENT', 'ABSENT', 'EXCUSED'])
    )
    notes = fields.String(allow_none=True)

    class Meta:
        strict = True
