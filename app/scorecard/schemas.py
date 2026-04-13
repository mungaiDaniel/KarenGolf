"""
app/scorecard/schemas.py

Marshmallow schemas for scorecard request/response validation.

Schemas:
  - HoleScoreInputSchema    — individual hole submitted by student
  - HoleScoreResponseSchema — individual hole returned in API response
  - ScorecardSubmitSchema   — POST /scorecard/sync request validation
  - ScorecardResponseSchema — full scorecard in API responses
  - AnomalyReportSchema     — anomaly detection result from engine
"""

from marshmallow import Schema, fields, validate, ValidationError, pre_load


# ─────────────────────────────────────────────────────────────────────────────
#  HOLE SCORE SCHEMAS
# ─────────────────────────────────────────────────────────────────────────────

class HoleScoreInputSchema(Schema):
    """
    Validates a single hole score submitted by the student.
    
    Expected from client:
      hole_number: int 1–18
      strokes: int >= 1
    """
    hole_number = fields.Integer(
        required=True,
        validate=validate.Range(min=1, max=18),
        error_messages={'required': 'hole_number is required'}
    )
    strokes = fields.Integer(
        required=True,
        validate=validate.Range(min=1, max=20),
        error_messages={'required': 'strokes is required for each hole'}
    )

    class Meta:
        strict = True
        ordered = True


class HoleScoreResponseSchema(Schema):
    """
    Serialises a HoleScore object returned from the API.
    Includes all computed fields after WHS engine processing.
    """
    id = fields.UUID()
    scorecard_id = fields.UUID()
    hole_id = fields.UUID()
    hole_number = fields.Integer()
    par = fields.Integer()
    stroke_index = fields.Integer()
    strokes = fields.Integer()
    adjusted_strokes = fields.Integer(allow_none=True)
    strokes_received = fields.Integer()
    stableford_points = fields.Integer(allow_none=True)
    created_at = fields.DateTime()

    class Meta:
        strict = True
        ordered = True


# ─────────────────────────────────────────────────────────────────────────────
#  SCORECARD SCHEMAS
# ─────────────────────────────────────────────────────────────────────────────

class ScorecardSubmitSchema(Schema):
    """
    Validates a scorecard submission from POST /scorecard/sync.
    
    Required fields:
      tee_id: UUID of the tee played
      holes_played: integer 9–18
      gross_score: integer > 0
      hole_scores: array of HoleScoreInputSchema
    
    Optional fields:
      format_type: 'strokeplay_casual' (default), 'strokeplay_competition', 'stableford', 'match_play'
      pcc: integer -1 to +3 (default 0)
      played_at: ISO date string YYYY-MM-DD (defaults to today)
      notes: optional string
    """
    tee_id = fields.String(
        required=True,
        error_messages={'required': 'tee_id is required'}
    )
    holes_played = fields.Integer(
        required=True,
        validate=validate.Range(min=9, max=18),
        error_messages={'required': 'holes_played must be 9–18'}
    )
    gross_score = fields.Integer(
        required=True,
        validate=validate.Range(min=1),
        error_messages={'required': 'gross_score is required and must be > 0'}
    )
    hole_scores = fields.List(
        fields.Nested(HoleScoreInputSchema),
        required=True,
        error_messages={'required': 'hole_scores array is required'}
    )
    format_type = fields.String(
        validate=validate.OneOf([
            'strokeplay_casual',
            'strokeplay_competition',
            'stableford',
            'match_play'
        ]),
        load_default='strokeplay_casual',
        error_messages={'invalid': 'format_type must be one of: strokeplay_casual, strokeplay_competition, stableford, match_play'}
    )
    pcc = fields.Integer(
        validate=validate.Range(min=-1, max=3),
        load_default=0,
        error_messages={'invalid': 'pcc must be between -1 and +3'}
    )
    played_at = fields.Date(
        allow_none=True,
        error_messages={'invalid': 'played_at must be a valid ISO date (YYYY-MM-DD)'}
    )
    notes = fields.String(allow_none=True)

    @pre_load
    def validate_hole_count(self, data, **kwargs):
        """
        Ensure number of submitted holes matches holes_played.
        """
        holes_played = data.get('holes_played')
        hole_scores = data.get('hole_scores')
        
        if holes_played and hole_scores:
            if len(hole_scores) != holes_played:
                raise ValidationError(
                    f'hole_scores has {len(hole_scores)} holes but holes_played is {holes_played}'
                )
        return data

    class Meta:
        strict = True
        ordered = True


