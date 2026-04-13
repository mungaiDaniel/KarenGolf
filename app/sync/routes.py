"""
app/sync/routes.py

Offline Sync Endpoint — POST /sync/scorecards
==============================================

Accepts a batch of offline scorecard submissions from React Native
mobile clients. STUDENT role only; consent_required enforced.

Route: POST /sync/scorecards
Auth:  JWT required | STUDENT role | consent_required

Expected payload (send over HTTPS):
    Plaintext JSON:
    {
        "client_id":   "device-uuid",
        "last_sync_at": "ISO datetime",
        "scorecards": [
            {
                "client_ref":   "local-uuid",
                "tee_id":       "server-uuid",
                "played_at":    "YYYY-MM-DD",
                "holes_played": 18,
                "gross_score":  88,
                "hole_scores":  [{"hole_number": 1, "strokes": 5}, ...]
            }
        ]
    }

    -- OR -- encrypted payload (recommended for production):
    {
        "encrypted_payload": "<base64(nonce+ciphertext)>"
    }
    where the ciphertext is the JSON above encrypted with AES-256-GCM
    using the shared PII_ENCRYPTION_KEY.

Response: 207 Multi-Status
    {
        "accepted": [{"client_ref": "...", "server_id": "...", "new_handicap_index": 12.3}],
        "rejected": [{"client_ref": "...", "reason": "..."}],
        "server_ts": "ISO datetime"
    }
"""

from flask import current_app, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.sync import sync_bp
from app.sync.controllers import SyncController
from app.utils.responses import m_return, NO_INPUT_400, PERMISSION_DENIED, SERVER_ERROR_500
from app.utils.decorators import role_required, consent_required


@sync_bp.before_request
def _require_https():
    """
    Reject non-HTTPS requests in production.
    In debug mode (local development) this check is bypassed.
    """
    if not request.is_secure and not current_app.debug:
        return m_return(
            http_code=403,
            code='HTTPS_REQUIRED',
            message='HTTPS is required for sync requests.'
        )


@sync_bp.route('/scorecards', methods=['POST'])
@jwt_required()
@consent_required
@role_required(['STUDENT'])
def batch_sync_scorecards():
    """
    POST /sync/scorecards

    Accepts offline scorecards from a mobile device and reconciles them
    with the server using a server-authoritative conflict resolution strategy.

    Returns 207 Multi-Status so both accepted and rejected items are
    communicated in a single response.
    """
    user_id = get_jwt_identity()

    raw = request.get_json(silent=True)
    if not raw:
        return m_return(
            http_code=NO_INPUT_400['http_code'],
            code=NO_INPUT_400['code'],
            message='Request body is required (JSON).'
        )

    try:
        result = SyncController.process_batch(user_id, raw)

    except PermissionError as exc:
        return m_return(
            http_code=PERMISSION_DENIED['http_code'],
            code=PERMISSION_DENIED['code'],
            message=str(exc)
        )

    except ValueError as exc:
        return m_return(
            http_code=400,
            code='INVALID_PAYLOAD',
            message=str(exc)
        )

    except Exception:
        return m_return(
            http_code=SERVER_ERROR_500['http_code'],
            code=SERVER_ERROR_500['code'],
            message='An unexpected error occurred during sync.'
        )

    # 207 Multi-Status — RFC 4918 standard for batch operations
    # Allows client to distinguish per-item success/failure
    return m_return(
        http_code=207,
        code='SYNC_COMPLETE',
        message=(
            f"Sync complete. "
            f"{len(result['accepted'])} accepted, "
            f"{len(result['rejected'])} rejected."
        ),
        value=result
    )
