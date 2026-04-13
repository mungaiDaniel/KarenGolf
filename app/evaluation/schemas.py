"""
app/evaluation/schemas.py

Marshmallow schemas for evaluation request/response validation.

Schemas:
  - EvaluationSubmitSchema    — POST /evaluation request validation
  - EvaluationResponseSchema  — Evaluation object serialisation
  - ProgressionSummarySchema  — Student progression tracking per level
  - CoachEvaluationSubmitSchema    — POST /evaluation/coach-rating request
  - CoachEvaluationResponseSchema  — CoachEvaluation serialisation
  - CoachRatingAggregateSchema     — Aggregate coach rating summary
"""

from marshmallow import Schema, fields, validate, ValidationError, pre_load
from uuid import UUID


# ─────────────────────────────────────────────────────────────────────────────
#  EVALUATION SCHEMAS
# ─────────────────────────────────────────────────────────────────────────────

class EvaluationSubmitSchema(Schema):
    """
    Validates a level assessment submission from POST /evaluation.
    
    Required fields:
      student_id: UUID of student being evaluated
      coach_id: UUID of coach conducting evaluation
      level: integer 1–8
      technical_metrics: dict of level-specific metrics
      etiquette_passed: bool
      rules_passed: bool
      passed: bool (whether student passed this level)
    
    Optional fields:
      remarks: optional coach feedback text
    
    Example technical_metrics for Level 1:
      {
        "putting_score": 7,
        "putting_target": 5,
        "grip_correct": true,
        "stance_correct": true,
        "follow_through": false
      }
    """
    student_id = fields.UUID(
        required=True,
        error_messages={'required': 'student_id is required', 'invalid': 'student_id must be a valid UUID'}
    )
    coach_id = fields.UUID(
        required=True,
        error_messages={'required': 'coach_id is required', 'invalid': 'coach_id must be a valid UUID'}
    )
    level = fields.Integer(
        required=True,
        validate=validate.Range(min=1, max=8),
        error_messages={
            'required': 'level is required',
            'invalid': 'level must be an integer between 1 and 8'
        }
    )
    technical_metrics = fields.Dict(
        required=True,
        error_messages={'required': 'technical_metrics dict is required'}
    )
    etiquette_passed = fields.Boolean(
        required=True,
        error_messages={'required': 'etiquette_passed is required'}
    )
    rules_passed = fields.Boolean(
        required=True,
        error_messages={'required': 'rules_passed is required'}
    )
    passed = fields.Boolean(
        required=True,
        error_messages={'required': 'passed (outcome) is required'}
    )
    remarks = fields.String(
        allow_none=True,
        error_messages={'invalid': 'remarks must be a string'}
    )

    class Meta:
        strict = True
        ordered = True


class EvaluationResponseSchema(Schema):
    """
    Serialises an Evaluation object for API responses.
    Includes student/coach info, level, metrics, and timestamps.
    """
    id = fields.UUID()
    student_id = fields.UUID()
    coach_id = fields.UUID()
    level = fields.Integer()
    level_description = fields.String()
    technical_metrics = fields.Dict()
    etiquette_passed = fields.Boolean()
    rules_passed = fields.Boolean()
    passed = fields.Boolean()
    remarks = fields.String(allow_none=True)
    evaluated_on = fields.DateTime()
    created_at = fields.DateTime()
    updated_at = fields.DateTime()

    class Meta:
        strict = True
        ordered = True


class EvaluationUpdateSchema(Schema):
    """
    Validates PATCH /evaluation/<id> updates (coach-only).
    Coaches can only update their own evaluations.
    
    Updatable fields:
      technical_metrics: updated skill scores
      etiquette_passed: updated etiquette assessment
      rules_passed: updated rules assessment
      passed: updated outcome
      remarks: updated coach notes
    """
    technical_metrics = fields.Dict(allow_none=True)
    etiquette_passed = fields.Boolean(allow_none=True)
    rules_passed = fields.Boolean(allow_none=True)
    passed = fields.Boolean(allow_none=True)
    remarks = fields.String(allow_none=True)

    class Meta:
        strict = True
        ordered = True


