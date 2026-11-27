import logging
import secrets
import threading
import time
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import auth, billing, downloader as dl, payments, summarizer as sm
from .config import get_settings
from .database import init_db


app = FastAPI(title="FlashSave")
SESSION_COOKIE = "flashsave_session"
CSRF_COOKIE = "flashsave_csrf"


class ParseReq(BaseModel):
    url: str


class DownloadReq(BaseModel):
    url: str
    choice: str = "best"
    title: str | None = None
    subtitle: str | None = None


class SummarizeReq(BaseModel):
    url: str


class ChatReq(BaseModel):
    question: str


class RegisterReq(BaseModel):
    username: str
    password: str
    slider_id: str
    slider_x: float
    elapsed_ms: int | None = None


class LoginReq(BaseModel):
    username: str
    password: str
    slider_id: str
    slider_x: float
    elapsed_ms: int | None = None


class CreateOrderReq(BaseModel):
    plan_id: str
    request_id: str


def _ip(request: Request):
    return request.client.host if request.client else "unknown"


def _current_user(request: Request):
    return auth.get_user_by_token(request.cookies.get(SESSION_COOKIE))


def _require_user(request: Request):
    user = _current_user(request)
    if user is None:
        raise HTTPException(401, "请先登录")
    return user


def _check_csrf(request: Request, form_token=None):
    cookie_token = request.cookies.get(CSRF_COOKIE)
    header_token = request.headers.get("X-CSRF-Token")
    token = header_token or form_token
    if not cookie_token or not token or cookie_token != token:
        raise HTTPException(403, "页面状态已失效，请刷新重试")


def _set_auth_cookies(response, token):
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=7 * 24 * 3600,
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        secrets.token_urlsafe(32),
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=7 * 24 * 3600,
        path="/",
    )


def _clear_auth_cookies(response):
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def _billing_error(exc):
    return HTTPException(exc.status_code, exc.message)


@app.get("/api/auth/slider")
def api_slider(request: Request, purpose: str = "login"):
    try:
        return auth.create_slider(purpose, _ip(request))
    except auth.AuthError as exc:
        raise HTTPException(exc.status_code, exc.message)


@app.post("/api/auth/register")
def api_register(body: RegisterReq, request: Request):
    try:
        user_id = auth.register_user(
            body.username,
            body.password,
            body.slider_id,
            body.slider_x,
            _ip(request),
            body.elapsed_ms,
        )
    except auth.AuthError as exc:
        raise HTTPException(exc.status_code, exc.message)
    response = PlainTextResponse("ok")
    _set_auth_cookies(response, auth.create_session(user_id))
    return response


@app.post("/api/auth/login")
def api_login(body: LoginReq, request: Request):
    try:
        user_id = auth.authenticate(
            body.username,
            body.password,
            body.slider_id,
            body.slider_x,
            _ip(request),
            body.elapsed_ms,
        )
    except auth.AuthError as exc:
        raise HTTPException(exc.status_code, exc.message)
    response = PlainTextResponse("ok")
    _set_auth_cookies(response, auth.create_session(user_id))
    return response


@app.post("/api/auth/logout")
def api_logout(request: Request):
    _check_csrf(request)
    auth.revoke_session(request.cookies.get(SESSION_COOKIE))
    response = PlainTextResponse("ok")
    _clear_auth_cookies(response)
    return response


@app.get("/api/auth/me")
def api_me(request: Request):
    user = _current_user(request)
    if user is None:
        return {"authenticated": False, "user": None, "membership": None}
    return {
        "authenticated": True,
        "user": auth.public_user(user),
        "membership": billing.membership_status(user.id),
    }


@app.get("/api/membership/plans")
def api_plans():
    return {"plans": get_settings().plans}


@app.get("/api/membership/status")
def api_membership(request: Request):
    user = _require_user(request)
    return billing.membership_status(user.id)


@app.post("/api/payment/orders")
def api_create_order(body: CreateOrderReq, request: Request):
    settings = get_settings()
    if not settings.payments_enabled:
        raise HTTPException(503, "支付暂未开放")
    user = _require_user(request)
    _check_csrf(request)
    try:
        order = billing.create_order(user.id, body.plan_id, body.request_id)
    except billing.BillingError as exc:
        raise _billing_error(exc)
    return {
        **billing.order_public(order),
        "pay_url": f"/api/payment/orders/{order.id}/redirect",
    }


