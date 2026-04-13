"""
app/sync/controllers.py

Sync Controller — Server-Authoritative Offline Scorecard Reconciliation
========================================================================

Handles batch scorecard submissions from React Native mobile clients
that were recorded offline. The server is the authoritative source of truth.

CONFLICT RESOLUTION STRATEGY: SERVER-AUTHORITATIVE
  If a round with the same (student_id, played_at, tee_id) already exists
  on the server, the server's record wins and the client is notified.
  New records (no server match) are processed via ScorecardController.

PAYLOAD ENCRYPTION:
  If the client sends { "encrypted_payload": "<base64>" }, the controller
  decrypts it with AES-256-GCM (app/utils/encryption.py) before processing.
  Unencrypted plaintext payloads are also accepted over HTTPS.

HTTPS ENFORCEMENT:
  The route enforces HTTPS in production (request.is_secure check).
  In development (app.debug=True) this check is bypassed.
"""

import json
import uuid
import logging
from datetime import datetime, timezone, date

from app.database.database import db
from app.auth.model import User
from app.scorecard.model import Scorecard
from app.scorecard.controllers import ScorecardController
from app.utils.encryption import decrypt_pii

log = logging.getLogger(__name__)


class SyncController:

    @staticmethod
    def process_batch(user_id: str, raw_payload: dict) -> dict:
        """
        Process a batch of offline scorecard submissions.

        Args:
            user_id:     UUID string of the authenticated student
            raw_payload: dict from request.get_json(), may be encrypted

        Returns:
            dict with keys: accepted (list), rejected (list), server_ts (str)

        Raises:
            ValueError: on payload structure / decryption error
            PermissionError: if user is not found or is inactive
        """
        # ── Resolve the user ─────────────────────────────────────────────
        try:
            uid = uuid.UUID(user_id)
        except (ValueError, AttributeError) as e:
            raise PermissionError("Invalid user identity.") from e

        user = User.query.filter_by(id=uid, is_active=True).first()
        if not user:
            raise PermissionError("User not found or account is inactive.")

        # ── Decrypt payload if encrypted ──────────────────────────────────
        payload = SyncController._decrypt_payload_if_needed(raw_payload)

        scorecards_in = payload.get('scorecards', [])
        if not isinstance(scorecards_in, list):
            raise ValueError("'scorecards' must be a list.")

        accepted = []
        rejected = []

        for item in scorecards_in:
            client_ref = item.get('client_ref', 'unknown')
            try:
                result = SyncController._process_one(uid, item)
                accepted.append(result)
            except Exception as exc:
                log.warning("Sync rejected item %s: %s", client_ref, exc)
                rejected.append({
                    'client_ref': client_ref,
                    'reason':     str(exc),
                })

        return {
            'accepted' : accepted,
            'rejected' : rejected,
            'server_ts': datetime.now(timezone.utc).isoformat(),
        }

    # ─────────────────────────────────────────────────────────────────────
    @staticmethod
    def _decrypt_payload_if_needed(raw: dict) -> dict:
        """
        If raw contains 'encrypted_payload', decrypt it with AES-256-GCM
        and parse the JSON. Otherwise return raw as-is.
        """
        if 'encrypted_payload' not in raw:
            return raw

        try:
            decrypted_str = decrypt_pii(raw['encrypted_payload'])
            return json.loads(decrypted_str)
        except Exception as e:
            raise ValueError(f"Payload decryption failed: {e}") from e

    # ─────────────────────────────────────────────────────────────────────
    @staticmethod
    def _process_one(uid: uuid.UUID, item: dict) -> dict:
        """
        Process a single scorecard item from the batch.

        SERVER-AUTHORITATIVE conflict resolution:
          Checks for existing (student_id, played_at, tee_id) combination.
          If found → rejected with 'duplicate' reason.
          If not found → delegates to ScorecardController.submit_scorecard().

        Args:
            uid:  authenticated student UUID
            item: single scorecard dict from the batch

        Returns:
            dict: {client_ref, server_id}

        Raises:
            ValueError: on conflict, format error, or validation failure
        """
        client_ref = item.get('client_ref', str(uuid.uuid4()))

        # ── Validate required fields ──────────────────────────────────────
        required = ['played_at', 'tee_id', 'holes_played', 'gross_score', 'hole_scores']
        missing  = [f for f in required if item.get(f) is None]
        if missing:
            raise ValueError(f"Missing required fields: {', '.join(missing)}.")

        # ── Parse played_at ───────────────────────────────────────────────
        try:
            played_at = date.fromisoformat(str(item['played_at']))
        except ValueError:
            raise ValueError(f"Invalid played_at date format. Use YYYY-MM-DD.")

        # ── Validate tee_id format ────────────────────────────────────────
        try:
            tee_uuid = uuid.UUID(str(item['tee_id']))
        except (ValueError, AttributeError):
            raise ValueError("Invalid tee_id format — must be a valid UUID.")

        # ── Server-authoritative duplicate check ──────────────────────────
        duplicate = (
            Scorecard.query
            .filter_by(
                student_id=uid,
                played_at =played_at,
                tee_id    =tee_uuid,
            )
            .first()
        )
        if duplicate:
            raise ValueError(
                f"Duplicate round — server record {duplicate.id} for "
                f"{played_at.isoformat()} on tee {tee_uuid} already exists. "
                "Server version takes precedence."
            )

        # ── Delegate to the existing scorecard controller ─────────────────
        result = ScorecardController.submit_scorecard(str(uid), item)

        return {
            'client_ref': client_ref,
            'server_id':  str(result['scorecard']['id']),
            'new_handicap_index': result.get('new_handicap_index'),
        }
