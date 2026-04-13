"""app/admin/schemas.py"""
from marshmallow import Schema, fields
class RosterImportSchema(Schema):
    member_number = fields.String(required=True)
    full_name = fields.String(required=True)
    phone = fields.String(required=True)
    email = fields.Email(required=True)
