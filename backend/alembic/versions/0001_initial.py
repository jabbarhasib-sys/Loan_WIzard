from alembic import op
import sqlalchemy as sa

revision = '0001_initial'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        'applications',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('application_id', sa.String(), nullable=False, unique=True),
        sa.Column('idempotency_key', sa.String(), nullable=False, unique=True),
        sa.Column('version', sa.Integer(), nullable=False, default=1),
        sa.Column('state_json', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_applications_application_id', 'applications', ['application_id'], unique=True)
    op.create_index('ix_applications_idempotency_key', 'applications', ['idempotency_key'], unique=True)

    op.create_table(
        'audit_records',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('application_id', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('data', sa.JSON(), nullable=False),
    )
    op.create_index('ix_audit_records_application_id', 'audit_records', ['application_id'])

    op.create_table(
        'timeline_events',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('application_id', sa.String(), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('component', sa.String(), nullable=False),
        sa.Column('event', sa.String(), nullable=False),
        sa.Column('reason_codes', sa.JSON(), nullable=False),
    )
    op.create_index('ix_timeline_events_application_id', 'timeline_events', ['application_id'])

def downgrade():
    op.drop_table('timeline_events')
    op.drop_table('audit_records')
    op.drop_table('applications')
