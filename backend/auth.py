import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import case, delete, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.exc import IntegrityError

from .config import get_settings
from .database import session_scope
from .models import AuthAttempt, AuthSession, SliderChallenge, User


USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
SESSION_TTL = timedelta(days=7)
SLIDER_TTL = timedelta(minutes=5)
MAX_FAILURES = 5
FAILURE_WINDOW = timedelta(minutes=15)


class AuthError(Exception):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _scrypt(password, salt):
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=32,
        maxmem=64 * 1024 * 1024,
    )
    return derived


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    try:
        algorithm, salt_hex, digest_hex = stored.split("$", 2)
        if algorithm != "scrypt":
            return False
        actual = _scrypt(password, bytes.fromhex(salt_hex))
        return hmac.compare_digest(actual, bytes.fromhex(digest_hex))
    except (ValueError, TypeError):
        return False


def normalize_username(username):
    return (username or "").strip().casefold()


def validate_username(username):
    if not USERNAME_RE.fullmatch(username or ""):
        raise AuthError("账号要是 3～20 位字母、数字或下划线")
    return username


def validate_password(password):
    if not 8 <= len(password or "") <= 64:
        raise AuthError("密码要 8～64 位")
    return password


def hash_ip(ip):
    secret = get_settings().session_secret.encode("utf-8")
    return hmac.new(secret, (ip or "unknown").encode("utf-8"), hashlib.sha256).hexdigest()


def create_slider(purpose, ip):
    if purpose not in {"login", "register"}:
        raise AuthError("滑块类型不对")
    challenge_id = uuid.uuid4().hex
    target_x = secrets.randbelow(71) + 15
    with session_scope() as db:
        db.execute(delete(SliderChallenge).where(SliderChallenge.expires_at < datetime.utcnow() - timedelta(hours=1)))
        db.add(SliderChallenge(
            id=challenge_id,
            purpose=purpose,
            target_x=target_x,
            ip_hash=hash_ip(ip),
            expires_at=datetime.utcnow() + SLIDER_TTL,
        ))
    return {"challenge_id": challenge_id, "target_x": target_x, "expires_in": int(SLIDER_TTL.total_seconds())}


def consume_slider(challenge_id, position, purpose, ip, elapsed_ms=None):
    if not challenge_id or position is None:
        raise AuthError("请先完成滑块验证")
    if elapsed_ms is not None and elapsed_ms < 200:
        raise AuthError("滑块操作太快了，再试一次")
    with session_scope() as db:
        challenge = db.execute(
            select(SliderChallenge).where(SliderChallenge.id == challenge_id).with_for_update()
        ).scalar_one_or_none()
        now = datetime.utcnow()
        if (
            challenge is None
            or challenge.purpose != purpose
            or challenge.ip_hash != hash_ip(ip)
            or challenge.consumed_at is not None
            or challenge.expires_at <= now
        ):
            raise AuthError("滑块验证已失效，请刷新重试")
        try:
            position_value = abs(float(position) - challenge.target_x)
        except (TypeError, ValueError):
            raise AuthError("滑块位置不对")
        if position_value > 5:
            raise AuthError("滑块没对齐，再试一次")
        challenge.consumed_at = now


def _attempt_keys(account, ip):
    account_hash = hmac.new(
        get_settings().session_secret.encode("utf-8"),
        (account or "").encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"account:{account_hash}", f"ip:{hash_ip(ip)}"


def _assert_not_blocked(db, keys):
    now = datetime.utcnow()
    for key in keys:
        attempt = db.get(AuthAttempt, key)
        if attempt and attempt.blocked_until and attempt.blocked_until > now:
            raise AuthError("尝试次数有点多，请 15 分钟后再试", 429)


def _record_failure(db, key):
    now = datetime.utcnow()
    cutoff = now - FAILURE_WINDOW
    expired = AuthAttempt.window_start < cutoff
    statement = mysql_insert(AuthAttempt).values(
        scope_key=key,
        window_start=now,
        failure_count=1,
        blocked_until=None,
    ).on_duplicate_key_update(
        failure_count=case((expired, 1), else_=AuthAttempt.failure_count + 1),
        window_start=case((expired, now), else_=AuthAttempt.window_start),
        blocked_until=case(
            ((~expired) & (AuthAttempt.failure_count + 1 >= MAX_FAILURES), now + FAILURE_WINDOW),
            else_=None,
        ),
    )
    db.execute(statement)


def _clear_failures(db, keys):
    for key in keys:
        attempt = db.get(AuthAttempt, key)
        if attempt:
            db.delete(attempt)


def register_user(username, password, slider_id, slider_x, ip, elapsed_ms=None):
    validate_username(username)
    validate_password(password)
    username_key = normalize_username(username)
    consume_slider(slider_id, slider_x, "register", ip, elapsed_ms)
    keys = _attempt_keys(username_key, ip)
    with session_scope() as db:
        _assert_not_blocked(db, keys)
        if db.execute(select(User.id).where(User.username_key == username_key)).first():
            raise AuthError("这个账号已被注册，换一个试试")
        user = User(username=username, username_key=username_key, password_hash=hash_password(password))
        db.add(user)
        try:
            db.flush()
        except IntegrityError as exc:
            raise AuthError("这个账号已被注册，换一个试试") from exc
        _clear_failures(db, keys)
        return user.id


def authenticate(username, password, slider_id, slider_x, ip, elapsed_ms=None):
    username_key = normalize_username(username)
    if not username_key or not password:
        raise AuthError("请输入账号和密码")
    consume_slider(slider_id, slider_x, "login", ip, elapsed_ms)
    keys = _attempt_keys(username_key, ip)
    failed = False
    with session_scope() as db:
        _assert_not_blocked(db, keys)
        user = db.execute(select(User).where(User.username_key == username_key)).scalar_one_or_none()
        if user is None or not verify_password(password, user.password_hash):
            _record_failure(db, keys[0])
            _record_failure(db, keys[1])
            failed = True
        else:
            _clear_failures(db, keys)
            return user.id
    if failed:
        raise AuthError("账号或密码不对", 401)


def create_session(user_id):
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    with session_scope() as db:
        db.add(AuthSession(
            token_hash=token_hash,
            user_id=user_id,
            expires_at=datetime.utcnow() + SESSION_TTL,
        ))
    return token


def get_user_by_token(token):
    if not token:
        return None
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    with session_scope() as db:
        auth_session = db.get(AuthSession, token_hash)
        if auth_session is None or auth_session.expires_at <= datetime.utcnow():
            return None
        return db.get(User, auth_session.user_id)


def revoke_session(token):
    if not token:
        return
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    with session_scope() as db:
        auth_session = db.get(AuthSession, token_hash)
        if auth_session:
            db.delete(auth_session)


def public_user(user):
    return {"id": user.id, "username": user.username, "created_at": user.created_at.isoformat() + "Z"}