@app.get("/api/payment/orders/{order_id}")
def api_order_status(order_id: str, request: Request):
    user = _require_user(request)
    try:
        order = billing.get_order(order_id, user.id)
        if (
            order.status == "pending"
            and get_settings().payment_provider == "alipay"
            and (time.time() - order.updated_at.timestamp()) > 5
        ):
            payments.query_and_update(order.id)
            order = billing.get_order(order.id, user.id)
        return billing.order_public(order)
    except billing.BillingError as exc:
        raise _billing_error(exc)
    except payments.PaymentError as exc:
        raise HTTPException(502, str(exc))


@app.get("/api/payment/orders/{order_id}/redirect")
def api_payment_redirect(order_id: str, request: Request):
    if not get_settings().payments_enabled:
        raise HTTPException(503, "支付暂未开放")
    user = _require_user(request)
    try:
        order = billing.get_order(order_id, user.id)
    except billing.BillingError as exc:
        raise _billing_error(exc)
    if order.status == "paid":
        return RedirectResponse("/?payment_order=" + order.id + "#pricing", status_code=303)
    if order.status != "pending":
        raise HTTPException(409, "订单当前状态不能支付")
    try:
        form_html = payments.get_provider().create_page_form(order, request.cookies.get(CSRF_COOKIE, ""))
    except payments.PaymentError as exc:
        raise HTTPException(502, str(exc))
    return HTMLResponse(
        form_html,
        headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'self' https://openapi.alipay.com https://openapi-sandbox.dl.alipaydev.com; base-uri 'none'; frame-ancestors 'none'",
            "Cache-Control": "no-store",
        },
    )


@app.post("/api/payment/orders/{order_id}/cancel")
def api_cancel_order(order_id: str, request: Request):
    user = _require_user(request)
    _check_csrf(request)
    try:
        billing.get_order(order_id, user.id)
        payments.close_and_update(order_id)
        return {"ok": True}
    except billing.BillingError as exc:
        raise _billing_error(exc)
    except payments.PaymentError as exc:
        raise HTTPException(502, str(exc))


@app.post("/api/payment/mock/confirm")
async def api_mock_confirm(request: Request):
    if get_settings().is_production or get_settings().payment_provider != "mock":
        raise HTTPException(404, "模拟支付未开放")
    user = _require_user(request)
    form = await request.form()
    _check_csrf(request, form.get("_csrf"))
    order_id = str(form.get("order_id") or "")
    action = str(form.get("action") or "")
    try:
        order = billing.get_order(order_id, user.id)
        if action == "success":
            billing.mark_paid(
                order.id,
                f"MOCK{order.id}",
                order.amount_cents,
                f"mock:{order.id}",
                event_type="mock",
            )
        elif action == "cancel":
            billing.record_closed(order.id)
        else:
            raise HTTPException(400, "模拟操作不对")
    except billing.BillingError as exc:
        raise _billing_error(exc)
    return RedirectResponse(f"/api/payment/return?out_trade_no={order.out_trade_no}", status_code=303)


@app.post("/api/payment/notify")
async def api_payment_notify(request: Request):
    form = await request.form()
    params = {key: value for key, value in form.multi_items()}
    try:
        payments.handle_notify(params)
    except Exception as exc:
        logging.getLogger("flashsave.payment").warning(
            "alipay notify rejected: out_trade_no=%s error=%s",
            params.get("out_trade_no"),
            type(exc).__name__,
        )
        return PlainTextResponse("fail", status_code=200)
    return PlainTextResponse("success")


@app.get("/api/payment/return")
def api_payment_return(request: Request, out_trade_no: str | None = None):
    if not out_trade_no:
        return RedirectResponse("/?payment_result=unknown#pricing", status_code=303)
    try:
        order = billing.get_order_by_out_trade_no(out_trade_no)
    except billing.BillingError:
        return RedirectResponse("/?payment_result=unknown#pricing", status_code=303)
    user = _current_user(request)
    if user is None or user.id != order.user_id:
        return RedirectResponse("/?payment_result=unknown#pricing", status_code=303)
    if order.status == "pending" and get_settings().payment_provider == "alipay":
        try:
            payments.query_and_update(order.id)
        except payments.PaymentError:
            pass
    return RedirectResponse(f"/?payment_order={order.id}#pricing", status_code=303)


@app.post("/api/parse")
def api_parse(body: ParseReq):
    try:
        return dl.parse(body.url)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception:
        raise HTTPException(500, "解析出了点问题，稍后再试")