class ScorecardResponseSchema(Schema):
    """
    Serialises a full Scorecard object for API responses.
    Includes all WHS calculated fields and anomaly detection results.
    """
    id = fields.UUID()
    student_id = fields.UUID()
    tee_id = fields.UUID()
    played_at = fields.Date()
    format_type = fields.String()
    holes_played = fields.Integer()
    gross_score = fields.Integer()
    adjusted_gross = fields.Float(allow_none=True)
    score_differential = fields.Float(allow_none=True)
    course_handicap = fields.Integer(allow_none=True)
    playing_handicap = fields.Integer(allow_none=True)
    pcc = fields.Integer()
    is_qualifying = fields.Boolean()
    is_verified = fields.Boolean()
    verified_by = fields.UUID(allow_none=True)
    verified_at = fields.DateTime(allow_none=True)
    anomaly_severity = fields.String(allow_none=True)
    notes = fields.String(allow_none=True)
    created_at = fields.DateTime()
    updated_at = fields.DateTime()
    hole_scores = fields.List(
        fields.Nested(HoleScoreResponseSchema),
        allow_none=True
    )

    class Meta:
        strict = True
        ordered = True


# ─────────────────────────────────────────────────────────────────────────────
#  ANOMALY REPORT SCHEMA
# ─────────────────────────────────────────────────────────────────────────────

class AnomalyReportSchema(Schema):
    """
    Serialises the anomaly detection result from engine.detect_scoring_anomalies().
    
    Returned in scorecard submission response for coach review.
    """
    has_anomalies = fields.Boolean()
    severity = fields.String(
        allow_none=True,
        validate=validate.OneOf(['low', 'medium', 'high'])
    )
    flags = fields.List(fields.String())
    recommendation = fields.String()

    class Meta:
        strict = True
        ordered = True


# ─────────────────────────────────────────────────────────────────────────────
#  HANDICAP PROGRESSION SCHEMA
# ─────────────────────────────────────────────────────────────────────────────

class DifferentialDataPointSchema(Schema):
    """
    Single data point for the handicap trend chart.
    Used in GET /scorecard/differentials/<student_id>
    """
    played_at = fields.Date()
    score_differential = fields.Float()
    is_verified = fields.Boolean()
    format_type = fields.String()
    holes_played = fields.Integer()

    class Meta:
        strict = True
        ordered = True


# ─────────────────────────────────────────────────────────────────────────────
#  HELPER FUNCTIONS
# ─────────────────────────────────────────────────────────────────────────────

def validate_scorecard_submit(data):
    """
    Full validation pipeline for scorecard submission.
    
    Args:
        data: dict from POST request body
    
    Returns:
        validated_data: dict
    
    Raises:
        ValidationError: if validation fails
    """
    schema = ScorecardSubmitSchema()
    return schema.load(data)


def serialize_scorecard(scorecard_obj, include_holes=False):
    """
    Serialize a Scorecard object to dict.
    
    Args:
        scorecard_obj: Scorecard model instance
        include_holes: bool, whether to include hole_scores
    
    Returns:
        dict: validated by ScorecardResponseSchema
    """
    schema = ScorecardResponseSchema()
    if not include_holes:
        schema.exclude = ['hole_scores']
    return schema.dump(scorecard_obj)


def serialize_hole_score(hole_score_obj):
    """
    Serialize a HoleScore object to dict.
    
    Args:
        hole_score_obj: HoleScore model instance
    
    Returns:
        dict: validated by HoleScoreResponseSchema
    """
    schema = HoleScoreResponseSchema()
    return schema.dump(hole_score_obj)


def serialize_anomaly_report(anomaly_dict):
    """
    Serialize the anomaly report dict from engine.
    
    Args:
        anomaly_dict: dict from detect_scoring_anomalies()
    
    Returns:
        dict: validated by AnomalyReportSchema
    """
    schema = AnomalyReportSchema()
    return schema.dump(anomaly_dict)
