import os
import uuid
from datetime import datetime

import pytest
from sqlalchemy import func, select

from backend import auth, billing
from backend.config import reset_settings
from backend.database import get_engine, init_db, reset_engine, session_scope
from backend.models import Base, MembershipGrant, User


pytestmark = pytest.mark.skipif(os.getenv("RUN_MYSQL_TESTS") != "1", reason="设置 RUN_MYSQL_TESTS=1 后运行 MySQL 集成测试")


@pytest.fixture(scope="module")
def mysql_db():
    test_database = os.getenv("MYSQL_TEST_DATABASE", "flashsave_test")
    if not test_database.endswith("_test"):
        pytest.skip("MYSQL_TEST_DATABASE 必须以 _test 结尾")
    os.environ["APP_ENV"] = "test"
    os.environ["MYSQL_TEST_DATABASE"] = test_database
    reset_settings()
    reset_engine()
    init_db()
    yield
    Base.metadata.drop_all(bind=get_engine())
    reset_engine()


def _new_user():
    username = f"u_{uuid.uuid4().hex[:10]}"
    slider = auth.create_slider("register", "127.0.0.1")
    user_id = auth.register_user(username, "password123", slider["challenge_id"], slider["target_x"], "127.0.0.1", 500)
    return user_id, username


def test_register_login_and_slider_replay(mysql_db):
    user_id, username = _new_user()
    token = auth.create_session(user_id)
    user = auth.get_user_by_token(token)
    assert user is not None and user.username == username

    slider = auth.create_slider("login", "127.0.0.1")
    assert auth.authenticate(username, "password123", slider["challenge_id"], slider["target_x"], "127.0.0.1", 500) == user_id
    with pytest.raises(auth.AuthError):
        auth.authenticate(username, "password123", slider["challenge_id"], slider["target_x"], "127.0.0.1", 500)


def test_order_idempotency_and_membership_grant(mysql_db):
    user_id, _ = _new_user()
    request_id = uuid.uuid4().hex
    first = billing.create_order(user_id, "monthly", request_id)
    second = billing.create_order(user_id, "monthly", request_id)
    assert first.id == second.id
    assert first.amount_cents == 990 and first.duration_days == 30

    with pytest.raises(billing.BillingError):
        billing.create_order(user_id, "yearly", uuid.uuid4().hex)

    billing.mark_paid(first.id, "TRADE_TEST_1", first.amount_cents, "NOTIFY_TEST_1")
    billing.mark_paid(first.id, "TRADE_TEST_1", first.amount_cents, "NOTIFY_TEST_1")
    status = billing.membership_status(user_id)
    assert status["active"] is True
    assert status["plan_id"] == "monthly"
    assert status["plan_name"] == "月度会员"
    with session_scope() as db:
        count = db.execute(select(func.count()).select_from(MembershipGrant).where(MembershipGrant.user_id == user_id)).scalar_one()
    assert count == 1

    renewal = billing.create_order(user_id, "yearly", uuid.uuid4().hex)
    billing.mark_paid(renewal.id, "TRADE_TEST_2", renewal.amount_cents, "NOTIFY_TEST_2")
    status = billing.membership_status(user_id)
    assert status["active"] is True
    assert status["plan_id"] == "yearly"
    assert status["plan_name"] == "年度会员"
    assert status["expires_at"] > first.payment_expires_at.isoformat() + "Z"


def test_free_quota_is_atomic(mysql_db):
    user_id, _ = _new_user()
    for _ in range(5):
        billing.consume_download_quota(user_id, "127.0.0.1")
    with pytest.raises(billing.BillingError):
        billing.consume_download_quota(user_id, "127.0.0.1")
    quota = billing.quota_status(user_id, "127.0.0.1")
    assert quota["remaining"] == 0 and quota["unlimited"] is False


def test_member_quota_is_unlimited(mysql_db):
    user_id, _ = _new_user()
    order = billing.create_order(user_id, "monthly", uuid.uuid4().hex)
    billing.mark_paid(order.id, "TRADE_TEST_3", order.amount_cents, "NOTIFY_TEST_3")
    for _ in range(7):
        billing.consume_download_quota(user_id, "127.0.0.1")
    assert billing.quota_status(user_id, "127.0.0.1")["unlimited"] is True


def test_verified_success_after_local_close_still_grants(mysql_db):
    user_id, _ = _new_user()
    order = billing.create_order(user_id, "monthly", uuid.uuid4().hex)
    billing.record_closed(order.id)
    billing.mark_paid(order.id, "TRADE_LATE_SUCCESS", order.amount_cents, "NOTIFY_LATE_SUCCESS")
    assert billing.membership_status(user_id)["active"] is True


def test_refund_revokes_grant(mysql_db):
    user_id, _ = _new_user()
    order = billing.create_order(user_id, "monthly", uuid.uuid4().hex)
    billing.mark_paid(order.id, "TRADE_REFUND", order.amount_cents, "NOTIFY_REFUND")
    billing.create_refund(order.id)
    billing.confirm_refund(order.id)
    assert billing.membership_status(user_id)["active"] is False
    assert billing.get_order(order.id).status == "refunded"


def test_login_failures_are_rate_limited(mysql_db):
    _, username = _new_user()
    ip = "10.20.30.40"
    for _ in range(5):
        slider = auth.create_slider("login", ip)
        with pytest.raises(auth.AuthError):
            auth.authenticate(username, "wrong-password", slider["challenge_id"], slider["target_x"], ip, 500)
    slider = auth.create_slider("login", ip)
    with pytest.raises(auth.AuthError) as exc:
        auth.authenticate(username, "wrong-password", slider["challenge_id"], slider["target_x"], ip, 500)
    assert exc.value.status_code == 429
