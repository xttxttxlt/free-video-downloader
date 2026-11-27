import html
import json
import re
from decimal import Decimal, InvalidOperation

from sqlalchemy import select

from . import billing
from .config import get_settings
from .database import session_scope
from .models import Refund


class PaymentError(Exception):
    pass


def amount_to_cents(value):
    text = str(value or "").strip()
    if not re.fullmatch(r"\d+(?:\.\d{1,2})?", text):
        raise PaymentError("支付金额格式不正确")
    try:
        return int((Decimal(text) * 100).quantize(Decimal("1")))
    except InvalidOperation as exc:
        raise PaymentError("支付金额格式不正确") from exc


def cents_to_amount(cents):
    return f"{Decimal(cents) / 100:.2f}"


class MockProvider:
    name = "mock"

    def create_page_form(self, order, csrf_token):
        safe_title = html.escape(order.title)
        safe_amount = html.escape(cents_to_amount(order.amount_cents))
        safe_order = html.escape(order.id)
        safe_csrf = html.escape(csrf_token)
        return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>模拟收银台</title>
<style>body{{font-family:system-ui,sans-serif;background:#f8fafc;margin:0;padding:60px 20px;color:#0f172a}}.card{{max-width:460px;margin:auto;background:#fff;border:1px solid #e2e8f0;border-radius:20px;padding:32px;box-shadow:0 16px 44px #1777ff16}}h1{{font-size:22px;margin:0 0 8px}}.muted{{color:#64748b;font-size:14px}}.amount{{font-size:38px;font-weight:800;margin:24px 0}}form{{display:inline-block;margin:12px 8px 0 0}}button{{border:0;border-radius:999px;padding:12px 24px;font-size:15px;font-weight:600;cursor:pointer}}p{{font-size:13px;color:#64748b;margin-top:24px}}</style></head>
<body><div class="card"><h1>{safe_title}</h1><div class="muted">本地模拟支付，不涉及真实资金</div><div class="amount">¥{safe_amount}</div>
<form method="post" action="/api/payment/mock/confirm"><input type="hidden" name="order_id" value="{safe_order}"><input type="hidden" name="_csrf" value="{safe_csrf}"><button name="action" value="success" style="background:#1777ff;color:#fff">模拟支付成功</button></form>
<form method="post" action="/api/payment/mock/confirm"><input type="hidden" name="order_id" value="{safe_order}"><input type="hidden" name="_csrf" value="{safe_csrf}"><button name="action" value="cancel" style="background:#fff;border:1px solid #e2e8f0">取消支付</button></form>
<p>订单号：{html.escape(order.out_trade_no)}</p></div></body></html>"""

    def query(self, order):
        return {
            "out_trade_no": order.out_trade_no,
            "trade_no": order.provider_trade_no,
            "trade_status": order.provider_status or "WAIT_BUYER_PAY",
            "total_amount": cents_to_amount(order.amount_cents),
        }

    def close(self, order):
        billing.record_closed(order.id, order.provider_trade_no)
        return {"out_trade_no": order.out_trade_no, "trade_status": "TRADE_CLOSED"}

    def refund(self, order, refund):
        billing.confirm_refund(order.id)
        return {"out_trade_no": order.out_trade_no, "fund_change": "Y", "refund_fee": cents_to_amount(refund.amount_cents)}

    def query_refund(self, order, refund):
        return {"out_trade_no": order.out_trade_no, "refund_status": "REFUND_SUCCESS"}

    def verify_notify(self, params):
        return params.get("sign") == "mock-signature"


class AlipayProvider:
    name = "alipay"

    def _client(self):
        from alipay.aop.api.AlipayClientConfig import AlipayClientConfig
        from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient

        settings = get_settings()
        config = AlipayClientConfig()
        config.server_url = settings.alipay_gateway
        config.app_id = settings.alipay_app_id
        config.app_private_key = settings.alipay_app_private_key
        config.alipay_public_key = settings.alipay_public_key
        config.charset = "utf-8"
        config.sign_type = "RSA2"
        return DefaultAlipayClient(alipay_client_config=config)

    @staticmethod
    def _response(raw, method):
        data = json.loads(raw)
        key = method.replace(".", "_") + "_response"
        return data.get(key, {})

    def create_page_form(self, order, csrf_token):
        from alipay.aop.api.request.AlipayTradePagePayRequest import AlipayTradePagePayRequest
        from alipay.aop.api.domain.AlipayTradePagePayModel import AlipayTradePagePayModel

        settings = get_settings()
        request = AlipayTradePagePayRequest()
        if settings.payment_notify_url:
            request.notify_url = settings.payment_notify_url
        request.return_url = settings.payment_return_url
        model = AlipayTradePagePayModel()
        model.out_trade_no = order.out_trade_no
        model.total_amount = cents_to_amount(order.amount_cents)
        model.subject = order.title
        model.product_code = "FAST_INSTANT_TRADE_PAY"
        request.biz_model = model
        return self._client().page_execute(request)

    def query(self, order):
        from alipay.aop.api.request.AlipayTradeQueryRequest import AlipayTradeQueryRequest
        from alipay.aop.api.domain.AlipayTradeQueryModel import AlipayTradeQueryModel

        request = AlipayTradeQueryRequest()
        model = AlipayTradeQueryModel()
        model.out_trade_no = order.out_trade_no
        request.biz_model = model
        raw = self._client().execute(request)
        return self._response(raw, "alipay.trade.query")

    def close(self, order):
        from alipay.aop.api.request.AlipayTradeCloseRequest import AlipayTradeCloseRequest
        from alipay.aop.api.domain.AlipayTradeCloseModel import AlipayTradeCloseModel

        request = AlipayTradeCloseRequest()
        model = AlipayTradeCloseModel()
        model.out_trade_no = order.out_trade_no
        request.biz_model = model
        raw = self._client().execute(request)
        return self._response(raw, "alipay.trade.close")

    def refund(self, order, refund):
        from alipay.aop.api.request.AlipayTradeRefundRequest import AlipayTradeRefundRequest
        from alipay.aop.api.domain.AlipayTradeRefundModel import AlipayTradeRefundModel

        request = AlipayTradeRefundRequest()
        model = AlipayTradeRefundModel()
        model.out_trade_no = order.out_trade_no
        model.trade_no = order.provider_trade_no
        model.refund_amount = cents_to_amount(refund.amount_cents)
        model.refund_reason = "会员订单退款"
        model.out_request_no = refund.out_request_no
        request.biz_model = model
        raw = self._client().execute(request)
        return self._response(raw, "alipay.trade.refund")

    def query_refund(self, order, refund):
        from alipay.aop.api.request.AlipayTradeFastpayRefundQueryRequest import AlipayTradeFastpayRefundQueryRequest
        from alipay.aop.api.domain.AlipayTradeFastpayRefundQueryModel import AlipayTradeFastpayRefundQueryModel

        request = AlipayTradeFastpayRefundQueryRequest()
        model = AlipayTradeFastpayRefundQueryModel()
        model.out_trade_no = order.out_trade_no
        model.trade_no = order.provider_trade_no
        model.out_request_no = refund.out_request_no
        request.biz_model = model
        raw = self._client().execute(request)
        return self._response(raw, "alipay.trade.fastpay.refund.query")

    def verify_notify(self, params):
        import base64

        import rsa
        from alipay.aop.api.util.SignatureUtils import fill_public_key_marker, get_sign_content

        settings = get_settings()
        sign = params.get("sign")
        if not sign:
            return False
        signed_params = {key: value for key, value in params.items() if key not in {"sign", "sign_type"}}
        message = get_sign_content(signed_params).encode("utf-8")
        public_key = rsa.PublicKey.load_pkcs1_openssl_pem(fill_public_key_marker(settings.alipay_public_key))
        try:
            rsa.verify(message, base64.b64decode(sign), public_key, "SHA-256")
            return True
        except (ValueError, rsa.VerificationError):
            return False


def get_provider():
    settings = get_settings()
    if settings.payment_provider == "mock":
        return MockProvider()
    return AlipayProvider()


def _validate_trade_result(order, result):
    if result.get("code") not in {None, "10000"}:
        raise PaymentError(f"支付宝接口返回错误：{result.get('sub_code') or result.get('code')}")
    if result.get("out_trade_no") != order.out_trade_no:
        raise PaymentError("支付宝返回的订单号不匹配")
    if amount_to_cents(result.get("total_amount")) != order.amount_cents:
        raise PaymentError("支付宝返回的金额不匹配")


def query_and_update(order_id):
    order = billing.get_order(order_id)
    result = get_provider().query(order)
    _validate_trade_result(order, result)
    status = result.get("trade_status")
    if status in {"TRADE_SUCCESS", "TRADE_FINISHED"}:
        trade_no = result.get("trade_no")
        if not trade_no:
            raise PaymentError("支付宝未返回交易号")
        billing.mark_paid(
            order.id,
            trade_no,
            order.amount_cents,
            f"query:{order.out_trade_no}:{trade_no}",
            event_type="query",
        )
    elif status == "TRADE_CLOSED":
        billing.record_closed(order.id, result.get("trade_no"))
    return billing.get_order(order.id)


def close_and_update(order_id):
    order = billing.get_order(order_id)
    result = get_provider().close(order)
    if result.get("code") not in {None, "10000"}:
        raise PaymentError(f"关单失败：{result.get('sub_code') or result.get('code')}")
    billing.record_closed(order.id, result.get("trade_no") or order.provider_trade_no)
    return billing.get_order(order.id)


def refund_and_update(order_id):
    order = billing.get_order(order_id)
    refund = billing.create_refund(order_id)
    provider = get_provider()
    result = provider.refund(order, refund)
    if result.get("code") not in {None, "10000"}:
        raise PaymentError(f"退款失败：{result.get('sub_code') or result.get('code')}")
    if result.get("fund_change") == "Y":
        billing.confirm_refund(order_id)
    return refund


def query_refund_and_update(order_id):
    order = billing.get_order(order_id)
    with session_scope() as db:
        refund = db.execute(
            select(Refund).where(Refund.order_id == order_id)
        ).scalar_one_or_none()
    if refund is None:
        raise PaymentError("退款记录不存在")
    result = get_provider().query_refund(order, refund)
    if result.get("refund_status") == "REFUND_SUCCESS":
        billing.confirm_refund(order_id)
    return refund


def handle_notify(params):
    settings = get_settings()
    provider = get_provider()
    if not provider.verify_notify(params):
        raise PaymentError("异步通知验签失败")
    if params.get("app_id") != settings.alipay_app_id and provider.name == "alipay":
        raise PaymentError("异步通知应用不匹配")
    notify_id = params.get("notify_id")
    out_trade_no = params.get("out_trade_no")
    trade_no = params.get("trade_no")
    if not notify_id or not out_trade_no:
        raise PaymentError("异步通知缺少必要字段")
    order = billing.get_order_by_out_trade_no(out_trade_no)
    if amount_to_cents(params.get("total_amount")) != order.amount_cents:
        raise PaymentError("异步通知金额不匹配")
    if settings.alipay_seller_id and params.get("seller_id") != settings.alipay_seller_id:
        raise PaymentError("异步通知收款方不匹配")
    status = params.get("trade_status")
    is_refund_event = any(params.get(key) for key in ("out_biz_no", "gmt_refund", "refund_fee"))
    if status in {"TRADE_SUCCESS", "TRADE_FINISHED"} and not is_refund_event:
        if not trade_no:
            raise PaymentError("异步通知缺少交易号")
        billing.mark_paid(order.id, trade_no, order.amount_cents, notify_id)
    elif status == "TRADE_CLOSED":
        billing.record_closed(order.id, trade_no)
