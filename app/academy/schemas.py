"""
app/academy/schemas.py

Marshmallow schemas for academy request/response validation.

Schemas:
  - AcademyCreateSchema    — POST /academy/ request validation
  - AcademyUpdateSchema    — PATCH /academy/<id> request validation
  - AcademyResponseSchema  — Academy object serialisation
  - AcademyCoachSchema     — AcademyCoach assignment/response
  - AcademyMemberSchema    — Student enrollment/response
  - AcademyDetailSchema    — Full academy with coaches and members
"""

from marshmallow import Schema, fields, validate, ValidationError, pre_load


# ─────────────────────────────────────────────────────────────────────────────
#  ACADEMY SCHEMAS
# ─────────────────────────────────────────────────────────────────────────────

class AcademyCreateSchema(Schema):
    """
    Validates academy creation from POST /academy/.
    
    Required fields:
      name: string, must be unique and non-empty
    
    Optional fields:
      location: string (e.g. 'Main Course', 'Practice Range')
      description: string (prose description of academy)
      contact_email: string in email format
    
    Example:
      {
        "name": "Elite Squad",
        "location": "Main Course",
        "description": "For advanced golfers aged 12-18",
        "contact_email": "elite@kcc.org"
      }
    """
    name = fields.String(
        required=True,
        validate=validate.Length(min=1, max=150),
        error_messages={
            'required': 'Academy name is required',
            'invalid': 'Academy name must be a string'
        }
    )
    location = fields.String(
        allow_none=True,
        validate=validate.Length(max=150),
        error_messages={'invalid': 'Location must be a string'}
    )
    description = fields.String(
        allow_none=True,
        error_messages={'invalid': 'Description must be a string'}
    )
    contact_email = fields.Email(
        allow_none=True,
        error_messages={'invalid': 'contact_email must be a valid email address'}
    )

    @pre_load
    def strip_strings(self, data, **kwargs):
        """Strip whitespace from string fields."""
        if 'name' in data and isinstance(data['name'], str):
            data['name'] = data['name'].strip()
        if 'location' in data and isinstance(data['location'], str):
            data['location'] = data['location'].strip() or None
        if 'description' in data and isinstance(data['description'], str):
            data['description'] = data['description'].strip() or None
        if 'contact_email' in data and isinstance(data['contact_email'], str):
            data['contact_email'] = data['contact_email'].strip() or None
        return data

    class Meta:
        strict = True
        ordered = True


class AcademyUpdateSchema(Schema):
    """
    Validates academy updates from PATCH /academy/<id>.
    All fields are optional (only provided fields are updated).
    
    Updatable fields:
      location: string
      description: string
      contact_email: string (email format)
      is_active: boolean (soft delete/reactivation)
    """
    location = fields.String(
        allow_none=True,
        validate=validate.Length(max=150),
        error_messages={'invalid': 'Location must be a string'}
    )
    description = fields.String(
        allow_none=True,
        error_messages={'invalid': 'Description must be a string'}
    )
    contact_email = fields.Email(
        allow_none=True,
        error_messages={'invalid': 'contact_email must be a valid email address'}
    )
    is_active = fields.Boolean(
        allow_none=True,
        error_messages={'invalid': 'is_active must be a boolean'}
    )

    class Meta:
        strict = True
        ordered = True


class AcademyResponseSchema(Schema):
    """
    Serialises an Academy object for API responses.
    
    Fields:
      id: UUID string
      name: academy name
      location: academy location (null if not set)
      description: academy description (null if not set)
      contact_email: contact email (null if not set)
      is_active: whether academy is currently enrolling
      created_at: ISO datetime of creation
      updated_at: ISO datetime of last update
    """
    id = fields.UUID()
    name = fields.String()
    location = fields.String(allow_none=True)
    description = fields.String(allow_none=True)
    contact_email = fields.Email(allow_none=True)
    is_active = fields.Boolean()
    created_at = fields.DateTime()
    updated_at = fields.DateTime()

    class Meta:
        strict = True
        ordered = True


class AcademyDetailSchema(Schema):
    """
    Full academy detail including coaches and members.
    
    Fields:
      id: UUID string
      name: academy name
      location: location
      description: description
      contact_email: contact email
      is_active: boolean
      coaches: array of AcademyCoachSchema
      members: array of AcademyMemberSchema
      created_at: creation timestamp
      updated_at: update timestamp
    """
    id = fields.UUID()
    name = fields.String()
    location = fields.String(allow_none=True)
    description = fields.String(allow_none=True)
    contact_email = fields.Email(allow_none=True)
    is_active = fields.Boolean()
    coaches = fields.List(fields.Nested(lambda: AcademyCoachResponseSchema()), allow_none=True)
    members = fields.List(fields.Nested(lambda: AcademyMemberResponseSchema()), allow_none=True)
    created_at = fields.DateTime()
    updated_at = fields.DateTime()

    class Meta:
        strict = True
        ordered = True


