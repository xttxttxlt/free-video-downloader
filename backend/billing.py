import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert

from .config import get_settings
from .database import session_scope
from .models import DownloadQuota, MembershipGrant, Order, PaymentEvent, Refund, User


class BillingError(Exception):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def get_plan(plan_id):
    for plan in get_settings().plans:
        if plan["id"] == plan_id:
            return plan
    raise BillingError("套餐不存在", 404)


def _new_out_trade_no():
    return f"FS{datetime.utcnow():%Y%m%d%H%M%S}{uuid.uuid4().hex[:20]}"


def create_order(user_id, plan_id, request_id):
    plan = get_plan(plan_id)
    request_id = (request_id or "").strip()
    if not 1 <= len(request_id) <= 64:
        raise BillingError("订单请求标识不对")
    with session_scope() as db:
        existing = db.execute(
            select(Order).where(Order.user_id == user_id, Order.request_id == request_id)
        ).scalar_one_or_none()
        if existing:
            return existing
        db.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one()
        pending = db.execute(
            select(Order).where(Order.user_id == user_id, Order.status == "pending").with_for_update()
        ).scalar_one_or_none()
        if pending:
            if pending.plan_id == plan_id:
                return pending
            raise BillingError("你还有待支付订单，请先完成或取消后再购买其他套餐", 409)
        order = Order(
            id=uuid.uuid4().hex,
            out_trade_no=_new_out_trade_no(),
            user_id=user_id,
            plan_id=plan["id"],
            title=f"闪存视频 {plan['name']}",
            amount_cents=plan["price_cents"],
            duration_days=plan["duration_days"],
            status="pending",
            request_id=request_id,
            pending_user_id=user_id,
            payment_expires_at=datetime.utcnow() + timedelta(minutes=15),
        )
        db.add(order)
        db.flush()
        return order


def get_order(order_id, user_id=None):
    with session_scope() as db:
        order = db.get(Order, order_id)
        if order is None or (user_id is not None and order.user_id != user_id):
            raise BillingError("订单不存在", 404)
        return order


def get_order_by_out_trade_no(out_trade_no):
    with session_scope() as db:
        order = db.execute(select(Order).where(Order.out_trade_no == out_trade_no)).scalar_one_or_none()
        if order is None:
            raise BillingError("订单不存在", 404)
        return order


def order_public(order):
    return {
        "id": order.id,
        "out_trade_no": order.out_trade_no,
        "plan_id": order.plan_id,
        "title": order.title,
        "amount_cents": order.amount_cents,
        "duration_days": order.duration_days,
        "status": order.status,
        "provider_status": order.provider_status,
        "paid_at": order.paid_at.isoformat() + "Z" if order.paid_at else None,
        "payment_expires_at": order.payment_expires_at.isoformat() + "Z",
        "created_at": order.created_at.isoformat() + "Z",
    }


def _active_grant_end(db, user_id):
    return db.execute(
        select(func.max(MembershipGrant.ends_at)).where(
            MembershipGrant.user_id == user_id,
            MembershipGrant.revoked_at.is_(None),
        )
    ).scalar()


def mark_paid(order_id, trade_no, amount_cents, notify_id, event_type="notify"):
    with session_scope() as db:
        order = db.execute(select(Order).where(Order.id == order_id)).scalar_one_or_none()
        if order is None:
            raise BillingError("订单不存在", 404)
        db.execute(select(User.id).where(User.id == order.user_id).with_for_update()).scalar_one()
        order = db.execute(select(Order).where(Order.id == order_id).with_for_update()).scalar_one()
        if order.amount_cents != amount_cents:
            raise BillingError("支付金额与订单不一致", 400)
        if order.provider_trade_no and order.provider_trade_no != trade_no:
            raise BillingError("订单对应了多笔支付宝交易，请人工核查", 409)
        if db.get(PaymentEvent, notify_id):
            return order
        if order.status in {"paid", "refund_pending", "refunded"}:
            if order.provider_trade_no in {None, trade_no}:
                return order
            raise BillingError("订单支付状态异常，请人工核查", 409)
        now = datetime.utcnow()
        db.add(PaymentEvent(
            notify_id=notify_id,
            out_trade_no=order.out_trade_no,
            trade_no=trade_no,
            event_type=event_type,
            trade_status="TRADE_SUCCESS",
            amount_cents=amount_cents,
            processed_at=now,
        ))
        current_end = _active_grant_end(db, order.user_id)
        starts_at = max(now, current_end) if current_end else now
        db.add(MembershipGrant(
            order_id=order.id,
            user_id=order.user_id,
            starts_at=starts_at,
            ends_at=starts_at + timedelta(days=order.duration_days),
            duration_days=order.duration_days,
            created_at=now,
        ))
        order.status = "paid"
        order.provider_trade_no = trade_no
        order.provider_status = "TRADE_SUCCESS"
        order.paid_at = now
        order.pending_user_id = None
        order.updated_at = now
        db.flush()
        return order


