"""
app/jobs/scheduler.py

APScheduler setup and job registration.
Called once during app factory startup in main.py.

Jobs registered:
  1. consent_cleanup  — daily at 02:00 EAT (23:00 UTC)
     Purges PENDING consent requests older than 7 days
     and deactivates the minor accounts with no approved guardian.

  2. hcp_recalculate  — nightly at 03:00 EAT (00:00 UTC)
     Recalculates the Handicap Index for every student who has
     played a new qualifying round since the last nightly run.
     Runs after consent_cleanup so deactivated accounts are excluded.

Both jobs are wrapped in try/except so a crash in one job never
stops the other from running.
"""

import logging
from flask_apscheduler import APScheduler

logger = logging.getLogger(__name__)

scheduler = APScheduler()


def init_scheduler(app):
    """
    Initialise APScheduler and register all background jobs.
    Called from main.py create_app() after all extensions are ready.

    Usage in main.py:
        from app.jobs.scheduler import init_scheduler
        init_scheduler(app)
    """
    scheduler.init_app(app)

    # ── Job 1: Daily consent cleanup ─────────────────────────────
    # Runs at 23:00 UTC = 02:00 EAT (East Africa Time = UTC+3)
    scheduler.add_job(
        id       = 'consent_cleanup',
        func     = _run_consent_cleanup,
        trigger  = 'cron',
        hour     = 23,
        minute   = 0,
        misfire_grace_time = 3600,   # allow 1hr late start
        replace_existing   = True,
    )

    # ── Job 2: Nightly handicap recalculation ─────────────────────
    # Runs at 00:00 UTC = 03:00 EAT
    scheduler.add_job(
        id       = 'hcp_recalculate',
        func     = _run_hcp_recalculation,
        trigger  = 'cron',
        hour     = 0,
        minute   = 0,
        misfire_grace_time = 3600,
        replace_existing   = True,
    )

    scheduler.start()
    logger.info("APScheduler started with 2 registered jobs.")


def _run_consent_cleanup():
    """Wrapper that runs consent_cleanup inside the app context."""
    try:
        from app.jobs.consent_cleanup import run_consent_cleanup
        result = run_consent_cleanup()
        logger.info(
            f"[consent_cleanup] Purged {result['purged_requests']} "
            f"requests, deactivated {result['deactivated_accounts']} accounts."
        )
    except Exception as e:
        logger.error(f"[consent_cleanup] Job failed: {str(e)}", exc_info=True)


def _run_hcp_recalculation():
    """Wrapper that runs hcp_recalc inside the app context."""
    try:
        from app.jobs.hcp_recalc import run_hcp_recalculation
        result = run_hcp_recalculation()
        logger.info(
            f"[hcp_recalc] Recalculated {result['recalculated']} "
            f"student indexes."
        )
    except Exception as e:
        logger.error(f"[hcp_recalc] Job failed: {str(e)}", exc_info=True)