class ProgressionSummarySchema(Schema):
    """
    Represents a student's progression through levels.
    
    Fields:
      level: the level number (1–8)
      status: 'locked' | 'available' | 'attempted' | 'passed'
        - locked: student hasn't met prerequisites
        - available: prerequisites met, ready to be evaluated
        - attempted: evaluation is in progress or student is re-attempting
        - passed: student successfully completed this level
      highest_level_passed: the highest level the student completed
      last_evaluation_date: ISO datetime of most recent evaluation attempt
      attempt_count: number of times student has attempted this level
    """
    level = fields.Integer()
    status = fields.String(
        validate=validate.OneOf(['locked', 'available', 'attempted', 'passed'])
    )
    highest_level_passed = fields.Integer(allow_none=True)
    last_evaluation_date = fields.DateTime(allow_none=True)
    attempt_count = fields.Integer()

    class Meta:
        strict = True
        ordered = True


# ─────────────────────────────────────────────────────────────────────────────
#  COACH EVALUATION (FEEDBACK) SCHEMAS
# ─────────────────────────────────────────────────────────────────────────────

class CoachEvaluationSubmitSchema(Schema):
    """
    Validates coach rating submission from POST /evaluation/coach-rating.
    
    Required fields:
      coach_id: UUID of the coach being rated
      rating: integer 1–5 stars
    
    Optional fields:
      feedback: optional constructive feedback text
    
    ANONYMITY NOTE:
      The author_id is automatically set from JWT claims in the controller.
      It is never exposed to the coach — only to ADMIN.
    """
    coach_id = fields.UUID(
        required=True,
        error_messages={'required': 'coach_id is required', 'invalid': 'coach_id must be a valid UUID'}
    )
    rating = fields.Integer(
        required=True,
        validate=validate.Range(min=1, max=5),
        error_messages={
            'required': 'rating is required',
            'invalid': 'rating must be an integer between 1 and 5'
        }
    )
    feedback = fields.String(
        allow_none=True,
        error_messages={'invalid': 'feedback must be a string'}
    )

    class Meta:
        strict = True
        ordered = True


class CoachEvaluationResponseSchema(Schema):
    """
    Serialises a CoachEvaluation object for API responses.
    
    ANONYMITY ENFORCEMENT:
      - COACHES receive aggregates only (no individual reviews, no author)
      - ADMINS receive full reviews with author_id exposed
      - author_id field is conditionally included based on requesting user role
    """
    id = fields.UUID()
    coach_id = fields.UUID()
    author_id = fields.UUID(allow_none=True)  # Will be None for COACH role
    rating = fields.Integer()
    feedback = fields.String(allow_none=True)
    created_at = fields.DateTime()

    class Meta:
        strict = True
        ordered = True


class CoachRatingAggregateSchema(Schema):
    """
    Represents aggregate rating statistics for a coach.
    
    Returned to:
      - COACH: their own aggregate (average_rating, total_ratings)
      - ADMIN: per-coach summary for dashboard view
    
    Fields:
      coach_id: UUID of the coach
      average_rating: float (1–5 stars), or null if no ratings
      total_ratings: integer count of reviews
      recent_ratings: array of latest 5 ratings (ADMIN only)
    """
    coach_id = fields.UUID()
    average_rating = fields.Float(allow_none=True)
    total_ratings = fields.Integer()
    recent_ratings = fields.List(
        fields.Nested(CoachEvaluationResponseSchema),
        allow_none=True
    )

    class Meta:
        strict = True
        ordered = True


# ─────────────────────────────────────────────────────────────────────────────
#  HELPER FUNCTIONS FOR VALIDATION
# ─────────────────────────────────────────────────────────────────────────────

def validate_evaluation_submit(data: dict) -> dict:
    """
    Post-validation hook for EvaluationSubmitSchema.
    Checks that technical_metrics is not empty and is a dict.
    """
    if not isinstance(data['technical_metrics'], dict):
        raise ValidationError('technical_metrics must be a dict')
    
    if len(data['technical_metrics']) == 0:
        raise ValidationError('technical_metrics cannot be empty')
    
    return data


def validate_coach_evaluation_submit(data: dict) -> dict:
    """
    Post-validation hook for CoachEvaluationSubmitSchema.
    Ensures rating is set and feedback (if provided) is non-empty.
    """
    if data.get('feedback') and len(data['feedback'].strip()) == 0:
        raise ValidationError('feedback cannot be empty string (use null instead)')
    
    return data
