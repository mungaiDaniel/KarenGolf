import uuid
import datetime

from sqlalchemy import (
    Column, String, DateTime, Integer,
    Numeric, Boolean, Text, ForeignKey
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.database.database import db
from base_model import Base


# ─────────────────────────────────────────────────────────────────────────────
#
#  COURSE MODULE — THREE MODELS
#
#  Relationship hierarchy (one-to-many at each level):
#
#       Course  ──────────────────────────────────────────────────
#         │                                                        │
#         │  one Course has many Tees                             │
#         │  (White tees, Red tees, Blue tees, Yellow tees etc.)  │
#         ▼                                                        │
#        Tee  ─────────────────────────────────────────────────── │
#         │                                                        │
#         │  one Tee defines exactly 18 Holes                     │
#         │  (each Tee set has its own par/yardage per hole)       │
#         │                                                        │
#         │  one Tee is referenced by many Scorecards             │
#         │  (WHS math uses tee's course_rating + slope_rating)   │
#         ▼                                                        │
#        Hole                                                      │
#                                                                  │
#  Why this separation matters for WHS 2024:                      │
#    A single course like Muthaiga has multiple tee sets.         │
#    Each tee set has its OWN course_rating and slope_rating.     │
#    The handicap engine MUST use the specific tee's rating,      │
#    not a generic course rating.                                  │
#    Formula: Differential = (113 / slope) * (gross - CR - PCC)  │
#                                                                  │
# ─────────────────────────────────────────────────────────────────────────────


class Course(db.Model):
    """
    Represents a golf course facility.
    Examples: Karen Country Club, Muthaiga Golf Club, Royal Nairobi.

    A Course has many Tee sets — each tee set (White, Red, Blue)
    has its own course rating and slope rating for WHS calculations.

    The geo_coordinates field stores a GeoJSON point for the clubhouse
    location. This is used by the React Native app's MapLibre map
    to position the course on the map and calculate driving distances.

    The map_bounds field stores a GeoJSON polygon of the course boundary.
    Used to zoom the MapLibre map to fit the full course on screen.
    """

    __tablename__ = 'courses'

    # ── Primary Key ──────────────────────────────────────────────
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # ── Course Identity ──────────────────────────────────────────
    name = Column(
        String(150),
        nullable=False
    )
    # e.g. "Nairobi", "Mombasa", "Kisumu"
    location_city = Column(
        String(100),
        nullable=True
    )
    # Full address for display in the mobile app
    address = Column(
        String(255),
        nullable=True
    )
    # Short description shown on the course detail screen
    description = Column(
        Text,
        nullable=True
    )

    # ── Geographic Data (for MapLibre GL JS) ─────────────────────
    # GeoJSON Point: { "type": "Point", "coordinates": [lng, lat] }
    # Stores the clubhouse / main entrance coordinates.
    # Example for Karen CC: { "type": "Point",
    #                          "coordinates": [36.6823, -1.3167] }
    geo_coordinates = Column(
        JSONB,
        nullable=True
    )

    # GeoJSON Polygon: the full boundary of the course.
    # Used by MapLibre to set the map viewport bounds.
    map_bounds = Column(
        JSONB,
        nullable=True
    )

    # ── Course Metadata ──────────────────────────────────────────
    # Total number of holes on this course (usually 18, sometimes 9)
    total_holes = Column(
        Integer,
        default=18,
        nullable=False
    )
    # Whether this course is active and visible to users
    is_active = Column(
        Boolean,
        default=True,
        nullable=False
    )

    # ── Timestamps ────────────────────────────────────────────────
    created_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        nullable=False
    )
    updated_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow,
        nullable=False
    )

    # ── Relationships ─────────────────────────────────────────────
    # One Course → many Tees
    # cascade='all, delete-orphan' means if a course is deleted,
    # all its tees (and their holes) are deleted too.
    tees = relationship(
        'Tee',
        back_populates='course',
        cascade='all, delete-orphan',
        lazy='dynamic'
    )

    def to_dict(self, include_tees=False) -> dict:
        """
        Serialise course to dict for API responses.
        Pass include_tees=True to embed full tee data
        (used by the course detail endpoint).
        """
        data = {
            'id'             : str(self.id),
            'name'           : self.name,
            'location_city'  : self.location_city,
            'address'        : self.address,
            'description'    : self.description,
            'total_holes'    : self.total_holes,
            'geo_coordinates': self.geo_coordinates,
            'map_bounds'     : self.map_bounds,
            'is_active'      : self.is_active,
            'created_at'     : self.created_at.isoformat(),
            'updated_at'     : self.updated_at.isoformat(),
        }
        if include_tees:
            data['tees'] = [t.to_dict(include_holes=False) for t in self.tees]
        return data

    def __repr__(self):
        return f'<Course {self.name} | {self.location_city}>'


