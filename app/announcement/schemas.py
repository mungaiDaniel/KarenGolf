"""app/announcement/schemas.py"""
from marshmallow import Schema, fields, validate
class AnnouncementCreateSchema(Schema):
    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    body = fields.String(required=True)
    type = fields.String(validate=validate.OneOf(['PUBLIC', 'INTERNAL']), load_default='PUBLIC')
    priority = fields.String(validate=validate.OneOf(['LOW', 'NORMAL', 'HIGH']), load_default='NORMAL')
class AnnouncementResponseSchema(Schema):
    id = fields.UUID()
    title = fields.String()
    body = fields.String()
    type = fields.String()
    priority = fields.String()
    created_by = fields.UUID(allow_none=True)
    is_active = fields.Boolean()
    created_at = fields.DateTime()
    updated_at = fields.DateTime()