@app.post("/api/download")
def api_download(body: DownloadReq, request: Request):
    user = _current_user(request)
    try:
        dl.validate_url(body.url)
        dl._selector(body.choice)
        if user:
            active = sum(
                1 for task in dl.tasks.values()
                if task.get("owner_user_id") == user.id and task["status"] in {"queued", "downloading"}
            )
            if active >= get_settings().max_active_tasks_per_user:
                raise billing.BillingError("当前下载任务有点多，等一会儿再试", 429)
        billing.consume_download_quota(user.id if user else None, _ip(request))
        task_id = dl.start_download(
            body.url,
            body.choice,
            body.title,
            _ip(request),
            body.subtitle,
            owner_user_id=user.id if user else None,
            consume_quota=False,
        )
    except PermissionError as e:
        raise HTTPException(429, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except billing.BillingError as e:
        raise _billing_error(e)
    return {"task_id": task_id}


def _owned_task(task_id, request):
    task = dl.tasks.get(task_id)
    if not task:
        raise HTTPException(404, "任务不存在或已过期")
    owner_id = task.get("owner_user_id")
    if owner_id is not None:
        user = _current_user(request)
        if user is None or user.id != owner_id:
            raise HTTPException(404, "任务不存在或已过期")
    return task


@app.get("/api/tasks/{task_id}")
def api_task(task_id: str, request: Request):
    task = _owned_task(task_id, request)
    return {k: task[k] for k in ("id", "status", "percent", "speed", "title", "error")}


@app.get("/api/files/{task_id}")
def api_file(task_id: str, request: Request):
    task = _owned_task(task_id, request)
    if task["status"] != "done" or not task["filepath"]:
        raise HTTPException(404, "文件不存在或已过期")
    fp = Path(task["filepath"])
    safe_title = "".join(c for c in task["title"] if c not in '\\/:*?"<>|').strip() or "video"
    return FileResponse(fp, filename=f"{safe_title}{fp.suffix}", media_type="application/octet-stream")


@app.get("/api/quota")
def api_quota(request: Request):
    user = _current_user(request)
    return billing.quota_status(user.id if user else None, _ip(request))


@app.get("/api/stats")
def api_stats():
    if dl.stats["date"] != time.strftime("%Y-%m-%d"):
        return {"downloads": 0}
    return {"downloads": dl.stats["downloads"]}


def _owned_summary(summary_id, request):
    task = sm.summaries.get(summary_id)
    if not task:
        raise HTTPException(404, "总结不存在或已过期")
    owner_id = task.get("owner_user_id")
    if owner_id is not None:
        user = _current_user(request)
        if user is None or user.id != owner_id:
            raise HTTPException(404, "总结不存在或已过期")
    return task


@app.post("/api/summarize")
def api_summarize(body: SummarizeReq, request: Request):
    user = _current_user(request)
    try:
        return {"summary_id": sm.start_summary(body.url, owner_user_id=user.id if user else None)}
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(503, str(e))


@app.get("/api/summary/{summary_id}")
def api_summary(summary_id: str, request: Request):
    return sm.public_view(_owned_summary(summary_id, request))


@app.post("/api/summary/{summary_id}/chat")
def api_summary_chat(summary_id: str, body: ChatReq, request: Request):
    task = _owned_summary(summary_id, request)
    if task["status"] != "done":
        raise HTTPException(404, "总结不存在或尚未完成")
    try:
        question = sm.prepare_chat(task, body.question)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return StreamingResponse(
        sm.stream_chat(task, question),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _reconcile_loop():
    while True:
        try:
            for order in billing.pending_orders():
                if (time.time() - order.created_at.timestamp()) < 10:
                    continue
                try:
                    payments.query_and_update(order.id)
                except Exception:
                    continue
                latest = billing.get_order(order.id)
                if latest.status == "pending" and latest.payment_expires_at <= datetime.utcnow():
                    try:
                        payments.close_and_update(order.id)
                    except Exception:
                        pass
        except Exception:
            pass
        time.sleep(30)


@app.on_event("startup")
def _startup():
    settings = get_settings()
    settings.validate()
    init_db()
    threading.Thread(target=dl.cleanup_loop, daemon=True).start()
    threading.Thread(target=sm.cleanup_loop, daemon=True).start()
    if settings.payments_enabled:
        threading.Thread(target=_reconcile_loop, daemon=True).start()


static_dir = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if static_dir.is_dir():
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