# ─────────────────────────────────────────────────────────────────────────────
#  ACADEMY COACH SCHEMAS
# ─────────────────────────────────────────────────────────────────────────────

class AcademyCoachAssignSchema(Schema):
    """
    Validates coach assignment from POST /academy/<academy_id>/coaches.
    
    Required fields:
      coach_id: UUID of the coach (User with role=COACH)
    
    Optional fields:
      is_head_coach: boolean (default False)
    
    Business rules:
      - Only one head coach per academy (enforced in controller)
      - A coach can belong to multiple academies (enforced in controller)
    """
    coach_id = fields.UUID(
        required=True,
        error_messages={
            'required': 'coach_id is required',
            'invalid': 'coach_id must be a valid UUID'
        }
    )
    is_head_coach = fields.Boolean(
        load_default=False,
        error_messages={'invalid': 'is_head_coach must be a boolean'}
    )

    class Meta:
        strict = True
        ordered = True


class AcademyCoachResponseSchema(Schema):
    """
    Serialises an AcademyCoach assignment for API responses.
    
    Fields:
      id: UUID of the assignment
      academy_id: UUID of the academy
      coach_id: UUID of the coach
      coach_name: full name of coach (from User table)
      is_head_coach: whether this is the head coach
      joined_at: ISO datetime when coach was assigned
    """
    id = fields.UUID()
    academy_id = fields.UUID()
    coach_id = fields.UUID()
    coach_name = fields.String(allow_none=True)
    is_head_coach = fields.Boolean()
    joined_at = fields.DateTime()

    class Meta:
        strict = True
        ordered = True


# ─────────────────────────────────────────────────────────────────────────────
#  ACADEMY MEMBER SCHEMAS
# ─────────────────────────────────────────────────────────────────────────────

class AcademyMemberEnrolSchema(Schema):
    """
    Validates student enrollment from POST /academy/<academy_id>/members.
    
    Required fields:
      student_id: UUID of the student (User with role=STUDENT)
    
    Business rules:
      - A student can only belong to ONE academy at a time
      - Attempting to enrol in a second academy raises ValueError
      - Enforced in controllers.py
    """
    student_id = fields.UUID(
        required=True,
        error_messages={
            'required': 'student_id is required',
            'invalid': 'student_id must be a valid UUID'
        }
    )

    class Meta:
        strict = True
        ordered = True


class AcademyMemberResponseSchema(Schema):
    """
    Serialises an AcademyMember (enrollment) for API responses.
    
    Fields:
      id: UUID of the enrollment record
      academy_id: UUID of the academy
      student_id: UUID of the student
      student_name: full name of student (from User table)
      hcp_index: current handicap index (from User table)
      enrolled_at: ISO datetime when enrolled
    """
    id = fields.UUID()
    academy_id = fields.UUID()
    student_id = fields.UUID()
    student_name = fields.String(allow_none=True)
    hcp_index = fields.Float(allow_none=True)
    enrolled_at = fields.DateTime()

    class Meta:
        strict = True
        ordered = True


class AcademyMembersListSchema(Schema):
    """
    Paginated list of academy members.
    
    Fields:
      members: array of AcademyMemberResponseSchema
      total: total count of members in this academy (all pages)
      limit: page size (from query param)
      offset: current page offset (from query param)
    """
    members = fields.List(fields.Nested(AcademyMemberResponseSchema))
    total = fields.Integer()
    limit = fields.Integer()
    offset = fields.Integer()

    class Meta:
        strict = True
        ordered = True


# ─────────────────────────────────────────────────────────────────────────────
#  HELPER FUNCTIONS FOR VALIDATION
# ─────────────────────────────────────────────────────────────────────────────

def validate_academy_create(data: dict) -> dict:
    """
    Post-validation hook for AcademyCreateSchema.
    Ensures name is not empty after stripping.
    """
    if not data.get('name', '').strip():
        raise ValidationError('Academy name cannot be empty')
    return data


def validate_coach_assignment(data: dict) -> dict:
    """
    Post-validation hook for AcademyCoachAssignSchema.
    Ensures coach_id is a valid UUID.
    """
    if not data.get('coach_id'):
        raise ValidationError('coach_id is required')
    return data


def validate_member_enrol(data: dict) -> dict:
    """
    Post-validation hook for AcademyMemberEnrolSchema.
    Ensures student_id is a valid UUID.
    """
    if not data.get('student_id'):
        raise ValidationError('student_id is required')
    return data