def record_closed(order_id, trade_no=None):
    with session_scope() as db:
        order = db.execute(select(Order).where(Order.id == order_id).with_for_update()).scalar_one_or_none()
        if order is None:
            raise BillingError("订单不存在", 404)
        if order.status == "pending":
            order.status = "closed"
            order.provider_status = "TRADE_CLOSED"
            order.provider_trade_no = trade_no
            order.pending_user_id = None
            order.updated_at = datetime.utcnow()
        return order


def membership_status(user_id):
    with session_scope() as db:
        row = db.execute(
            select(MembershipGrant.ends_at, Order.plan_id)
            .join(Order, Order.id == MembershipGrant.order_id)
            .where(
                MembershipGrant.user_id == user_id,
                MembershipGrant.revoked_at.is_(None),
            )
            .order_by(MembershipGrant.ends_at.desc())
            .limit(1)
        ).first()
        now = datetime.utcnow()
        end = row[0] if row else None
        plan_id = row[1] if row else None
        active = bool(end and end > now)
        plan_name = {"monthly": "月度会员", "yearly": "年度会员"}.get(plan_id, "会员")
        return {
            "active": active,
            "expires_at": end.isoformat() + "Z" if end else None,
            "plan_id": plan_id,
            "plan_name": plan_name if active else None,
            "unlimited_downloads": active,
        }


def quota_status(user_id, ip):
    if user_id is not None:
        member = membership_status(user_id)
        if member["active"]:
            return {"remaining": None, "limit": None, "unlimited": True, "membership": member}
        principal_type, principal_id = "user", str(user_id)
    else:
        principal_type, principal_id = "anonymous_ip", ip
    today = date.today()
    with session_scope() as db:
        row = db.execute(
            select(DownloadQuota).where(
                DownloadQuota.principal_type == principal_type,
                DownloadQuota.principal_id == principal_id,
                DownloadQuota.quota_date == today,
            )
        ).scalar_one_or_none()
        used = row.used_count if row else 0
        return {
            "remaining": max(0, get_settings().free_daily_limit - used),
            "limit": get_settings().free_daily_limit,
            "unlimited": False,
        }


def consume_download_quota(user_id, ip):
    if user_id is not None and membership_status(user_id)["active"]:
        return
    principal_type = "user" if user_id is not None else "anonymous_ip"
    principal_id = str(user_id) if user_id is not None else ip
    today = date.today()
    with session_scope() as db:
        db.execute(
            mysql_insert(DownloadQuota).values(
                principal_type=principal_type,
                principal_id=principal_id,
                quota_date=today,
                used_count=1,
            ).on_duplicate_key_update(used_count=DownloadQuota.used_count + 1)
        )
        used = db.execute(
            select(DownloadQuota.used_count).where(
                DownloadQuota.principal_type == principal_type,
                DownloadQuota.principal_id == principal_id,
                DownloadQuota.quota_date == today,
            )
        ).scalar_one()
        if used > get_settings().free_daily_limit:
            raise BillingError("今天的免费次数用完啦，明天再来，或开通会员畅享下载", 429)


def create_refund(order_id):
    with session_scope() as db:
        order = db.execute(select(Order).where(Order.id == order_id).with_for_update()).scalar_one_or_none()
        if order is None:
            raise BillingError("订单不存在", 404)
        if order.status not in {"paid", "refund_pending"}:
            raise BillingError("只有已支付订单才能退款", 409)
        existing = db.execute(select(Refund).where(Refund.order_id == order_id)).scalar_one_or_none()
        if existing:
            return existing
        refund = Refund(
            order_id=order.id,
            out_request_no=f"RF{datetime.utcnow():%Y%m%d%H%M%S}{uuid.uuid4().hex[:16]}",
            amount_cents=order.amount_cents,
            status="pending",
        )
        db.add(refund)
        order.status = "refund_pending"
        db.flush()
        return refund


def _recompute_grants(db, user_id):
    grants = db.execute(
        select(MembershipGrant).where(MembershipGrant.user_id == user_id).order_by(MembershipGrant.created_at)
    ).scalars().all()
    previous_end = None
    for grant in grants:
        if grant.revoked_at is not None:
            continue
        starts_at = max(grant.created_at, previous_end) if previous_end else grant.created_at
        grant.starts_at = starts_at
        grant.ends_at = starts_at + timedelta(days=grant.duration_days)
        previous_end = grant.ends_at


def confirm_refund(order_id):
    with session_scope() as db:
        refund = db.execute(select(Refund).where(Refund.order_id == order_id).with_for_update()).scalar_one_or_none()
        if refund is None:
            raise BillingError("退款记录不存在", 404)
        if refund.status == "refunded":
            return refund
        order = db.get(Order, order_id)
        grant = db.execute(
            select(MembershipGrant).where(MembershipGrant.order_id == order_id).with_for_update()
        ).scalar_one_or_none()
        if grant and grant.revoked_at is None:
            grant.revoked_at = datetime.utcnow()
        _recompute_grants(db, order.user_id)
        refund.status = "refunded"
        refund.confirmed_at = datetime.utcnow()
        order.status = "refunded"
        order.updated_at = datetime.utcnow()
        return refund


def pending_orders():
    with session_scope() as db:
        return db.execute(select(Order).where(Order.status == "pending")).scalars().all()
