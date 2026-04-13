"""Initial schema - create all tables for 17 modules

Revision ID: 001_initial_schema
Revises: 
Create Date: 2026-03-20 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '001_initial_schema'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create all tables."""
    
    # Users and Auth
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('email', sa.String(), nullable=False),
        sa.Column('password_hash', sa.String(), nullable=True),
        sa.Column('first_name', sa.String(), nullable=True),
        sa.Column('last_name', sa.String(), nullable=True),
        sa.Column('date_of_birth', sa.Date(), nullable=True),
        sa.Column('role', sa.String(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('is_consent_verified', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('current_hcp_index', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email')
    )
    
    # Token Blocklist
    op.create_table(
        'token_blocklist',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('jti', sa.String(), nullable=False),
        sa.Column('user_id', postgresql.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('jti'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE')
    )
    
    # Courses
    op.create_table(
        'courses',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('location', sa.String(), nullable=True),
        sa.Column('par', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Tees
    op.create_table(
        'tees',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('course_id', postgresql.UUID(), nullable=False),
        sa.Column('color', sa.String(), nullable=False),
        sa.Column('course_rating', sa.Float(), nullable=False),
        sa.Column('slope_rating', sa.Integer(), nullable=False),
        sa.Column('par', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['course_id'], ['courses.id'], ondelete='CASCADE')
    )
    
    # Holes
    op.create_table(
        'holes',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('tee_id', postgresql.UUID(), nullable=False),
        sa.Column('hole_number', sa.Integer(), nullable=False),
        sa.Column('par', sa.Integer(), nullable=False),
        sa.Column('stroke_index', sa.Integer(), nullable=False),
        sa.Column('handicap', sa.Integer(), nullable=True),
        sa.Column('geometry', postgresql.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['tee_id'], ['tees.id'], ondelete='CASCADE')
    )
    
    # Scorecards
    op.create_table(
        'scorecards',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('student_id', postgresql.UUID(), nullable=False),
        sa.Column('tee_id', postgresql.UUID(), nullable=False),
        sa.Column('gross_score', sa.Integer(), nullable=False),
        sa.Column('adjusted_gross', sa.Integer(), nullable=True),
        sa.Column('score_differential', sa.Float(), nullable=True),
        sa.Column('course_handicap', sa.Float(), nullable=True),
        sa.Column('playing_handicap', sa.Float(), nullable=True),
        sa.Column('pcc', sa.Float(), nullable=True),
        sa.Column('is_qualifying', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('is_verified', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('anomaly_severity', sa.String(), nullable=True),
        sa.Column('played_at', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tee_id'], ['tees.id'], ondelete='SET NULL')
    )
    
    # Hole Scores
    op.create_table(
        'hole_scores',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('scorecard_id', postgresql.UUID(), nullable=False),
        sa.Column('hole_id', postgresql.UUID(), nullable=False),
        sa.Column('strokes', sa.Integer(), nullable=False),
        sa.Column('adjusted_strokes', sa.Integer(), nullable=True),
        sa.Column('strokes_received', sa.Integer(), nullable=True),
        sa.Column('stableford_points', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['scorecard_id'], ['scorecards.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['hole_id'], ['holes.id'], ondelete='SET NULL')
    )
    
    # Evaluations
    op.create_table(
        'evaluations',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('student_id', postgresql.UUID(), nullable=False),
        sa.Column('coach_id', postgresql.UUID(), nullable=False),
        sa.Column('level', sa.Integer(), nullable=False),
        sa.Column('technical_metrics', postgresql.JSON(), nullable=True),
        sa.Column('etiquette_passed', sa.Boolean(), nullable=True),
        sa.Column('rules_passed', sa.Boolean(), nullable=True),
        sa.Column('passed', sa.Boolean(), nullable=True),
        sa.Column('remarks', sa.Text(), nullable=True),
        sa.Column('evaluated_on', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['coach_id'], ['users.id'], ondelete='CASCADE'),
        sa.CheckConstraint('level >= 1 AND level <= 8')
    )
    
    # Coach Evaluations (Anonymous Ratings)
    op.create_table(
        'coach_evaluations',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('coach_id', postgresql.UUID(), nullable=False),
        sa.Column('author_id', postgresql.UUID(), nullable=False),
        sa.Column('rating', sa.Integer(), nullable=False),
        sa.Column('feedback', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['coach_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='CASCADE'),
        sa.CheckConstraint('rating >= 1 AND rating <= 5')
    )
    
    # Parent-Child Relationships
    op.create_table(
        'parent_child_maps',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('parent_id', postgresql.UUID(), nullable=False),
        sa.Column('child_id', postgresql.UUID(), nullable=False),
        sa.Column('is_approved', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('consent_date', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['parent_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['child_id'], ['users.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('parent_id', 'child_id')
    )
    
    # Academies
    op.create_table(
        'academies',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('location', sa.String(), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('contact_email', sa.String(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name')
    )
    
    # Academy Coaches
    op.create_table(
        'academy_coaches',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('academy_id', postgresql.UUID(), nullable=False),
        sa.Column('coach_id', postgresql.UUID(), nullable=False),
        sa.Column('is_head_coach', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('joined_at', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['academy_id'], ['academies.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['coach_id'], ['users.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('academy_id', 'coach_id')
    )
    
    # Academy Members
    op.create_table(
        'academy_members',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('academy_id', postgresql.UUID(), nullable=False),
        sa.Column('student_id', postgresql.UUID(), nullable=False),
        sa.Column('enrolled_at', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['academy_id'], ['academies.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('academy_id', 'student_id')
    )
    
    # KCC Members
    op.create_table(
        'kcc_members',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('member_number', sa.String(), nullable=False),
        sa.Column('full_name', sa.String(), nullable=False),
        sa.Column('phone', sa.String(), nullable=True),
        sa.Column('email', sa.String(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('imported_at', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('member_number')
    )
    
    # Events
    op.create_table(
        'events',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('event_type', sa.String(), nullable=False),
        sa.Column('academy_id', postgresql.UUID(), nullable=True),
        sa.Column('location', sa.String(), nullable=True),
        sa.Column('scheduled_at', sa.DateTime(), nullable=False),
        sa.Column('scheduled_end', sa.DateTime(), nullable=True),
        sa.Column('max_capacity', sa.Integer(), nullable=True),
        sa.Column('is_public', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_by', postgresql.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['academy_id'], ['academies.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='CASCADE')
    )
    
    # Event RSVPs
    op.create_table(
        'event_rsvps',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('event_id', postgresql.UUID(), nullable=False),
        sa.Column('student_id', postgresql.UUID(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('rsvp_at', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['event_id'], ['events.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE')
    )
    
    # Attendance
    op.create_table(
        'attendances',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('event_id', postgresql.UUID(), nullable=False),
        sa.Column('student_id', postgresql.UUID(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('recorded_at', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['event_id'], ['events.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE')
    )
    
    # Tournaments
    op.create_table(
        'tournaments',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('course_id', postgresql.UUID(), nullable=False),
        sa.Column('min_hcp_index', sa.Float(), nullable=True),
        sa.Column('max_hcp_index', sa.Float(), nullable=True),
        sa.Column('min_level', sa.Integer(), nullable=True),
        sa.Column('max_capacity', sa.Integer(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['course_id'], ['courses.id'], ondelete='SET NULL')
    )
    
    # Tournament Entries
    op.create_table(
        'tournament_entries',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('tournament_id', postgresql.UUID(), nullable=False),
        sa.Column('student_id', postgresql.UUID(), nullable=False),
        sa.Column('final_score', sa.Integer(), nullable=True),
        sa.Column('final_position', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('entered_at', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['tournament_id'], ['tournaments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE')
    )
    
    # Leaderboards
    op.create_table(
        'leaderboards',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('tournament_id', postgresql.UUID(), nullable=False),
        sa.Column('student_id', postgresql.UUID(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('score', sa.Integer(), nullable=False),
        sa.Column('rounds', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['tournament_id'], ['tournaments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE')
    )
    
    # Channels (Chat)
    op.create_table(
        'channels',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('academy_id', postgresql.UUID(), nullable=True),
        sa.Column('tournament_id', postgresql.UUID(), nullable=True),
        sa.Column('type', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['academy_id'], ['academies.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tournament_id'], ['tournaments.id'], ondelete='CASCADE')
    )
    
    # Messages
    op.create_table(
        'messages',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('channel_id', postgresql.UUID(), nullable=False),
        sa.Column('sender_id', postgresql.UUID(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['channel_id'], ['channels.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['sender_id'], ['users.id'], ondelete='CASCADE')
    )
    
    # Announcements
    op.create_table(
        'announcements',
        sa.Column('id', postgresql.UUID(), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('type', sa.String(), nullable=False),
        sa.Column('priority', sa.String(), nullable=False),
        sa.Column('created_by', postgresql.UUID(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='CASCADE')
    )


def downgrade() -> None:
    """Drop all tables."""
    op.drop_table('announcements')
    op.drop_table('messages')
    op.drop_table('channels')
    op.drop_table('leaderboards')
    op.drop_table('tournament_entries')
    op.drop_table('tournaments')
    op.drop_table('attendances')
    op.drop_table('event_rsvps')
    op.drop_table('events')
    op.drop_table('kcc_members')
    op.drop_table('academy_members')
    op.drop_table('academy_coaches')
    op.drop_table('academies')
    op.drop_table('parent_child_maps')
    op.drop_table('coach_evaluations')
    op.drop_table('evaluations')
    op.drop_table('hole_scores')
    op.drop_table('scorecards')
    op.drop_table('holes')
    op.drop_table('tees')
    op.drop_table('courses')
    op.drop_table('token_blocklist')
    op.drop_table('users')
