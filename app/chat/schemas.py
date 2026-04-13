"""app/chat/schemas.py"""
from marshmallow import Schema, fields, validate
class ChannelCreateSchema(Schema):
    name = fields.String(required=True, validate=validate.Length(min=1, max=200))
    description = fields.String(allow_none=True)
    academy_id = fields.UUID(allow_none=True)
    tournament_id = fields.UUID(allow_none=True)
    type = fields.String(required=True, validate=validate.OneOf(['ACADEMY', 'TOURNAMENT']))
class MessageCreateSchema(Schema):
    channel_id = fields.UUID(required=True)
    content = fields.String(required=True, validate=validate.Length(min=1, max=5000))
class MessageResponseSchema(Schema):
    id = fields.UUID()
    channel_id = fields.UUID()
    sender_id = fields.UUID()
    content = fields.String()
    created_at = fields.DateTime()
    updated_at = fields.DateTime()
