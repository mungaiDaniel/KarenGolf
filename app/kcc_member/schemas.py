"""
app/kcc_member/schemas.py

Marshmallow schemas for KCC member request/response validation.
"""

from marshmallow import Schema, fields, validate, ValidationError


class KccMemberVerifySchema(Schema):
    """
    Validates member verification request from GET /kcc-member/verify/<member_number>.
    Only the member_number is needed (passed in URL).
    """
    member_number = fields.String(
        required=True,
        validate=validate.Length(min=1, max=50),
        error_messages={
            'required': 'Member number is required',
            'invalid': 'Member number must be a string'
        }
    )

    class Meta:
        strict = True
        ordered = True


class KccMemberResponseSchema(Schema):
    """
    Serialises a KccMember object for API responses.
    
    Fields:
      id: UUID
      member_number: KCC member number (nullable for privacy)
      full_name: full name of member
      phone: contact phone
      is_active: membership status
      imported_at: when imported
    """
    id = fields.UUID()
    member_number = fields.String()
    full_name = fields.String()
    phone = fields.String()
    is_active = fields.Boolean()
    imported_at = fields.DateTime()

    class Meta:
        strict = True
        ordered = True


class KccMemberListSchema(Schema):
    """
    Paginated list of KCC members (ADMIN only).
    """
    members = fields.List(fields.Nested(KccMemberResponseSchema))
    total = fields.Integer()
    limit = fields.Integer()
    offset = fields.Integer()

    class Meta:
        strict = True
        ordered = True
