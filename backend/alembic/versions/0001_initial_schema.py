"""initial schema

Revision ID: 0001
Revises: 
Create Date: 2026-12-03 13:42:41.610260

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('courses',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('external_id', sa.Integer(), nullable=True),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('study_semester', sa.Integer(), nullable=False),
    sa.Column('lecture_hours', sa.Integer(), nullable=False),
    sa.Column('exercise_hours', sa.Integer(), nullable=False),
    sa.Column('practicum_hours', sa.Integer(), nullable=True),
    sa.Column('mandatory', sa.Boolean(), nullable=False),
    sa.Column('lecture_sessions', sa.Integer(), nullable=False),
    sa.Column('exercise_sessions', sa.Integer(), nullable=False),
    sa.CheckConstraint('study_semester BETWEEN 1 AND 8', name=op.f('ck_courses_study_semester_range')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_courses')),
    sa.UniqueConstraint('external_id', name=op.f('uq_courses_external_id'))
    )
    op.create_table('rooms',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('capacity', sa.Integer(), nullable=True),
    sa.Column('room_type', sa.String(length=50), nullable=True),
    sa.Column('equipment', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rooms')),
    sa.UniqueConstraint('name', name=op.f('uq_rooms_name'))
    )
    op.create_table('semesters',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('academic_year', sa.String(length=9), nullable=False),
    sa.Column('term', sa.Enum('winter', 'summer', name='term', native_enum=False, length=20), nullable=False),
    sa.Column('days', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[0, 1, 2, 3, 4]'::jsonb"), nullable=False),
    sa.Column('first_slot_start', sa.Time(), server_default=sa.text("'09:15'"), nullable=False),
    sa.Column('slots_per_day', sa.Integer(), server_default='12', nullable=False),
    sa.Column('slot_minutes', sa.Integer(), server_default='60', nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_semesters')),
    sa.UniqueConstraint('academic_year', 'term', name=op.f('uq_semesters_academic_year'))
    )
    op.create_table('study_programs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=20), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_study_programs')),
    sa.UniqueConstraint('code', name=op.f('uq_study_programs_code'))
    )
    op.create_table('teachers',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('external_id', sa.Integer(), nullable=True),
    sa.Column('first_name', sa.String(length=100), nullable=False),
    sa.Column('last_name', sa.String(length=100), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=True),
    sa.Column('title', sa.Enum('teacher', 'assistant', name='teachertitle', native_enum=False, length=20), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_teachers')),
    sa.UniqueConstraint('email', name=op.f('uq_teachers_email')),
    sa.UniqueConstraint('external_id', name=op.f('uq_teachers_external_id'))
    )
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('full_name', sa.String(length=255), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    op.create_table('allocations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('external_id', sa.Integer(), nullable=True),
    sa.Column('semester_id', sa.Integer(), nullable=False),
    sa.Column('teacher_id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('class_type', sa.Enum('lecture', 'exercise', name='classtype', native_enum=False, length=20), nullable=False),
    sa.Column('session_count', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['course_id'], ['courses.id'], name=op.f('fk_allocations_course_id_courses')),
    sa.ForeignKeyConstraint(['semester_id'], ['semesters.id'], name=op.f('fk_allocations_semester_id_semesters'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['teacher_id'], ['teachers.id'], name=op.f('fk_allocations_teacher_id_teachers')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_allocations'))
    )
    op.create_table('change_logs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('entity', sa.String(length=100), nullable=False),
    sa.Column('entity_id', sa.Integer(), nullable=True),
    sa.Column('action', sa.String(length=50), nullable=False),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_change_logs_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_change_logs'))
    )
    op.create_table('constraints',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('semester_id', sa.Integer(), nullable=False),
    sa.Column('type', sa.String(length=100), nullable=False),
    sa.Column('parameters', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('weight', sa.Integer(), server_default='1', nullable=False),
    sa.Column('is_hard', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.ForeignKeyConstraint(['semester_id'], ['semesters.id'], name=op.f('fk_constraints_semester_id_semesters'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_constraints'))
    )
    op.create_table('course_study_programs',
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('study_program_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['course_id'], ['courses.id'], name=op.f('fk_course_study_programs_course_id_courses'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['study_program_id'], ['study_programs.id'], name=op.f('fk_course_study_programs_study_program_id_study_programs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('course_id', 'study_program_id', name=op.f('pk_course_study_programs'))
    )
    op.create_table('schedule_versions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('semester_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('status', sa.Enum('draft', 'final', name='schedulestatus', native_enum=False, length=20), server_default='draft', nullable=False),
    sa.Column('origin', sa.Enum('generated', 'manual', 'copy', name='scheduleorigin', native_enum=False, length=20), nullable=False),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_schedule_versions_created_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['semester_id'], ['semesters.id'], name=op.f('fk_schedule_versions_semester_id_semesters'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_schedule_versions'))
    )
    op.create_index('uq_schedule_versions_final_per_semester', 'schedule_versions', ['semester_id'], unique=True, postgresql_where=sa.text("status = 'final'"))
    op.create_table('student_groups',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('semester_id', sa.Integer(), nullable=False),
    sa.Column('study_program_id', sa.Integer(), nullable=True),
    sa.Column('name', sa.String(length=50), nullable=False),
    sa.Column('study_year', sa.Integer(), nullable=True),
    sa.Column('size', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['semester_id'], ['semesters.id'], name=op.f('fk_student_groups_semester_id_semesters'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['study_program_id'], ['study_programs.id'], name=op.f('fk_student_groups_study_program_id_study_programs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_student_groups')),
    sa.UniqueConstraint('semester_id', 'name', name=op.f('uq_student_groups_semester_id'))
    )
    op.create_table('class_sessions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('allocation_id', sa.Integer(), nullable=False),
    sa.Column('teacher_id', sa.Integer(), nullable=False),
    sa.Column('ordinal', sa.Integer(), nullable=False),
    sa.Column('duration_slots', sa.Integer(), nullable=False),
    sa.Column('required_room_type', sa.String(length=50), nullable=True),
    sa.Column('required_equipment', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.CheckConstraint('duration_slots BETWEEN 1 AND 4', name=op.f('ck_class_sessions_duration_slots_range')),
    sa.ForeignKeyConstraint(['allocation_id'], ['allocations.id'], name=op.f('fk_class_sessions_allocation_id_allocations'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['teacher_id'], ['teachers.id'], name=op.f('fk_class_sessions_teacher_id_teachers')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_class_sessions')),
    sa.UniqueConstraint('allocation_id', 'ordinal', name=op.f('uq_class_sessions_allocation_id'))
    )
    op.create_table('generation_runs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('semester_id', sa.Integer(), nullable=False),
    sa.Column('requested_by', sa.Integer(), nullable=True),
    sa.Column('status', sa.Enum('queued', 'running', 'done', 'failed', 'cancelled', name='generationstatus', native_enum=False, length=20), server_default='queued', nullable=False),
    sa.Column('settings', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('schedule_version_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['requested_by'], ['users.id'], name=op.f('fk_generation_runs_requested_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['schedule_version_id'], ['schedule_versions.id'], name=op.f('fk_generation_runs_schedule_version_id_schedule_versions'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['semester_id'], ['semesters.id'], name=op.f('fk_generation_runs_semester_id_semesters'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_generation_runs'))
    )
    op.create_table('class_session_student_groups',
    sa.Column('class_session_id', sa.Integer(), nullable=False),
    sa.Column('student_group_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['class_session_id'], ['class_sessions.id'], name=op.f('fk_class_session_student_groups_class_session_id_class_sessions'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['student_group_id'], ['student_groups.id'], name=op.f('fk_class_session_student_groups_student_group_id_student_groups'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('class_session_id', 'student_group_id', name=op.f('pk_class_session_student_groups'))
    )
    op.create_table('placements',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('schedule_version_id', sa.Integer(), nullable=False),
    sa.Column('class_session_id', sa.Integer(), nullable=False),
    sa.Column('room_id', sa.Integer(), nullable=False),
    sa.Column('day', sa.Integer(), nullable=False),
    sa.Column('start_slot', sa.Integer(), nullable=False),
    sa.Column('locked', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.CheckConstraint('day BETWEEN 0 AND 6', name=op.f('ck_placements_day_range')),
    sa.CheckConstraint('start_slot >= 0', name=op.f('ck_placements_start_slot_non_negative')),
    sa.ForeignKeyConstraint(['class_session_id'], ['class_sessions.id'], name=op.f('fk_placements_class_session_id_class_sessions'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], name=op.f('fk_placements_room_id_rooms')),
    sa.ForeignKeyConstraint(['schedule_version_id'], ['schedule_versions.id'], name=op.f('fk_placements_schedule_version_id_schedule_versions'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_placements')),
    sa.UniqueConstraint('schedule_version_id', 'class_session_id', name=op.f('uq_placements_schedule_version_id'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('placements')
    op.drop_table('class_session_student_groups')
    op.drop_table('generation_runs')
    op.drop_table('class_sessions')
    op.drop_table('student_groups')
    op.drop_index('uq_schedule_versions_final_per_semester', table_name='schedule_versions', postgresql_where=sa.text("status = 'final'"))
    op.drop_table('schedule_versions')
    op.drop_table('course_study_programs')
    op.drop_table('constraints')
    op.drop_table('change_logs')
    op.drop_table('allocations')
    op.drop_table('users')
    op.drop_table('teachers')
    op.drop_table('study_programs')
    op.drop_table('semesters')
    op.drop_table('rooms')
    op.drop_table('courses')
