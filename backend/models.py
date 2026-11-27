from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base


Base = declarative_base()


def utcnow():
    return datetime.utcnow()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(20), nullable=False, unique=True)
    username_key = Column(String(20), nullable=False, unique=True)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    token_hash = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class SliderChallenge(Base):
    __tablename__ = "slider_challenges"

    id = Column(String(36), primary_key=True)
    purpose = Column(String(16), nullable=False)
    target_x = Column(Integer, nullable=False)
    ip_hash = Column(String(64), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    consumed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class AuthAttempt(Base):
    __tablename__ = "auth_attempts"

    scope_key = Column(String(128), primary_key=True)
    window_start = Column(DateTime, nullable=False, default=utcnow)
    failure_count = Column(Integer, nullable=False, default=0)
    blocked_until = Column(DateTime, nullable=True)


class Order(Base):
    __tablename__ = "orders"

    id = Column(String(36), primary_key=True)
    out_trade_no = Column(String(64), nullable=False, unique=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    plan_id = Column(String(16), nullable=False)
    title = Column(String(128), nullable=False)
    amount_cents = Column(Integer, nullable=False)
    duration_days = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    request_id = Column(String(64), nullable=False)
    pending_user_id = Column(Integer, nullable=True, unique=True)
    provider_trade_no = Column(String(64), nullable=True, unique=True)
    provider_status = Column(String(32), nullable=True)
    payment_expires_at = Column(DateTime, nullable=False)
    paid_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint("user_id", "request_id", name="uq_order_user_request"),
        Index("idx_order_user_status", "user_id", "status"),
    )


class PaymentEvent(Base):
    __tablename__ = "payment_events"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    notify_id = Column(String(160), nullable=False, unique=True)
    out_trade_no = Column(String(64), nullable=False)
    trade_no = Column(String(64), nullable=False)
    event_type = Column(String(32), nullable=False)
    trade_status = Column(String(32), nullable=False)
    amount_cents = Column(Integer, nullable=False)
    processed_at = Column(DateTime, nullable=False, default=utcnow)


class MembershipGrant(Base):
    __tablename__ = "membership_grants"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    order_id = Column(String(36), ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, unique=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    starts_at = Column(DateTime, nullable=False)
    ends_at = Column(DateTime, nullable=False)
    duration_days = Column(Integer, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    __table_args__ = (Index("idx_grant_user_active", "user_id", "revoked_at", "ends_at"),)


class Refund(Base):
    __tablename__ = "refunds"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    order_id = Column(String(36), ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False)
    out_request_no = Column(String(64), nullable=False, unique=True)
    amount_cents = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    provider_refund_fee = Column(String(32), nullable=True)
    requested_at = Column(DateTime, nullable=False, default=utcnow)
    confirmed_at = Column(DateTime, nullable=True)
    last_error = Column(Text, nullable=True)


class DownloadQuota(Base):
    __tablename__ = "download_quota"

    principal_type = Column(String(16), primary_key=True)
    principal_id = Column(String(64), primary_key=True)
    quota_date = Column(Date, primary_key=True)
    used_count = Column(Integer, nullable=False, default=0)
