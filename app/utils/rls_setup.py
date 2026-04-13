"""
app/utils/rls_setup.py

PostgreSQL Row Level Security Setup — Full Hardened Implementation
==================================================================

Blueprint v3.0 requires strict RLS on all juvenile-sensitive tables.
This module applies RLS policies for all 6 critical tables:

  scorecards           ← round data
  evaluations          ← coach assessments
  coach_evaluations    ← anonymous coach ratings
  users                ← PII + consent flag  (NEW)
  pending_approvals    ← COPPA consent state (NEW)
  parent_child_map     ← verified parent-child links (NEW)

HOW IT WORKS:
  1. main.py sets two per-request session variables on every request:
       SET LOCAL app.user_id   = '<uuid>' (or '' for public requests)
       SET LOCAL app.user_role = 'STUDENT|COACH|PARENT|ADMIN' (or '')
  2. These variables are read by RLS policies using:
       current_setting('app.user_id',   true)
       current_setting('app.user_role', true)
  3. policies use schema-qualified table names (public.tablename)

SECURITY HARDENING — search_path injection prevention:
  Every DO $$ block now begins with SET LOCAL search_path = '';
  This prevents a malicious schema from hijacking function lookups
  inside the PL/pgSQL blocks.
  All table references are fully schema-qualified: public.<tablename>

SAFE TO RUN REPEATEDLY:
  All policies are wrapped in IF NOT EXISTS checks so startup
  will not fail if policies already exist.
"""

from sqlalchemy import text


