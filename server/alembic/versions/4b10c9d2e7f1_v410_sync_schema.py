"""v410_sync_schema: idempotent sync of post-baseline tables and conversation_id column.

Revision ID: 4b10c9d2e7f1
Revises: 32af45d4996c
Create Date: 2026-12-29 23:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4b10c9d2e7f1"
down_revision: str | Sequence[str] | None = "32af45d4996c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _existing_tables() -> set[str]:
    bind = op.get_bind()
    return set(sa.inspect(bind).get_table_names())


def _existing_columns(table_name: str) -> set[str]:
    bind = op.get_bind()
    return {col["name"] for col in sa.inspect(bind).get_columns(table_name)}


def upgrade() -> None:
    """Create post-baseline tables and columns idempotently."""
    tables = _existing_tables()

    if "conversations" not in tables:
        op.create_table(
            "conversations",
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("category", sa.String(), nullable=True),
            sa.Column("pinned", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("archived", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("title_auto", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.Column("updated_at", sa.String(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_conversations_updated_at", "conversations", ["updated_at"])

    if "chat_messages" in tables and "conversation_id" not in _existing_columns("chat_messages"):
        op.add_column("chat_messages", sa.Column("conversation_id", sa.String(), nullable=True))
        op.create_index("ix_chat_messages_conversation_id", "chat_messages", ["conversation_id"])

    if "agent_tasks" not in tables:
        op.create_table(
            "agent_tasks",
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("idempotency_key", sa.String(), nullable=False),
            sa.Column("device_id", sa.String(), nullable=False),
            sa.Column("kind", sa.String(), nullable=False),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("payload_json", sa.Text(), nullable=False),
            sa.Column("result_json", sa.Text(), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.Column("started_at", sa.String(), nullable=True),
            sa.Column("completed_at", sa.String(), nullable=True),
            sa.Column("cancelled_at", sa.String(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("idempotency_key"),
            sa.CheckConstraint(
                "kind IN ('chat_turn','autonomous_reply','briefing','scheduled_job')"
            ),
            sa.CheckConstraint(
                "status IN ('QUEUED','RUNNING','COMPLETED','FAILED','CANCELLED')"
            ),
        )
        op.create_index("idx_agent_tasks_status_created", "agent_tasks", ["status", "created_at"])
        op.create_index("idx_agent_tasks_device_status", "agent_tasks", ["device_id", "status"])

    if "webauthn_credentials" not in tables:
        op.create_table(
            "webauthn_credentials",
            sa.Column("credential_id", sa.String(), nullable=False),
            sa.Column("public_key", sa.LargeBinary(), nullable=False),
            sa.Column("sign_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("label", sa.String(), nullable=False, server_default="My Passkey"),
            sa.Column("transports_json", sa.Text(), nullable=False, server_default="[]"),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.Column("last_used_at", sa.String(), nullable=True),
            sa.PrimaryKeyConstraint("credential_id"),
        )

    if "encrypted_secrets" not in tables:
        op.create_table(
            "encrypted_secrets",
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("value_enc", sa.LargeBinary(), nullable=False),
            sa.Column("scope", sa.String(), nullable=False, server_default="executor"),
            sa.Column("updated_at", sa.String(), nullable=False),
            sa.PrimaryKeyConstraint("name"),
        )

    if "skill_proposals" not in tables:
        op.create_table(
            "skill_proposals",
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("steps_json", sa.Text(), nullable=False),
            sa.Column("source", sa.String(), nullable=False, server_default="task_success"),
            sa.Column("status", sa.String(), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.Column("approved_at", sa.String(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.CheckConstraint("status IN ('PENDING_APPROVAL','APPROVED','REJECTED')"),
        )

    if "browser_audit_steps" not in tables:
        op.create_table(
            "browser_audit_steps",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("session_id", sa.String(), nullable=False),
            sa.Column("actor", sa.String(), nullable=False),
            sa.Column("action", sa.String(), nullable=False),
            sa.Column("url", sa.String(), nullable=False),
            sa.Column("detail", sa.Text(), nullable=True),
            sa.Column("ts", sa.String(), nullable=False),
        )


def downgrade() -> None:
    """Drop post-baseline tables added by this revision."""
    for name in (
        "browser_audit_steps",
        "skill_proposals",
        "encrypted_secrets",
        "webauthn_credentials",
        "agent_tasks",
        "conversations",
    ):
        op.execute(f"DROP TABLE IF EXISTS {name};")