# ─────────────────────────────────────────────────────────────────────────────

class Tee(db.Model):
    """
    Represents one set of tees on a Course.

    A single course has multiple tee sets for different skill levels:
      WHITE  → scratch/low handicap players
      YELLOW → mid-handicap players
      RED    → junior / beginner players (most used in KCC junior program)
      BLUE   → competition tees

    Each Tee set has its own WHS-certified course_rating and slope_rating.
    These two numbers are what the handicap engine uses — NOT the course's
    generic rating. This is why Tee is a separate table from Course.

    WHS Formula (stored here for reference):
      Score Differential = (113 / slope_rating) * (gross - course_rating - PCC)
      Course Handicap    = (hcp_index * (slope_rating / 113)) + (course_rating - par)
    """

    __tablename__ = 'tees'

    # ── Primary Key ──────────────────────────────────────────────
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # ── Foreign Key → Course ─────────────────────────────────────
    course_id = Column(
        UUID(as_uuid=True),
        ForeignKey('courses.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    # ── Tee Identity ─────────────────────────────────────────────
    # The colour name of this tee set
    # e.g. 'White', 'Yellow', 'Red', 'Blue', 'Gold', 'Green'
    color = Column(
        String(30),
        nullable=False
    )
    # A friendly label shown in the mobile app
    # e.g. "Red Tees (Junior)", "White Tees (Championship)"
    label = Column(
        String(80),
        nullable=True
    )

    # ── WHS 2024 Rating Fields ────────────────────────────────────
    # Course Rating: the expected score for a scratch golfer
    # on this specific tee set. e.g. 71.2
    # Range: roughly 60.0 – 80.0
    course_rating = Column(
        Numeric(4, 1),
        nullable=False
    )

    # Slope Rating: difficulty relative to a bogey golfer.
    # Standard is 113. Range: 55 – 155.
    # Higher slope = harder course for high-handicap players.
    slope_rating = Column(
        Integer,
        nullable=False
    )

    # Par for this tee set (usually 72 for 18 holes, 35-36 for 9)
    par = Column(
        Integer,
        nullable=False,
        default=72
    )

    # Number of holes this tee set covers
    # Usually 18, sometimes 9 for shorter layouts
    holes_count = Column(
        Integer,
        nullable=False,
        default=18
    )

    # ── Timestamps ────────────────────────────────────────────────
    created_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        nullable=False
    )
    updated_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow,
        nullable=False
    )

    # ── Relationships ─────────────────────────────────────────────
    # Many Tees → one Course
    course = relationship(
        'Course',
        back_populates='tees'
    )

    # One Tee → 18 Holes
    # cascade='all, delete-orphan': deleting a tee removes its holes
    holes = relationship(
        'Hole',
        back_populates='tee',
        cascade='all, delete-orphan',
        order_by='Hole.hole_number',   # always returned 1→18 in order
        lazy='dynamic'
    )

    # One Tee → many Scorecards
    # No cascade here — deleting a tee must NOT delete scoring history
    scorecards = relationship(
        'Scorecard',
        back_populates='tee',
        lazy='dynamic'
    )

    def to_dict(self, include_holes=False) -> dict:
        """
        Serialise tee to dict.
        Pass include_holes=True to embed all 18 hole records
        (used when loading a course for play).
        """
        data = {
            'id'           : str(self.id),
            'course_id'    : str(self.course_id),
            'color'        : self.color,
            'label'        : self.label,
            'course_rating': float(self.course_rating),
            'slope_rating' : self.slope_rating,
            'par'          : self.par,
            'holes_count'  : self.holes_count,
            'created_at'   : self.created_at.isoformat(),
            'updated_at'   : self.updated_at.isoformat(),
        }
        if include_holes:
            data['holes'] = [h.to_dict() for h in self.holes]
        return data

    def __repr__(self):
        return f'<Tee {self.color} | CR:{self.course_rating} SR:{self.slope_rating}>'


