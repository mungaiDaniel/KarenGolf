"""
pg_cron job setup for compliance tasks.

Blueprint requirement: consent purge must be executed via database cron (pg_cron),
not only via application schedulers.
"""

from sqlalchemy import text


def setup_pg_cron_consent_cleanup(db):
    """
    Creates the SQL function backing the consent purge and schedules it via pg_cron
    when pg_cron is available.

    This is intentionally idempotent:
    - The SQL function is CREATE OR REPLACE.
    - The cron schedule is unscheduled (best-effort) then re-scheduled.
    """

    # 1) Create/replace the purge function (set-based; no loops).
    #    - Marks expired PENDING approvals as REJECTED
    #    - Deactivates the student user account only if the student has no
    #      approved parent-child link.
    db.session.execute(
        text(
            """
            CREATE OR REPLACE FUNCTION public.consent_purge_expired()
            RETURNS void
            LANGUAGE plpgsql
            AS $$
            DECLARE
              cutoff timestamptz := now() - interval '7 days';
              v_reason text := 'Request automatically expired after 7 days without guardian action.';
            BEGIN
              WITH expired AS (
                UPDATE public.pending_approvals
                SET status = 'REJECTED',
                    actioned_at = now(),
                    rejection_reason = v_reason,
                    updated_at = now()
                WHERE status = 'PENDING'
                  AND created_at < cutoff
                RETURNING student_id
              )
              UPDATE public.users u
              SET is_active = false,
                  updated_at = now()
              WHERE u.id IN (SELECT DISTINCT student_id FROM expired)
                AND NOT EXISTS (
                  SELECT 1
                  FROM public.parent_child_map pcm
                  WHERE pcm.child_id = u.id
                );
            END;
            $$;
            """
        )
    )

    # 2) Schedule via pg_cron only if the extension is installed.
    #    If pg_cron isn't installed, we simply skip scheduling.
    db.session.execute(
        text(
            """
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_cron') THEN
                BEGIN
                  PERFORM cron.unschedule('consent_purge_expired_daily');
                EXCEPTION WHEN others THEN
                  -- Job may not exist yet; ignore.
                  NULL;
                END;

                PERFORM cron.schedule(
                  'consent_purge_expired_daily',
                  '0 3 * * *',
                  'SELECT public.consent_purge_expired();'
                );
              END IF;
            END $$;
            """
        )
    )

    db.session.commit()