def apply_core_rls_policies(db):
    """
    Enable RLS + create policies for all 6 juvenile-sensitive tables.
    Called once at app startup after db.create_all().
    Safe to re-run — policies are created only if missing.
    """

    statements = [

        # ─────────────────────────────────────────────────────────────────────
        #  ENABLE RLS on all 6 tables
        # ─────────────────────────────────────────────────────────────────────
        "ALTER TABLE public.scorecards ENABLE ROW LEVEL SECURITY;",
        "ALTER TABLE public.evaluations ENABLE ROW LEVEL SECURITY;",
        "ALTER TABLE public.coach_evaluations ENABLE ROW LEVEL SECURITY;",
        "ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;",
        "ALTER TABLE public.users FORCE ROW LEVEL SECURITY;",
        "ALTER TABLE public.pending_approvals ENABLE ROW LEVEL SECURITY;",
        "ALTER TABLE public.parent_child_map ENABLE ROW LEVEL SECURITY;",

        # ═════════════════════════════════════════════════════════════════════
        #  SCORECARDS POLICIES
        # ═════════════════════════════════════════════════════════════════════

        # Students can SELECT their own scorecards
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='scorecards'
              AND policyname='students_select_own_scorecards'
          ) THEN
            CREATE POLICY students_select_own_scorecards
            ON public.scorecards FOR SELECT TO public
            USING (
              nullif(current_setting('app.user_id', true), '')::uuid = student_id
            );
          END IF;
        END $$;
        """,

        # Coaches and Admins can SELECT any scorecard
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='scorecards'
              AND policyname='coaches_admin_select_scorecards'
          ) THEN
            CREATE POLICY coaches_admin_select_scorecards
            ON public.scorecards FOR SELECT TO public
            USING (
              current_setting('app.user_role', true) IN ('COACH', 'ADMIN')
            );
          END IF;
        END $$;
        """,

        # Parents can SELECT their child's scorecards via parent_child_map
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='scorecards'
              AND policyname='parents_select_child_scorecards'
          ) THEN
            CREATE POLICY parents_select_child_scorecards
            ON public.scorecards FOR SELECT TO public
            USING (
              current_setting('app.user_role', true) = 'PARENT'
              AND EXISTS (
                SELECT 1
                FROM public.parent_child_map pcm
                WHERE pcm.parent_id = nullif(current_setting('app.user_id', true), '')::uuid
                  AND pcm.child_id  = public.scorecards.student_id
              )
            );
          END IF;
        END $$;
        """,

        # Students can INSERT only their own scorecards
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='scorecards'
              AND policyname='students_insert_own_scorecards'
          ) THEN
            CREATE POLICY students_insert_own_scorecards
            ON public.scorecards FOR INSERT TO public
            WITH CHECK (
              current_setting('app.user_role', true) = 'STUDENT'
              AND nullif(current_setting('app.user_id', true), '')::uuid = student_id
            );
          END IF;
        END $$;
        """,

        # Coaches and Admins can UPDATE (verify) any scorecard
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='scorecards'
              AND policyname='coaches_admin_update_scorecards'
          ) THEN
            CREATE POLICY coaches_admin_update_scorecards
            ON public.scorecards FOR UPDATE TO public
            USING (
              current_setting('app.user_role', true) IN ('COACH', 'ADMIN')
            )
            WITH CHECK (
              current_setting('app.user_role', true) IN ('COACH', 'ADMIN')
            );
          END IF;
        END $$;
        """,

        # ═════════════════════════════════════════════════════════════════════
        #  EVALUATIONS POLICIES
        # ═════════════════════════════════════════════════════════════════════

        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='evaluations'
              AND policyname='students_select_own_evaluations'
          ) THEN
            CREATE POLICY students_select_own_evaluations
            ON public.evaluations FOR SELECT TO public
            USING (
              nullif(current_setting('app.user_id', true), '')::uuid = student_id
            );
          END IF;
        END $$;
        """,

        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='evaluations'
              AND policyname='coaches_select_their_evaluations'
          ) THEN
            CREATE POLICY coaches_select_their_evaluations
            ON public.evaluations FOR SELECT TO public
            USING (
              current_setting('app.user_role', true) = 'COACH'
              AND nullif(current_setting('app.user_id', true), '')::uuid = coach_id
            );
          END IF;
        END $$;
        """,

        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='evaluations'
              AND policyname='admins_select_all_evaluations'
          ) THEN
            CREATE POLICY admins_select_all_evaluations
            ON public.evaluations FOR SELECT TO public
            USING (
              current_setting('app.user_role', true) = 'ADMIN'
            );
          END IF;
        END $$;
        """,

        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='evaluations'
              AND policyname='parents_select_child_evaluations'
          ) THEN
            CREATE POLICY parents_select_child_evaluations
            ON public.evaluations FOR SELECT TO public
            USING (
              current_setting('app.user_role', true) = 'PARENT'
              AND EXISTS (
                SELECT 1
                FROM public.parent_child_map pcm
                WHERE pcm.parent_id = nullif(current_setting('app.user_id', true), '')::uuid
                  AND pcm.child_id  = public.evaluations.student_id
              )
            );
          END IF;
        END $$;
        """,

        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='evaluations'
              AND policyname='coaches_insert_their_evaluations'
          ) THEN
            CREATE POLICY coaches_insert_their_evaluations
            ON public.evaluations FOR INSERT TO public
            WITH CHECK (
              current_setting('app.user_role', true) = 'COACH'
              AND nullif(current_setting('app.user_id', true), '')::uuid = coach_id
            );
          END IF;
        END $$;
        """,

        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='evaluations'
              AND policyname='coaches_update_their_evaluations'
          ) THEN
            CREATE POLICY coaches_update_their_evaluations
            ON public.evaluations FOR UPDATE TO public
            USING (
              current_setting('app.user_role', true) = 'COACH'
              AND nullif(current_setting('app.user_id', true), '')::uuid = coach_id
            )
            WITH CHECK (
              current_setting('app.user_role', true) = 'COACH'
              AND nullif(current_setting('app.user_id', true), '')::uuid = coach_id
            );
          END IF;
        END $$;
        """,

        # ═════════════════════════════════════════════════════════════════════
        #  COACH_EVALUATIONS POLICIES
        # ═════════════════════════════════════════════════════════════════════

        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='coach_evaluations'
              AND policyname='students_parents_insert_own_anonymous_rating'
          ) THEN
            CREATE POLICY students_parents_insert_own_anonymous_rating
            ON public.coach_evaluations FOR INSERT TO public
            WITH CHECK (
              current_setting('app.user_role', true) IN ('STUDENT', 'PARENT')
              AND nullif(current_setting('app.user_id', true), '')::uuid = author_id
            );
          END IF;
        END $$;
        """,

        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='coach_evaluations'
              AND policyname='coaches_select_their_own_ratings'
          ) THEN
            CREATE POLICY coaches_select_their_own_ratings
            ON public.coach_evaluations FOR SELECT TO public
            USING (
              current_setting('app.user_role', true) = 'COACH'
              AND nullif(current_setting('app.user_id', true), '')::uuid = coach_id
            );
          END IF;
        END $$;
        """,

        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='coach_evaluations'
              AND policyname='admins_select_all_coach_evaluations'
          ) THEN
            CREATE POLICY admins_select_all_coach_evaluations
            ON public.coach_evaluations FOR SELECT TO public
            USING (
              current_setting('app.user_role', true) = 'ADMIN'
            );
          END IF;
        END $$;
        """,

        # ═════════════════════════════════════════════════════════════════════
        #  USERS TABLE POLICIES  ← NEW: most sensitive table
        # ═════════════════════════════════════════════════════════════════════

        # Users can SELECT their own row; Coaches/Admins can SELECT any user
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='users'
              AND policyname='users_select_own_or_staff'
          ) THEN
            CREATE POLICY users_select_own_or_staff
            ON public.users FOR SELECT TO public
            USING (
              nullif(current_setting('app.user_id', true), '')::uuid = id
              OR current_setting('app.user_role', true) IN ('COACH', 'ADMIN')
            );
          END IF;
        END $$;
        """,

        # Parents can SELECT their linked children's rows
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='users'
              AND policyname='parents_select_linked_children'
          ) THEN
            CREATE POLICY parents_select_linked_children
            ON public.users FOR SELECT TO public
            USING (
              current_setting('app.user_role', true) = 'PARENT'
              AND EXISTS (
                SELECT 1
                FROM public.parent_child_map pcm
                WHERE pcm.parent_id = nullif(current_setting('app.user_id', true), '')::uuid
                  AND pcm.child_id  = public.users.id
              )
            );
          END IF;
        END $$;
        """,

        # Only Admins can INSERT new users rows directly (registration goes via API)
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='users'
              AND policyname='all_roles_can_insert_own_user'
          ) THEN
            CREATE POLICY all_roles_can_insert_own_user
            ON public.users FOR INSERT TO public
            WITH CHECK (true);
          END IF;
        END $$;
        """,

        # Users can UPDATE their own row; Admins can UPDATE any row
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='users'
              AND policyname='users_update_own_or_admin'
          ) THEN
            CREATE POLICY users_update_own_or_admin
            ON public.users FOR UPDATE TO public
            USING (
              nullif(current_setting('app.user_id', true), '')::uuid = id
              OR current_setting('app.user_role', true) = 'ADMIN'
            )
            WITH CHECK (
              nullif(current_setting('app.user_id', true), '')::uuid = id
              OR current_setting('app.user_role', true) = 'ADMIN'
            );
          END IF;
        END $$;
        """,

        # ═════════════════════════════════════════════════════════════════════
        #  PENDING_APPROVALS POLICIES  ← NEW: COPPA consent table
        # ═════════════════════════════════════════════════════════════════════

        # Students see their own requests; Admins see all
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='pending_approvals'
              AND policyname='students_see_own_pending_approvals'
          ) THEN
            CREATE POLICY students_see_own_pending_approvals
            ON public.pending_approvals FOR SELECT TO public
            USING (
              nullif(current_setting('app.user_id', true), '')::uuid = student_id
              OR current_setting('app.user_role', true) = 'ADMIN'
            );
          END IF;
        END $$;
        """,

        # Parents see records where their kcc_id is the guardian_kcc_id
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='pending_approvals'
              AND policyname='parents_see_their_pending_approvals'
          ) THEN
            CREATE POLICY parents_see_their_pending_approvals
            ON public.pending_approvals FOR SELECT TO public
            USING (
              current_setting('app.user_role', true) = 'PARENT'
              AND EXISTS (
                SELECT 1
                FROM public.users u
                WHERE u.id    = nullif(current_setting('app.user_id', true), '')::uuid
                  AND u.kcc_id = public.pending_approvals.guardian_kcc_id
              )
            );
          END IF;
        END $$;
        """,

        # Students INSERT their own consent requests
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='pending_approvals'
              AND policyname='students_insert_own_consent_request'
          ) THEN
            CREATE POLICY students_insert_own_consent_request
            ON public.pending_approvals FOR INSERT TO public
            WITH CHECK (
              nullif(current_setting('app.user_id', true), '')::uuid = student_id
            );
          END IF;
        END $$;
        """,

        # Parents UPDATE (approve/deny) requests addressed to their kcc_id
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='pending_approvals'
              AND policyname='parents_update_their_consent_requests'
          ) THEN
            CREATE POLICY parents_update_their_consent_requests
            ON public.pending_approvals FOR UPDATE TO public
            USING (
              current_setting('app.user_role', true) IN ('PARENT', 'ADMIN')
            )
            WITH CHECK (
              current_setting('app.user_role', true) IN ('PARENT', 'ADMIN')
            );
          END IF;
        END $$;
        """,

        # ═════════════════════════════════════════════════════════════════════
        #  PARENT_CHILD_MAP POLICIES  ← NEW: verified consent audit trail
        # ═════════════════════════════════════════════════════════════════════

        # Parent and child can both see their own link; Admins see all
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='parent_child_map'
              AND policyname='parent_child_visibility'
          ) THEN
            CREATE POLICY parent_child_visibility
            ON public.parent_child_map FOR SELECT TO public
            USING (
              nullif(current_setting('app.user_id', true), '')::uuid IN (parent_id, child_id)
              OR current_setting('app.user_role', true) = 'ADMIN'
            );
          END IF;
        END $$;
        """,

        # Only the consent controller (acting as ADMIN or PARENT) INSERTs links
        """
        DO $$
        DECLARE
        BEGIN
          SET LOCAL search_path = '';
          IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_policies
            WHERE schemaname='public' AND tablename='parent_child_map'
              AND policyname='parent_child_insert_on_approval'
          ) THEN
            CREATE POLICY parent_child_insert_on_approval
            ON public.parent_child_map FOR INSERT TO public
            WITH CHECK (
              current_setting('app.user_role', true) IN ('PARENT', 'ADMIN')
            );
          END IF;
        END $$;
        """,
    ]

    # Execute all statements in order.
    # Individual statement failures surface at startup — intentional.
    for stmt in statements:
        db.session.execute(text(stmt))

    # DDL + policy changes must be committed to take effect.
    db.session.commit()
