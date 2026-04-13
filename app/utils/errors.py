from flask import jsonify
from app.utils.responses import m_return, SERVER_ERROR_500, NOT_FOUND_404


def register_error_handlers(app):
    """
    Register global error handlers on the Flask app.

    These catch ANY unhandled exception across the entire app
    and return a consistent m_return JSON response instead of
    Flask's default HTML error page.

    This matters for React Native — the mobile app cannot
    parse an HTML error page. Every error must be JSON.

    Called once inside create_app() in main.py:
        register_error_handlers(app)
    """

    # ── 400 Bad Request ───────────────────────────────────────────
    # Triggered when Flask itself rejects a malformed request
    # (e.g. bad JSON syntax in the request body)
    @app.errorhandler(400)
    def bad_request(e):
        return jsonify({
            'http_code' : 400,
            'code'      : 'bad_request',
            'message'   : 'Bad request. Please check your input.',
        }), 400

    # ── 401 Unauthorised ──────────────────────────────────────────
    # Triggered by Flask-JWT-Extended when the token is missing,
    # expired, or invalid on a @jwt_required() route
    @app.errorhandler(401)
    def unauthorised(e):
        return jsonify({
            'http_code' : 401,
            'code'      : 'unauthorised',
            'message'   : 'Authentication required. Please log in.',
        }), 401

    # ── 403 Forbidden ─────────────────────────────────────────────
    # Triggered when a valid token exists but the role is wrong
    @app.errorhandler(403)
    def forbidden(e):
        return jsonify({
            'http_code' : 403,
            'code'      : 'forbidden',
            'message'   : 'You do not have permission to access this resource.',
        }), 403

    # ── 404 Not Found ─────────────────────────────────────────────
    # Triggered when a URL does not match any registered route
    @app.errorhandler(404)
    def not_found(e):
        return jsonify({
            'http_code' : NOT_FOUND_404['http_code'],
            'code'      : NOT_FOUND_404['code'],
            'message'   : 'The resource you requested does not exist.',
        }), 404

    # ── 405 Method Not Allowed ────────────────────────────────────
    # Triggered when the URL exists but the HTTP method is wrong
    # e.g. sending GET to a POST-only endpoint
    @app.errorhandler(405)
    def method_not_allowed(e):
        return jsonify({
            'http_code' : 405,
            'code'      : 'method_not_allowed',
            'message'   : 'HTTP method not allowed on this endpoint.',
        }), 405

    # ── 422 Unprocessable Entity ──────────────────────────────────
    # Triggered by Flask-JWT-Extended when a token is structurally
    # valid but the claims inside are wrong or missing
    @app.errorhandler(422)
    def unprocessable(e):
        return jsonify({
            'http_code' : 422,
            'code'      : 'unprocessable',
            'message'   : 'Request could not be processed. Check your data.',
        }), 422

    # ── 429 Too Many Requests ─────────────────────────────────────
    # Triggered by Flask-Limiter when a client exceeds the rate limit
    # (e.g. too many login attempts)
    @app.errorhandler(429)
    def rate_limit_exceeded(e):
        return jsonify({
            'http_code' : 429,
            'code'      : 'rate_limit_exceeded',
            'message'   : 'Too many requests. Please slow down and try again.',
        }), 429

    # ── 500 Internal Server Error ─────────────────────────────────
    # Catches any unhandled exception anywhere in the app.
    # This is the safety net — nothing should ever reach this
    # in production, but when it does, the app stays alive
    # and returns JSON instead of crashing with an HTML traceback.
    @app.errorhandler(500)
    def internal_error(e):
        return jsonify({
            'http_code' : SERVER_ERROR_500['http_code'],
            'code'      : SERVER_ERROR_500['code'],
            'message'   : 'An internal server error occurred.',
        }), 500

    # ── Catch-all for any other unhandled exception ───────────────
    # Catches Python exceptions that were not caught by the routes
    # (e.g. a database connection drop, an import error at runtime)
    @app.errorhandler(Exception)
    def handle_exception(e):
        # If it is an HTTP exception (like the ones above),
        # let the specific handler deal with it
        from werkzeug.exceptions import HTTPException
        if isinstance(e, HTTPException):
            return jsonify({
                'http_code' : e.code,
                'code'      : 'http_error',
                'message'   : e.description,
            }), e.code

        # Otherwise it is an unhandled Python exception
        # Log it but never expose the raw error to the client
        app.logger.error(f"Unhandled exception: {str(e)}", exc_info=True)

        return jsonify({
            'http_code' : SERVER_ERROR_500['http_code'],
            'code'      : SERVER_ERROR_500['code'],
            'message'   : 'An unexpected error occurred. Please try again.',
        }), 500