# ─────────────────────────────────────────────────────────────────────────────

class Hole(db.Model):
    """
    Represents a single hole within a Tee set.

    Each Tee set has exactly 18 Hole records (hole_number 1–18).
    Holes store the yardage, par, and stroke index for one specific
    tee colour — so Red tee hole 1 may be 180 yards while White
    tee hole 1 is 420 yards.

    Geographic fields (green_center, green_geometry) feed the
    React Native MapLibre map:
      - green_center  : GeoJSON Point — used for distance-to-pin calculation
      - green_geometry: GeoJSON Polygon — renders the green shape on map
      - fairway_geometry: GeoJSON Polygon — renders the fairway corridor
    """

    __tablename__ = 'holes'

    # ── Primary Key ──────────────────────────────────────────────
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # ── Foreign Key → Tee ────────────────────────────────────────
    tee_id = Column(
        UUID(as_uuid=True),
        ForeignKey('tees.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    # ── Hole Identity ─────────────────────────────────────────────
    # Hole number 1–18
    hole_number = Column(
        Integer,
        nullable=False
    )

    # ── WHS / Scoring Fields ──────────────────────────────────────
    # Par for this hole (3, 4, or 5)
    par = Column(
        Integer,
        nullable=False
    )

    # Stroke Index (1–18): handicap allocation order.
    # Hole with SI=1 is the hardest hole (receives handicap strokes first).
    # Required for Stableford and match play scoring.
    stroke_index = Column(
        Integer,
        nullable=False
    )

    # Yardage from this tee to the centre of the green.
    # Displayed in the mobile app alongside the distance-to-pin tool.
    yardage = Column(
        Integer,
        nullable=True
    )

    # ── Geographic Data (for MapLibre GL JS) ─────────────────────
    # GeoJSON Point: centre of the green.
    # Used for real-time distance-to-pin calculation:
    #   distance = haversine(user_gps, green_center)
    # Example: { "type": "Point", "coordinates": [36.8215, -1.2921] }
    green_center = Column(
        JSONB,
        nullable=True
    )

    # GeoJSON Polygon: the shape of the putting green.
    # Rendered as a filled emerald polygon on the MapLibre map.
    # Example from blueprint:
    #   coordinates: [[36.8215, -1.2918], [36.8223, -1.2918],
    #                  [36.8223, -1.2924], [36.8215, -1.2924]]
    green_geometry = Column(
        JSONB,
        nullable=True
    )

    # GeoJSON Polygon: the fairway corridor.
    # Rendered as a lighter green filled shape on the map.
    fairway_geometry = Column(
        JSONB,
        nullable=True
    )

    # GeoJSON MultiPolygon or Polygon: bunker locations.
    # Rendered as sand-coloured shapes on the map.
    bunker_geometry = Column(
        JSONB,
        nullable=True
    )

    # ── Timestamps ────────────────────────────────────────────────
    created_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        nullable=False
    )
    updated_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow,
        nullable=False
    )

    # ── Relationships ─────────────────────────────────────────────
    # Many Holes → one Tee
    tee = relationship(
        'Tee',
        back_populates='holes'
    )

    # One Hole → many HoleScores (individual strokes per scorecard)
    # No cascade — deleting a hole must NOT delete scoring history
    hole_scores = relationship(
        'HoleScore',
        back_populates='hole',
        lazy='dynamic'
    )

    def to_dict(self) -> dict:
        return {
            'id'               : str(self.id),
            'tee_id'           : str(self.tee_id),
            'hole_number'      : self.hole_number,
            'par'              : self.par,
            'stroke_index'     : self.stroke_index,
            'yardage'          : self.yardage,
            'green_center'     : self.green_center,
            'green_geometry'   : self.green_geometry,
            'fairway_geometry' : self.fairway_geometry,
            'bunker_geometry'  : self.bunker_geometry,
            'created_at'       : self.created_at.isoformat(),
            'updated_at'       : self.updated_at.isoformat(),
        }

    def __repr__(self):
        return f'<Hole {self.hole_number} | Par {self.par} | SI {self.stroke_index}>'