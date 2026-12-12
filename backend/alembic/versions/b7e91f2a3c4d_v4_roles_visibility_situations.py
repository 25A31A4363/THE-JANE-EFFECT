"""v4_roles_visibility_situations

Revision ID: b7e91f2a3c4d
Revises: 496adfeee8c8
Create Date: 2026-12-11 12:15:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "b7e91f2a3c4d"
down_revision = "496adfeee8c8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("value", sa.String(length=255), nullable=False),
        sa.Column("updated_by", sa.String(length=80), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )

    op.create_table(
        "user_invitations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("full_name", sa.String(length=160), nullable=True),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("case_id", sa.String(length=36), nullable=True),
        sa.Column("created_by", sa.String(length=80), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_by", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_invitations_token_hash", "user_invitations", ["token_hash"], unique=True)

    op.create_table(
        "investigator_submissions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("case_id", sa.String(length=36), nullable=False),
        sa.Column("author_id", sa.String(length=36), nullable=True),
        sa.Column("author_username", sa.String(length=80), nullable=False),
        sa.Column("submission_type", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("event_date_raw", sa.String(length=64), nullable=True),
        sa.Column("event_time_raw", sa.String(length=64), nullable=True),
        sa.Column("source_reference", sa.Text(), nullable=True),
        sa.Column("linked_document_id", sa.String(length=36), nullable=True),
        sa.Column("epistemic_status", sa.String(length=48), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("visibility", sa.String(length=32), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("revision_history", sa.JSON(), nullable=False),
        sa.Column("analysis_result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["linked_document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_investigator_submissions_case_id", "investigator_submissions", ["case_id"], unique=False)
    op.create_index("ix_investigator_submissions_visibility", "investigator_submissions", ["visibility"], unique=False)

    op.create_table(
        "record_revisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("case_id", sa.String(length=36), nullable=False),
        sa.Column("target_type", sa.String(length=48), nullable=False),
        sa.Column("target_id", sa.String(length=64), nullable=False),
        sa.Column("previous_data", sa.JSON(), nullable=False),
        sa.Column("new_data", sa.JSON(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("revised_by", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_record_revisions_case_id", "record_revisions", ["case_id"], unique=False)
    op.create_index("ix_record_revisions_target_id", "record_revisions", ["target_id"], unique=False)

    op.add_column("users", sa.Column("requested_role", sa.String(length=32), nullable=True))
    op.add_column("users", sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="approved"))
    op.add_column("users", sa.Column("approved_by", sa.String(length=80), nullable=True))
    op.add_column("users", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("cases", sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("cases", sa.Column("public_summary", sa.Text(), nullable=False, server_default=""))
    op.add_column("cases", sa.Column("max_investigators", sa.Integer(), nullable=True))

    op.add_column("case_memberships", sa.Column("can_view_restricted", sa.Boolean(), nullable=False, server_default=sa.false()))

    op.add_column("documents", sa.Column("visibility", sa.String(length=32), nullable=False, server_default="investigator_only"))
    op.add_column("documents", sa.Column("redacted_file_path", sa.Text(), nullable=True))

    op.add_column("entities", sa.Column("visibility", sa.String(length=32), nullable=False, server_default="investigator_only"))
    op.add_column("evidence_items", sa.Column("visibility", sa.String(length=32), nullable=False, server_default="investigator_only"))
    op.add_column("events", sa.Column("event_category", sa.String(length=48), nullable=False, server_default="investigation_date"))
    op.add_column("events", sa.Column("event_time_raw", sa.String(length=64), nullable=True))
    op.add_column("events", sa.Column("visibility", sa.String(length=32), nullable=False, server_default="investigator_only"))
    op.add_column("relationships", sa.Column("visibility", sa.String(length=32), nullable=False, server_default="investigator_only"))
    op.add_column("contradictions", sa.Column("visibility", sa.String(length=32), nullable=False, server_default="investigator_only"))
    op.add_column("missing_information", sa.Column("gap_category", sa.String(length=32), nullable=False, server_default="documented_gap"))
    op.add_column("missing_information", sa.Column("visibility", sa.String(length=32), nullable=False, server_default="investigator_only"))
    op.add_column("investigator_notes", sa.Column("visibility", sa.String(length=32), nullable=False, server_default="investigator_only"))


def downgrade() -> None:
    op.drop_column("investigator_notes", "visibility")
    op.drop_column("missing_information", "visibility")
    op.drop_column("missing_information", "gap_category")
    op.drop_column("contradictions", "visibility")
    op.drop_column("relationships", "visibility")
    op.drop_column("events", "visibility")
    op.drop_column("events", "event_time_raw")
    op.drop_column("events", "event_category")
    op.drop_column("evidence_items", "visibility")
    op.drop_column("entities", "visibility")
    op.drop_column("documents", "redacted_file_path")
    op.drop_column("documents", "visibility")
    op.drop_column("case_memberships", "can_view_restricted")
    op.drop_column("cases", "max_investigators")
    op.drop_column("cases", "public_summary")
    op.drop_column("cases", "is_public")
    op.drop_column("users", "approved_at")
    op.drop_column("users", "approved_by")
    op.drop_column("users", "approval_status")
    op.drop_column("users", "requested_role")
    op.drop_table("record_revisions")
    op.drop_table("investigator_submissions")
    op.drop_table("user_invitations")
    op.drop_table("system_settings")
