import uuid
import datetime

from app.database.database import db
from app.course.model import Course, Tee, Hole


class CourseController:

    # ─────────────────────────────────────────────────────────────
    #  CREATE COURSE
    #  Called by POST /course/
    #  ADMIN only — enforced at route level
    #
    #  Creates the course record only.
    #  Tees and holes are added separately via their own endpoints
    #  so an admin can build a course step by step.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def create_course(data: dict) -> Course:
        """
        Create a new golf course.
        Raises ValueError if a course with the same name
        already exists in the same city.
        Returns the saved Course object.
        """

        name          = data.get('name', '').strip()
        location_city = data.get('location_city', '').strip()
        address       = data.get('address', '').strip() or None
        description   = data.get('description', '').strip() or None
        total_holes   = int(data.get('total_holes', 18))
        geo_coordinates = data.get('geo_coordinates', None)
        map_bounds      = data.get('map_bounds', None)

        if not name:
            raise ValueError("Course name is required.")

        # ── Duplicate check ───────────────────────────────────────
        # Prevent the same course being added twice.
        # Match on name + city (case-insensitive).
        existing = Course.query.filter(
            db.func.lower(Course.name) == name.lower(),
            db.func.lower(Course.location_city) == location_city.lower()
        ).first()

        if existing:
            raise ValueError(
                f"A course named '{name}' already exists "
                f"in {location_city}."
            )

        course = Course(
            name            = name,
            location_city   = location_city or None,
            address         = address,
            description     = description,
            total_holes     = total_holes,
            geo_coordinates = geo_coordinates,
            map_bounds      = map_bounds,
            is_active       = True,
        )

        db.session.add(course)
        db.session.commit()

        return course

    # ─────────────────────────────────────────────────────────────
    #  GET ALL COURSES
    #  Called by GET /course/
    #  Public — no auth required
    #
    #  Returns only active courses.
    #  Does NOT include tees or holes — keeps the list lightweight
    #  for the mobile app's course picker screen.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_all_courses() -> list:
        """
        Return all active courses as a list of dicts.
        Tees and holes are not included — use get_course_by_id()
        with include_tees=True for full detail.
        """
        courses = Course.query.filter_by(is_active=True).all()
        return [c.to_dict(include_tees=False) for c in courses]

    # ─────────────────────────────────────────────────────────────
    #  GET COURSE BY ID
    #  Called by GET /course/<course_id>
    #  Public — no auth required
    #
    #  Returns full course detail including all tee sets.
    #  Each tee does NOT include holes here — holes are fetched
    #  separately when a student actually starts a round.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_course_by_id(course_id: str) -> Course:
        """
        Fetch a single active course by UUID.
        Returns the Course object (route calls to_dict()).
        Raises ValueError if not found.
        """
        try:
            cid = uuid.UUID(course_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid course ID format.")

        course = Course.query.filter_by(id=cid, is_active=True).first()

        if not course:
            raise ValueError("Course not found.")

        return course

    # ─────────────────────────────────────────────────────────────
    #  UPDATE COURSE
    #  Called by PATCH /course/<course_id>
    #  ADMIN only — enforced at route level
    #
    #  Partial update — only fields present in `data` are changed.
    #  Fields not in `data` are left untouched.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def update_course(course_id: str, data: dict) -> Course:
        """
        Partially update a course record.
        Only keys present in `data` are applied.
        Raises ValueError if course not found.
        Returns the updated Course object.
        """
        try:
            cid = uuid.UUID(course_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid course ID format.")

        course = Course.query.filter_by(id=cid, is_active=True).first()

        if not course:
            raise ValueError("Course not found.")

        # ── Apply only the fields that were sent ──────────────────
        updatable_fields = [
            'name', 'location_city', 'address', 'description',
            'total_holes', 'geo_coordinates', 'map_bounds'
        ]

        for field in updatable_fields:
            if field in data:
                value = data[field]
                # Strip whitespace from string fields
                if isinstance(value, str):
                    value = value.strip() or None
                setattr(course, field, value)

        course.updated_at = datetime.datetime.utcnow()
        db.session.commit()

        return course

    # ─────────────────────────────────────────────────────────────
    #  DELETE COURSE (soft delete)
    #  Called by DELETE /course/<course_id>
    #  ADMIN only — enforced at route level
    #
    #  Sets is_active = False.
    #  All tees and holes remain in the database.
    #  Historical scorecards referencing this course's tees
    #  are preserved — never hard delete.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def delete_course(course_id: str) -> bool:
        """
        Soft-delete a course by setting is_active = False.
        Raises ValueError if not found.
        Returns True on success.
        """
        try:
            cid = uuid.UUID(course_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid course ID format.")

        course = Course.query.filter_by(id=cid, is_active=True).first()

        if not course:
            raise ValueError("Course not found.")

        course.is_active  = False
        course.updated_at = datetime.datetime.utcnow()
        db.session.commit()

        return True


# ─────────────────────────────────────────────────────────────────────────────


class TeeController:

    # ─────────────────────────────────────────────────────────────
    #  ADD TEE TO COURSE
    #  Called by POST /course/<course_id>/tees
    #  ADMIN only — enforced at route level
    #
    #  A course can have multiple tee sets (White, Red, Blue etc.)
    #  Each tee set has its own course_rating and slope_rating
    #  which the WHS handicap engine uses for differential calculations.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def add_tee(course_id: str, data: dict) -> Tee:
        """
        Add a new tee set to a course.
        Raises ValueError if course not found or
        the same colour tee already exists on that course.
        Returns the saved Tee object.
        """
        try:
            cid = uuid.UUID(course_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid course ID format.")

        # ── Verify course exists ──────────────────────────────────
        course = Course.query.filter_by(id=cid, is_active=True).first()
        if not course:
            raise ValueError("Course not found.")

        color         = data.get('color', '').strip()
        label         = data.get('label', '').strip() or None
        course_rating = data.get('course_rating')
        slope_rating  = data.get('slope_rating')
        par           = data.get('par', 72)
        holes_count   = data.get('holes_count', 18)

        # ── Validate required WHS fields ──────────────────────────
        if not color:
            raise ValueError("Tee colour is required.")

        if course_rating is None or slope_rating is None:
            raise ValueError(
                "course_rating and slope_rating are both required "
                "for WHS handicap calculations."
            )

        # Slope rating must be between 55 and 155 per WHS rules
        slope_rating = int(slope_rating)
        if not (55 <= slope_rating <= 155):
            raise ValueError(
                "slope_rating must be between 55 and 155 per WHS rules."
            )

        # Course rating is a decimal like 71.2
        try:
            course_rating = float(course_rating)
        except (TypeError, ValueError):
            raise ValueError("course_rating must be a number e.g. 71.2")

        # ── Duplicate tee colour check ────────────────────────────
        # One course cannot have two 'Red' tee sets
        existing_tee = Tee.query.filter(
            Tee.course_id == cid,
            db.func.lower(Tee.color) == color.lower()
        ).first()

        if existing_tee:
            raise ValueError(
                f"A '{color}' tee set already exists on this course."
            )

        tee = Tee(
            course_id     = cid,
            color         = color,
            label         = label,
            course_rating = course_rating,
            slope_rating  = slope_rating,
            par           = int(par),
            holes_count   = int(holes_count),
        )

        db.session.add(tee)
        db.session.commit()

        return tee

    # ─────────────────────────────────────────────────────────────
    #  GET ALL TEES FOR A COURSE
    #  Called by GET /course/<course_id>/tees
    #  Public — no auth required
    #
    #  Returns all tee sets for a course.
    #  Used by the mobile app's "Select Tee" screen before a round.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_tees_by_course(course_id: str) -> list:
        """
        Return all tee sets for a course as a list of dicts.
        Raises ValueError if course not found.
        """
        try:
            cid = uuid.UUID(course_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid course ID format.")

        course = Course.query.filter_by(id=cid, is_active=True).first()
        if not course:
            raise ValueError("Course not found.")

        tees = Tee.query.filter_by(course_id=cid).all()
        return [t.to_dict(include_holes=False) for t in tees]

    # ─────────────────────────────────────────────────────────────
    #  GET SINGLE TEE WITH HOLES
    #  Called by GET /course/<course_id>/tees/<tee_id>
    #  Public — no auth required
    #
    #  Returns the full tee detail including all 18 holes.
    #  This is the payload the mobile app loads when a student
    #  selects their tee and is about to start a round.
    #  Includes all GeoJSON data for MapLibre rendering.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_tee_with_holes(course_id: str, tee_id: str) -> Tee:
        """
        Fetch a specific tee with all its hole data.
        Raises ValueError if course or tee not found.
        Returns the Tee object.
        """
        try:
            cid = uuid.UUID(course_id)
            tid = uuid.UUID(tee_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid course ID or tee ID format.")

        course = Course.query.filter_by(id=cid, is_active=True).first()
        if not course:
            raise ValueError("Course not found.")

        tee = Tee.query.filter_by(id=tid, course_id=cid).first()
        if not tee:
            raise ValueError("Tee not found on this course.")

        return tee

    # ─────────────────────────────────────────────────────────────
    #  UPDATE TEE
    #  Called by PATCH /course/<course_id>/tees/<tee_id>
    #  ADMIN only — enforced at route level
    #
    #  Allows updating WHS rating fields if the KGU publishes
    #  revised course ratings (happens periodically).
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def update_tee(course_id: str, tee_id: str, data: dict) -> Tee:
        """
        Partially update a tee set's fields.
        Raises ValueError if not found or slope_rating is out of range.
        Returns the updated Tee object.
        """
        try:
            cid = uuid.UUID(course_id)
            tid = uuid.UUID(tee_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid course ID or tee ID format.")

        tee = Tee.query.filter_by(id=tid, course_id=cid).first()
        if not tee:
            raise ValueError("Tee not found on this course.")

        # ── Validate slope_rating if being updated ────────────────
        if 'slope_rating' in data:
            sr = int(data['slope_rating'])
            if not (55 <= sr <= 155):
                raise ValueError(
                    "slope_rating must be between 55 and 155 per WHS rules."
                )
            tee.slope_rating = sr

        if 'course_rating' in data:
            tee.course_rating = float(data['course_rating'])

        updatable = ['color', 'label', 'par', 'holes_count']
        for field in updatable:
            if field in data:
                value = data[field]
                if isinstance(value, str):
                    value = value.strip() or None
                setattr(tee, field, value)

        tee.updated_at = datetime.datetime.utcnow()
        db.session.commit()

        return tee


# ─────────────────────────────────────────────────────────────────────────────


class HoleController:

    # ─────────────────────────────────────────────────────────────
    #  ADD HOLE TO TEE
    #  Called by POST /course/<course_id>/tees/<tee_id>/holes
    #  ADMIN only — enforced at route level
    #
    #  Adds one hole at a time.
    #  An admin populates all 18 holes after creating a tee set.
    #  Duplicate hole_number on the same tee is rejected.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def add_hole(course_id: str, tee_id: str, data: dict) -> Hole:
        """
        Add a single hole record to a tee set.
        Raises ValueError if tee not found, hole_number already
        exists on that tee, or required fields are missing.
        Returns the saved Hole object.
        """
        try:
            cid = uuid.UUID(course_id)
            tid = uuid.UUID(tee_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid course ID or tee ID format.")

        tee = Tee.query.filter_by(id=tid, course_id=cid).first()
        if not tee:
            raise ValueError("Tee not found on this course.")

        hole_number  = data.get('hole_number')
        par          = data.get('par')
        stroke_index = data.get('stroke_index')
        yardage      = data.get('yardage', None)

        # ── Validate required fields ──────────────────────────────
        if hole_number is None or par is None or stroke_index is None:
            raise ValueError(
                "hole_number, par, and stroke_index are required."
            )

        hole_number  = int(hole_number)
        par          = int(par)
        stroke_index = int(stroke_index)

        if not (1 <= hole_number <= 18):
            raise ValueError("hole_number must be between 1 and 18.")

        if par not in (3, 4, 5):
            raise ValueError("par must be 3, 4, or 5.")

        if not (1 <= stroke_index <= 18):
            raise ValueError("stroke_index must be between 1 and 18.")

        # ── Duplicate hole number check ───────────────────────────
        existing = Hole.query.filter_by(
            tee_id=tid,
            hole_number=hole_number
        ).first()

        if existing:
            raise ValueError(
                f"Hole {hole_number} already exists on this tee set."
            )

        hole = Hole(
            tee_id           = tid,
            hole_number      = hole_number,
            par              = par,
            stroke_index     = stroke_index,
            yardage          = int(yardage) if yardage else None,
            green_center     = data.get('green_center', None),
            green_geometry   = data.get('green_geometry', None),
            fairway_geometry = data.get('fairway_geometry', None),
            bunker_geometry  = data.get('bunker_geometry', None),
        )

        db.session.add(hole)
        db.session.commit()

        return hole

    # ─────────────────────────────────────────────────────────────
    #  BULK ADD HOLES TO TEE
    #  Called by POST /course/<course_id>/tees/<tee_id>/holes/bulk
    #  ADMIN only — enforced at route level
    #
    #  Accepts a list of 18 hole objects in one request.
    #  More practical than adding holes one by one.
    #  Rolls back everything if any single hole fails validation.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def bulk_add_holes(course_id: str, tee_id: str, holes_data: list) -> list:
        """
        Add multiple holes to a tee set in a single transaction.
        If any hole fails validation, ALL are rolled back.
        Raises ValueError on any validation error.
        Returns list of saved Hole objects.
        """
        try:
            cid = uuid.UUID(course_id)
            tid = uuid.UUID(tee_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid course ID or tee ID format.")

        tee = Tee.query.filter_by(id=tid, course_id=cid).first()
        if not tee:
            raise ValueError("Tee not found on this course.")

        if not isinstance(holes_data, list) or len(holes_data) == 0:
            raise ValueError("holes must be a non-empty list.")

        # ── Check for existing holes on this tee ──────────────────
        existing_count = Hole.query.filter_by(tee_id=tid).count()
        if existing_count > 0:
            raise ValueError(
                f"This tee already has {existing_count} hole(s). "
                f"Use the update endpoint to modify existing holes."
            )

        # ── Validate all holes before saving any ─────────────────
        hole_numbers   = []
        stroke_indexes = []
        holes_to_save  = []

        for i, hdata in enumerate(holes_data):
            hole_number  = hdata.get('hole_number')
            par          = hdata.get('par')
            stroke_index = hdata.get('stroke_index')
            yardage      = hdata.get('yardage', None)

            if hole_number is None or par is None or stroke_index is None:
                raise ValueError(
                    f"Row {i + 1}: hole_number, par, and "
                    f"stroke_index are all required."
                )

            hole_number  = int(hole_number)
            par          = int(par)
            stroke_index = int(stroke_index)

            if not (1 <= hole_number <= 18):
                raise ValueError(
                    f"Row {i + 1}: hole_number must be between 1 and 18."
                )
            if par not in (3, 4, 5):
                raise ValueError(
                    f"Row {i + 1}: par must be 3, 4, or 5."
                )
            if not (1 <= stroke_index <= 18):
                raise ValueError(
                    f"Row {i + 1}: stroke_index must be between 1 and 18."
                )
            if hole_number in hole_numbers:
                raise ValueError(
                    f"Duplicate hole_number {hole_number} in your data."
                )
            if stroke_index in stroke_indexes:
                raise ValueError(
                    f"Duplicate stroke_index {stroke_index} in your data. "
                    f"Each hole must have a unique stroke index."
                )

            hole_numbers.append(hole_number)
            stroke_indexes.append(stroke_index)

            holes_to_save.append(Hole(
                tee_id           = tid,
                hole_number      = hole_number,
                par              = par,
                stroke_index     = stroke_index,
                yardage          = int(yardage) if yardage else None,
                green_center     = hdata.get('green_center', None),
                green_geometry   = hdata.get('green_geometry', None),
                fairway_geometry = hdata.get('fairway_geometry', None),
                bunker_geometry  = hdata.get('bunker_geometry', None),
            ))

        # ── Save all in one transaction ───────────────────────────
        db.session.add_all(holes_to_save)
        db.session.commit()

        return holes_to_save

    # ─────────────────────────────────────────────────────────────
    #  UPDATE HOLE
    #  Called by PATCH /course/<course_id>/tees/<tee_id>/holes/<hole_id>
    #  ADMIN only — enforced at route level
    #
    #  Used to add/update GeoJSON mapping data after initial
    #  hole creation, or to correct yardage/par values.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def update_hole(
        course_id: str,
        tee_id:    str,
        hole_id:   str,
        data:      dict
    ) -> Hole:
        """
        Partially update a hole record.
        Most commonly used to add green_center / green_geometry
        after initial data entry.
        Raises ValueError if not found.
        Returns the updated Hole object.
        """
        try:
            cid  = uuid.UUID(course_id)
            tid  = uuid.UUID(tee_id)
            hid  = uuid.UUID(hole_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid ID format.")

        tee = Tee.query.filter_by(id=tid, course_id=cid).first()
        if not tee:
            raise ValueError("Tee not found on this course.")

        hole = Hole.query.filter_by(id=hid, tee_id=tid).first()
        if not hole:
            raise ValueError("Hole not found on this tee.")

        # ── Validate par if being changed ─────────────────────────
        if 'par' in data and int(data['par']) not in (3, 4, 5):
            raise ValueError("par must be 3, 4, or 5.")

        if 'stroke_index' in data:
            si = int(data['stroke_index'])
            if not (1 <= si <= 18):
                raise ValueError("stroke_index must be between 1 and 18.")
            # Check no other hole on same tee has this stroke_index
            conflict = Hole.query.filter(
                Hole.tee_id      == tid,
                Hole.stroke_index == si,
                Hole.id          != hid
            ).first()
            if conflict:
                raise ValueError(
                    f"stroke_index {si} is already used by "
                    f"hole {conflict.hole_number} on this tee."
                )
            hole.stroke_index = si

        updatable = [
            'par', 'yardage',
            'green_center', 'green_geometry',
            'fairway_geometry', 'bunker_geometry'
        ]
        for field in updatable:
            if field in data:
                setattr(hole, field, data[field])

        hole.updated_at = datetime.datetime.utcnow()
        db.session.commit()

        return hole

    # ─────────────────────────────────────────────────────────────
    #  GET HOLES FOR TEE
    #  Called by GET /course/<course_id>/tees/<tee_id>/holes
    #  Public — no auth required
    #
    #  Returns all holes ordered 1→18.
    #  Includes full GeoJSON data for MapLibre rendering.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_holes_by_tee(course_id: str, tee_id: str) -> list:
        """
        Return all holes for a tee set, ordered by hole_number.
        Raises ValueError if course or tee not found.
        """
        try:
            cid = uuid.UUID(course_id)
            tid = uuid.UUID(tee_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid course ID or tee ID format.")

        course = Course.query.filter_by(id=cid, is_active=True).first()
        if not course:
            raise ValueError("Course not found.")

        tee = Tee.query.filter_by(id=tid, course_id=cid).first()
        if not tee:
            raise ValueError("Tee not found on this course.")

        holes = (
            Hole.query
            .filter_by(tee_id=tid)
            .order_by(Hole.hole_number.asc())
            .all()
        )

        return [h.to_dict() for h in holes]

    # ─────────────────────────────────────────────────────────────
    #  GET SINGLE HOLE
    #  Called by GET /course/<course_id>/tees/<tee_id>/holes/<hole_id>
    #  Public — no auth required
    #
    #  Returns a single hole with full GeoJSON data.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_hole_by_id(course_id: str, tee_id: str, hole_id: str) -> Hole:
        """
        Return a single hole by ID.
        Raises ValueError if course, tee, or hole not found.
        """
        try:
            cid = uuid.UUID(course_id)
            tid = uuid.UUID(tee_id)
            hid = uuid.UUID(hole_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid ID format.")

        course = Course.query.filter_by(id=cid, is_active=True).first()
        if not course:
            raise ValueError("Course not found.")

        tee = Tee.query.filter_by(id=tid, course_id=cid).first()
        if not tee:
            raise ValueError("Tee not found on this course.")

        hole = Hole.query.filter_by(id=hid, tee_id=tid).first()
        if not hole:
            raise ValueError("Hole not found on this tee.")

        return hole

    # ─────────────────────────────────────────────────────────────
    #  DELETE HOLE
    #  Called by DELETE /course/<course_id>/tees/<tee_id>/holes/<hole_id>
    #  ADMIN only — enforced at route level
    #
    #  Removes a hole from a tee set.
    #  Use with caution — deletes scorecard references too (cascade).
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def delete_hole(course_id: str, tee_id: str, hole_id: str) -> None:
        """
        Delete a single hole from a tee.
        Raises ValueError if not found.
        """
        try:
            cid = uuid.UUID(course_id)
            tid = uuid.UUID(tee_id)
            hid = uuid.UUID(hole_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid ID format.")

        tee = Tee.query.filter_by(id=tid, course_id=cid).first()
        if not tee:
            raise ValueError("Tee not found on this course.")

        hole = Hole.query.filter_by(id=hid, tee_id=tid).first()
        if not hole:
            raise ValueError("Hole not found on this tee.")

        db.session.delete(hole)
        db.session.commit()