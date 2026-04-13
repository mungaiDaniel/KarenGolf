# app/course/schemas.py
# Marshmallow schemas for Course, Tee, and Hole data validation/serialization

from marshmallow import Schema, fields, validate, ValidationError


class HoleSchema(Schema):
    """
    Schema for a single golf hole.
    Used for serializing hole data and validating hole creation/update.
    """
    id = fields.UUID(dump_only=True)
    tee_id = fields.UUID(required=True)
    hole_number = fields.Integer(required=True, validate=validate.Range(min=1, max=18))
    par = fields.Integer(required=True, validate=validate.Range(min=3, max=5))
    stroke_index = fields.Integer(required=True, validate=validate.Range(min=1, max=18))
    yardage = fields.Integer(allow_none=True)
    green_center = fields.Dict(allow_none=True)
    green_geometry = fields.Dict(allow_none=True)
    fairway_geometry = fields.Dict(allow_none=True)
    bunker_geometry = fields.Dict(allow_none=True)
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)


class TeeSchema(Schema):
    """
    Schema for a tee set on a course.
    Used for validating tee creation/update and serializing tee data.
    
    course_rating and slope_rating are WHS 2024 fields required
    for handicap calculations. Slope must be between 55 and 155.
    """
    id = fields.UUID(dump_only=True)
    course_id = fields.UUID(required=True)
    color = fields.String(required=True, validate=validate.Length(min=1, max=30))
    label = fields.String(allow_none=True, validate=validate.Length(max=80))
    course_rating = fields.Decimal(required=True, places=1)
    slope_rating = fields.Integer(required=True, validate=validate.Range(min=55, max=155))
    par = fields.Integer(required=True, validate=validate.Range(min=27, max=72))
    holes_count = fields.Integer(required=True, validate=validate.Range(min=9, max=18))
    holes = fields.Nested(HoleSchema, many=True, dump_only=True)
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)


class CourseSchema(Schema):
    """
    Schema for a golf course.
    Used for validating course creation/update and serializing course data.
    
    geo_coordinates and map_bounds are GeoJSON objects used by MapLibre
    for map rendering on the React Native app.
    """
    id = fields.UUID(dump_only=True)
    name = fields.String(required=True, validate=validate.Length(min=1, max=150))
    location_city = fields.String(allow_none=True, validate=validate.Length(max=100))
    address = fields.String(allow_none=True, validate=validate.Length(max=255))
    description = fields.String(allow_none=True)
    total_holes = fields.Integer(validate=validate.Range(min=9, max=36), load_default=18)
    geo_coordinates = fields.Dict(allow_none=True)
    map_bounds = fields.Dict(allow_none=True)
    is_active = fields.Boolean(dump_only=True)
    tees = fields.Nested(TeeSchema, many=True, dump_only=True)
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)