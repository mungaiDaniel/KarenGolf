import os
from datetime import timedelta

from flask import Flask
from flask_cors import CORS
from sqlalchemy import text
from dotenv import load_dotenv

from config import DevelopmentConfig
from app.extensions import db, jwt, cors, mail, limiter, cache, scheduler
from app.utils.errors import register_error_handlers


def create_app(config_filename=DevelopmentConfig):
    """
    Flask application factory.
    Creates and configures the app, initialises all extensions,
    registers all blueprints, and returns the app instance.
    """
    app = Flask(__name__, template_folder='app/notifications/templates')

    # ── Load environment variables from .env file ────────────────
    load_dotenv()

    # ── Load config ───────────────────────────────────────────────
    app.config.from_object(config_filename)

    # ── JWT token expiry (override config object if needed) ───────
    app.config['JWT_ACCESS_TOKEN_EXPIRES']  = timedelta(days=1)
    app.config['JWT_REFRESH_TOKEN_EXPIRES'] = timedelta(days=30)

    # ── Initialise extensions ─────────────────────────────────────
    db.init_app(app)
    jwt.init_app(app)
    cors.init_app(
        app,
        supports_credentials=True,
        resources={r"/*": {"origins": "*"}}
    )
    mail.init_app(app)
    limiter.init_app(app)
    cache.init_app(app)
    
    # Only start scheduler if it's not already running
    if not scheduler.running:
        scheduler.start()

    # ── RLS context (for local Postgres enforcement) ─────────────
    # Our RLS policies (app/utils/rls_setup.py) rely on two per-request
    # session variables:
    #   - app.user_id
    #   - app.user_role
    # We set them using set_config(..., true) so they are scoped to the
    # current transaction and won't leak across pooled connections.
    from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity, get_jwt

    @app.before_request
    def _set_rls_context():
        uid = ''
        role = ''
        try:
            verify_jwt_in_request(optional=True)
            identity = get_jwt_identity()
            claims = get_jwt() or {}
            uid = str(identity) if identity else ''
            role = claims.get('role', '') or ''
        except Exception:
            # Public/unauthed requests should leave empty values.
            pass

        db.session.execute(
            text(
                "SELECT "
                "set_config('app.user_id', :uid, true), "
                "set_config('app.user_role', :role, true)"
            ),
            {"uid": uid, "role": role},
        )

    # ── Push app context so db.create_all() can see the models ────
    with app.app_context():

        # Import all models here so SQLAlchemy knows about them
        # before db.create_all() runs.
        # Add a new import here every time you create a new model.
        from app.auth.model import User, TokenBlocklist       # noqa: F401
        from app.course.model import Course, Tee, Hole        # noqa: F401
        from app.scorecard.model import Scorecard, HoleScore   # noqa: F401
        from app.evaluation.model import Evaluation, CoachEvaluation  # noqa: F401
        from app.consent.model import ParentChildMap          # noqa: F401
        from app.academy.model import Academy, AcademyCoach, AcademyMember  # noqa: F401
        from app.kcc_member.model import KccMember            # noqa: F401
        from app.event.model import Event, EventRSVP, Attendance  # noqa: F401
        from app.tournament.model import Tournament, TournamentEntry  # noqa: F401
        from app.chat.model import Channel, Message           # noqa: F401
        from app.announcement.model import Announcement       # noqa: F401

        db.create_all()

        # Apply minimal blueprint RLS policies for juvenile-sensitive tables.
        # This runs once on startup (safe because policies are created only if missing).
        from app.utils.rls_setup import apply_core_rls_policies
        apply_core_rls_policies(db)

        # Ensure compliance purge runs via database cron (pg_cron) when available.
        from app.utils.cron_setup import setup_pg_cron_consent_cleanup
        setup_pg_cron_consent_cleanup(db)

    # ── Register JWT token blocklist loader ───────────────────────
    # This tells Flask-JWT-Extended to call is_token_revoked()
    # on every protected request to check if the token was logged out.
    from app.auth.controllers import UserController

    @jwt.token_in_blocklist_loader
    def check_if_token_revoked(jwt_header, jwt_payload):
        return UserController.is_token_revoked(jwt_header, jwt_payload)

    # ── Register error handlers ───────────────────────────────────
    register_error_handlers(app)

    # ── Register blueprints ───────────────────────────────────────
    # Auth module
    from app.auth.routes import auth_bp
    app.register_blueprint(auth_bp)

    # Course module (golf course data, tees, holes)
    from app.course.routes import course_bp
    app.register_blueprint(course_bp)

    # Scorecard module (round submission, handicap updates)
    from app.scorecard.routes import scorecard_bp
    app.register_blueprint(scorecard_bp)

    from app.consent.routes     import consent_bp
    app.register_blueprint(consent_bp)

    from app.handicap.routes    import handicap_bp
    app.register_blueprint(handicap_bp)

    from app.evaluation.routes  import evaluation_bp
    app.register_blueprint(evaluation_bp)

    from app.academy.routes     import academy_bp
    app.register_blueprint(academy_bp)

    from app.kcc_member.routes  import kcc_member_bp
    app.register_blueprint(kcc_member_bp)

    from app.event.routes       import event_bp
    app.register_blueprint(event_bp)

    from app.tournament.routes  import tournament_bp
    app.register_blueprint(tournament_bp)

    from app.chat.routes        import chat_bp
    app.register_blueprint(chat_bp)

    from app.announcement.routes import announcement_bp
    app.register_blueprint(announcement_bp)

    from app.admin.routes       import admin_bp
    app.register_blueprint(admin_bp)

    # Offline sync module (POST /sync/scorecards — batch reconciliation)
    from app.sync.routes        import sync_bp
    app.register_blueprint(sync_bp)

    return app


# ─────────────────────────────────────────────────────────────────────────────
#  App instance
# ─────────────────────────────────────────────────────────────────────────────
app = create_app(config_filename=DevelopmentConfig)


if __name__ == '__main__':
    app.run(debug=True, port=5000)