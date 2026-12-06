"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-06
"""
from alembic import op
import sqlalchemy as sa


revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(32), unique=True, nullable=False),
        sa.Column("rank", sa.Integer, default=0),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String(64), unique=True, nullable=False),
        sa.Column("email", sa.String(128), nullable=True),
        sa.Column("full_name", sa.String(128), nullable=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean, default=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role_id", sa.Integer, sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
        sa.UniqueConstraint("user_id", "role_id", name="uq_user_role"),
    )

    op.create_table(
        "olts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(64), unique=True, nullable=False),
        sa.Column("site", sa.String(128)),
        sa.Column("vendor", sa.String(64), default="VSOL"),
        sa.Column("model", sa.String(64), default="Mini 1600D"),
        sa.Column("sw_version", sa.String(64)),
        sa.Column("ip", sa.String(64), nullable=False),
        sa.Column("snmp_community", sa.String(64), default="public"),
        sa.Column("snmp_version", sa.String(8), default="2c"),
        sa.Column("snmp_port", sa.Integer, default=161),
        sa.Column("snmp_user", sa.String(64)),
        sa.Column("snmp_auth_key", sa.String(255)),
        sa.Column("snmp_priv_key", sa.String(255)),
        sa.Column("telnet_port", sa.Integer, default=23),
        sa.Column("ssh_port", sa.Integer, default=22),
        sa.Column("management_user", sa.String(64)),
        sa.Column("management_password_enc", sa.String(512)),
        sa.Column("uplink_gbps", sa.Float, default=10.0),
        sa.Column("poll_enabled", sa.Boolean, default=True),
        sa.Column("last_polled_at", sa.DateTime(timezone=True)),
        sa.Column("last_status", sa.String(16)),
        sa.Column("last_error", sa.String(255)),
        sa.Column("extra", sa.JSON),
    )

    op.create_table(
        "olt_slots",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("olt_id", sa.Integer, sa.ForeignKey("olts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("index", sa.Integer, nullable=False),
        sa.Column("label", sa.String(64), nullable=False),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("state", sa.String(16), default="up"),
        sa.UniqueConstraint("olt_id", "index", name="uq_olt_slot_idx"),
    )

    op.create_table(
        "ports",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("olt_id", sa.Integer, sa.ForeignKey("olts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("slot_index", sa.Integer, nullable=False),
        sa.Column("idx", sa.Integer, nullable=False),
        sa.Column("label", sa.String(64), nullable=False),
        sa.Column("mode", sa.String(16), default="GPON"),
        sa.Column("state", sa.String(16), default="up"),
        sa.Column("admin_state", sa.String(16), default="up"),
        sa.Column("tx_dbm", sa.Float),
        sa.Column("rx_dbm", sa.Float),
        sa.Column("distance_km", sa.Float),
        sa.Column("util_pct", sa.Float, default=0.0),
        sa.Column("onu_count", sa.Integer, default=0),
        sa.Column("last_polled_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("olt_id", "slot_index", "idx", name="uq_port_olt_slot_idx"),
    )

    op.create_table(
        "port_thresholds",
        sa.Column("port_id", sa.Integer, sa.ForeignKey("ports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("rx_warn_dbm", sa.Float, default=-27.0),
        sa.Column("rx_fail_dbm", sa.Float, default=-30.0),
        sa.Column("tx_warn_dbm", sa.Float, default=3.5),
        sa.Column("onu_low_warn", sa.Integer, default=0),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
    )

    op.create_table(
        "onus",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("port_id", sa.Integer, sa.ForeignKey("ports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("onu_index", sa.Integer, nullable=False),
        sa.Column("serial", sa.String(64), nullable=False),
        sa.Column("name", sa.String(128)),
        sa.Column("description", sa.String(255)),
        sa.Column("vendor", sa.String(64)),
        sa.Column("model", sa.String(64)),
        sa.Column("sw_version", sa.String(64)),
        sa.Column("rx_dbm", sa.Float),
        sa.Column("status", sa.String(16), default="online"),
        sa.Column("up_mbps", sa.Float, default=0.0),
        sa.Column("down_mbps", sa.Float, default=0.0),
        sa.Column("last_polled_at", sa.DateTime(timezone=True)),
        sa.Column("online_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("port_id", "serial", name="uq_onu_port_serial"),
    )

    op.create_table(
        "alarms",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.Column("cleared_at", sa.DateTime(timezone=True)),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("state", sa.String(16), default="active"),
        sa.Column("type", sa.String(64), nullable=False),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("olt_id", sa.Integer, sa.ForeignKey("olts.id", ondelete="SET NULL")),
        sa.Column("olt_name", sa.String(64)),
        sa.Column("object_kind", sa.String(32)),
        sa.Column("object_ref", sa.String(128)),
        sa.Column("object_label", sa.String(255)),
        sa.Column("ack_by", sa.String(64)),
        sa.Column("clr_by", sa.String(64)),
        sa.Column("occurrences", sa.Integer, default=1),
    )
    op.create_index("ix_alarm_state_time", "alarms", ["state", "created_at"])
    op.create_index("ix_alarm_olt_state", "alarms", ["olt_id", "state"])
    op.create_index("ix_alarm_sev_state", "alarms", ["severity", "state"])

    op.create_table(
        "metric_samples",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("ts", sa.DateTime(timezone=True)),
        sa.Column("target_kind", sa.String(16), nullable=False),
        sa.Column("target_id", sa.Integer, nullable=False),
        sa.Column("metric", sa.String(32), nullable=False),
        sa.Column("value", sa.Float, nullable=False),
    )
    op.create_index("ix_metric_target_time", "metric_samples",
                     ["target_kind", "target_id", "metric", "ts"])

    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("ts", sa.DateTime(timezone=True)),
        sa.Column("actor", sa.String(64), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("target", sa.String(255)),
        sa.Column("details", sa.Text),
    )


def downgrade() -> None:
    for t in [
        "audit_log", "metric_samples", "alarms", "onus", "port_thresholds",
        "ports", "olt_slots", "olts", "user_roles", "users", "roles",
    ]:
        op.drop_table(t)
