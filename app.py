import base64
import hashlib
import hmac
import json
import os
import sqlite3
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlencode

from flask import Flask, jsonify, redirect, request, send_from_directory, session


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

APP_BASE_URL = os.environ.get("APP_BASE_URL", "http://localhost:5050").rstrip("/")
SHOPIFY_CLIENT_ID = os.environ.get("SHOPIFY_CLIENT_ID", "")
SHOPIFY_CLIENT_SECRET = os.environ.get("SHOPIFY_CLIENT_SECRET", "")
SHOPIFY_SCOPES = os.environ.get("SHOPIFY_SCOPES", "")
FLASK_SECRET = os.environ.get("FLASK_SECRET", "dev-replyready-secret")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
DB_PATH = os.environ.get("DB_PATH", str(BASE_DIR / "replyready.sqlite3"))


app = Flask(__name__, static_folder=None)
app.secret_key = FLASK_SECRET


def db_connect():
    db_path = Path(DB_PATH)
    if db_path.parent:
        db_path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(db_path)


def db_execute(sql, params=(), fetchone=False):
    conn = db_connect()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        row = cur.fetchone() if fetchone else None
        conn.commit()
        return row
    finally:
        conn.close()


def init_db():
    db_execute(
        """CREATE TABLE IF NOT EXISTS installed_shops (
            shop TEXT PRIMARY KEY,
            access_token TEXT DEFAULT '',
            refresh_token TEXT DEFAULT '',
            expires_at INTEGER DEFAULT 0,
            refresh_token_expires_at INTEGER DEFAULT 0,
            scope TEXT DEFAULT '',
            installed_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    conn = db_connect()
    try:
        existing = {row[1] for row in conn.execute("PRAGMA table_info(installed_shops)").fetchall()}
    finally:
        conn.close()
    for column, definition in {
        "refresh_token": "TEXT DEFAULT ''",
        "expires_at": "INTEGER DEFAULT 0",
        "refresh_token_expires_at": "INTEGER DEFAULT 0",
    }.items():
        if column not in existing:
            db_execute(f"ALTER TABLE installed_shops ADD COLUMN {column} {definition}")


init_db()


@app.after_request
def add_security_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.shopify.com; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors https://admin.shopify.com https://*.myshopify.com; "
        "base-uri 'self'; object-src 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


def normalize_shop(shop):
    shop = (shop or "").strip().lower().replace("https://", "").replace("http://", "").split("/")[0]
    if shop and not shop.endswith(".myshopify.com"):
        shop = f"{shop}.myshopify.com"
    return shop


def is_valid_shop(shop):
    if not shop:
        return False
    allowed = "abcdefghijklmnopqrstuvwxyz0123456789-"
    if not shop.endswith(".myshopify.com"):
        return False
    prefix = shop[:-14]
    return bool(prefix) and all(ch in allowed for ch in prefix) and not prefix.startswith("-") and not prefix.endswith("-")


def is_shop_installed(shop):
    shop = normalize_shop(shop)
    if not is_valid_shop(shop):
        return False
    return bool(db_execute("SELECT 1 FROM installed_shops WHERE shop=?", (shop,), fetchone=True))


def save_shop_install(shop, access_token="", scope="", refresh_token="", expires_in=0, refresh_token_expires_in=0):
    shop = normalize_shop(shop)
    if not is_valid_shop(shop):
        return
    now = int(time.time())
    expires_at = now + int(expires_in or 0) if expires_in else 0
    refresh_token_expires_at = now + int(refresh_token_expires_in or 0) if refresh_token_expires_in else 0
    db_execute(
        """INSERT INTO installed_shops (
             shop, access_token, refresh_token, expires_at, refresh_token_expires_at, scope, installed_at, updated_at
           )
           VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
           ON CONFLICT(shop) DO UPDATE SET
             access_token=excluded.access_token,
             refresh_token=excluded.refresh_token,
             expires_at=excluded.expires_at,
             refresh_token_expires_at=excluded.refresh_token_expires_at,
             scope=excluded.scope,
             updated_at=CURRENT_TIMESTAMP
        """,
        (shop, access_token or "", refresh_token or "", expires_at, refresh_token_expires_at, scope or ""),
    )


def exchange_shopify_access_token(shop, code):
    if not (SHOPIFY_CLIENT_ID and SHOPIFY_CLIENT_SECRET and code):
        return {}
    payload = {
        "client_id": SHOPIFY_CLIENT_ID,
        "client_secret": SHOPIFY_CLIENT_SECRET,
        "code": code,
        "expiring": 1,
    }
    req = Request(
        f"https://{shop}/admin/oauth/access_token",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(req, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def verify_shopify_hmac(args):
    incoming = args.get("hmac", "")
    if not incoming or not SHOPIFY_CLIENT_SECRET:
        return False
    pairs = []
    for key in sorted(k for k in args.keys() if k not in ("hmac", "signature")):
        for value in args.getlist(key):
            pairs.append(f"{key}={value}")
    message = "&".join(pairs)
    digest = hmac.new(SHOPIFY_CLIENT_SECRET.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, incoming)


def create_state(shop):
    issued = str(int(time.time()))
    raw = f"{shop}|{issued}"
    sig = hmac.new(SHOPIFY_CLIENT_SECRET.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).digest()
    token = base64.urlsafe_b64encode(raw.encode("utf-8") + b"." + sig).decode("utf-8").rstrip("=")
    return token


def verify_state(state, shop, max_age=600):
    try:
        padded = state + ("=" * (-len(state) % 4))
        decoded = base64.urlsafe_b64decode(padded.encode("utf-8"))
        raw, sig = decoded.rsplit(b".", 1)
        raw_text = raw.decode("utf-8")
        expected_raw = raw_text.encode("utf-8")
        expected_sig = hmac.new(SHOPIFY_CLIENT_SECRET.encode("utf-8"), expected_raw, hashlib.sha256).digest()
        if not hmac.compare_digest(sig, expected_sig):
            return False
        token_shop, issued = raw_text.split("|", 1)
        if token_shop != shop:
            return False
        return int(time.time()) - int(issued) <= max_age
    except Exception:
        return False


def b64url_decode(value):
    padded = value + ("=" * (-len(value) % 4))
    return base64.urlsafe_b64decode(padded.encode("utf-8"))


def verify_shopify_session_token(token):
    if not token or not SHOPIFY_CLIENT_SECRET:
        return None
    try:
        header_b64, payload_b64, signature_b64 = token.split(".", 2)
        signed = f"{header_b64}.{payload_b64}".encode("utf-8")
        expected = hmac.new(SHOPIFY_CLIENT_SECRET.encode("utf-8"), signed, hashlib.sha256).digest()
        actual = b64url_decode(signature_b64)
        if not hmac.compare_digest(expected, actual):
            return None
        payload = json.loads(b64url_decode(payload_b64).decode("utf-8"))
        now = int(time.time())
        if payload.get("exp") and int(payload["exp"]) < now:
            return None
        if payload.get("nbf") and int(payload["nbf"]) > now + 30:
            return None
        if payload.get("aud") and SHOPIFY_CLIENT_ID and payload.get("aud") != SHOPIFY_CLIENT_ID:
            return None
        return payload
    except Exception:
        return None


def clean_text(value, max_len=1600):
    value = str(value or "").strip()
    value = " ".join(value.split())
    return value[:max_len]


def ai_client_config():
    if DEEPSEEK_API_KEY:
        return {
            "url": "https://api.deepseek.com/chat/completions",
            "key": DEEPSEEK_API_KEY,
            "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
            "provider": "deepseek",
        }
    if OPENAI_API_KEY:
        return {
            "url": "https://api.openai.com/v1/chat/completions",
            "key": OPENAI_API_KEY,
            "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
            "provider": "openai",
        }
    return None


def build_reply_prompt(data):
    message = clean_text(data.get("message", ""))
    situation = clean_text(data.get("situation", "customer support"), 120)
    tone = clean_text(data.get("tone", "professional"), 80)
    policy = clean_text(data.get("policy", "standard support"), 160)
    facts = clean_text(data.get("facts", ""), 800)
    order_number = clean_text(data.get("orderNumber", ""), 80)

    return [
        {
            "role": "system",
            "content": (
                "You are ReplyReady AI, a careful customer support reply assistant for Shopify merchants. "
                "Write factual, calm, merchant-safe replies. Do not promise refunds, delivery dates, discounts, "
                "or replacements unless the merchant provided that fact. Do not invent order details. "
                "Return strict JSON only with a 'drafts' array of exactly 3 objects. "
                "Each object must have 'label' and 'text'. Labels should be Recommended, Short reply, and De-escalation."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Customer message: {message}\n"
                f"Situation: {situation}\n"
                f"Tone: {tone}\n"
                f"Store policy context: {policy}\n"
                f"Order number: {order_number or 'not provided'}\n"
                f"Known facts: {facts or 'none provided'}\n\n"
                "Draft three ready-to-send English replies. Keep them concise and practical. "
                "Sign off as Customer Support."
            ),
        },
    ]


def parse_ai_drafts(content):
    content = (content or "").strip()
    if content.startswith("```"):
        content = content.strip("`")
        content = content.replace("json\n", "", 1).replace("JSON\n", "", 1).strip()
    parsed = json.loads(content)
    drafts = parsed.get("drafts") if isinstance(parsed, dict) else None
    if not isinstance(drafts, list):
        raise ValueError("AI response did not include drafts.")
    cleaned = []
    for item in drafts[:3]:
        if not isinstance(item, dict):
            continue
        label = clean_text(item.get("label", "Draft"), 40)
        text = str(item.get("text", "")).strip()
        if label and text:
            cleaned.append({"label": label, "text": text[:2400]})
    if len(cleaned) < 3:
        raise ValueError("AI returned fewer than 3 usable drafts.")
    return cleaned[:3]


def generate_ai_replies(data):
    config = ai_client_config()
    if not config:
        return {"ok": False, "reason": "missing_api_key"}

    payload = {
        "model": config["model"],
        "messages": build_reply_prompt(data),
        "temperature": 0.35,
        "response_format": {"type": "json_object"},
    }
    req = Request(
        config["url"],
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {config['key']}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
        content = result["choices"][0]["message"]["content"]
        return {"ok": True, "provider": config["provider"], "drafts": parse_ai_drafts(content)}
    except (HTTPError, URLError, TimeoutError, KeyError, ValueError, json.JSONDecodeError) as exc:
        app.logger.warning("AI reply generation failed: %s", exc)
        return {"ok": False, "reason": "ai_generation_failed"}


@app.route("/")
@app.route("/app")
def app_home():
    shop = normalize_shop(request.args.get("shop", ""))
    embedded_request = request.args.get("embedded") == "1" or bool(request.args.get("host"))
    if embedded_request and shop and not is_shop_installed(shop):
        return redirect(f"/install?shop={shop}")
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    html = html.replace("__SHOPIFY_CLIENT_ID__", SHOPIFY_CLIENT_ID)
    return html


@app.route("/privacy")
@app.route("/privacy.html")
def privacy():
    return send_from_directory(STATIC_DIR, "privacy.html")


@app.route("/terms")
@app.route("/terms.html")
def terms():
    return send_from_directory(STATIC_DIR, "terms.html")


@app.route("/health")
def health():
    return {"ok": True, "app": "replyready-ai"}


@app.route("/api/generate-replies", methods=["POST"])
def api_generate_replies():
    data = request.get_json(silent=True) or {}
    message = clean_text(data.get("message", ""))
    if not message:
        return jsonify({"ok": False, "error": "Customer message is required."}), 400
    if len(message) < 8:
        return jsonify({"ok": False, "error": "Customer message is too short."}), 400
    result = generate_ai_replies(data)
    if not result.get("ok"):
        return jsonify({
            "ok": False,
            "fallback": True,
            "reason": result.get("reason", "ai_unavailable"),
        }), 503
    return jsonify({
        "ok": True,
        "provider": result.get("provider"),
        "drafts": result["drafts"],
    })


@app.route("/api/session-token-check", methods=["POST"])
def api_session_token_check():
    auth = request.headers.get("Authorization", "")
    token = auth.split(None, 1)[1].strip() if auth.lower().startswith("bearer ") else ""
    payload = verify_shopify_session_token(token)
    if not payload:
        return jsonify({"ok": False, "error": "Invalid Shopify session token"}), 401
    return jsonify({"ok": True, "dest": payload.get("dest", ""), "sub": payload.get("sub", "")})


@app.route("/install")
def install():
    shop = normalize_shop(request.args.get("shop", ""))
    if not is_valid_shop(shop):
        return "Invalid shop parameter.", 400
    if not SHOPIFY_CLIENT_ID or not SHOPIFY_CLIENT_SECRET:
        session["installed_shop"] = shop
        save_shop_install(shop)
        return redirect(f"/app?shop={shop}")
    state = create_state(shop)
    session["oauth_state"] = state
    params = {
        "client_id": SHOPIFY_CLIENT_ID,
        "scope": SHOPIFY_SCOPES,
        "redirect_uri": f"{APP_BASE_URL}/auth/callback",
        "state": state,
    }
    return redirect(f"https://{shop}/admin/oauth/authorize?{urlencode(params)}")


@app.route("/auth/callback")
def auth_callback():
    shop = normalize_shop(request.args.get("shop", ""))
    state = request.args.get("state", "")
    code = request.args.get("code", "")
    if not is_valid_shop(shop):
        return "Invalid shop parameter.", 400
    if SHOPIFY_CLIENT_SECRET and request.args.get("hmac") and not verify_shopify_hmac(request.args):
        return "Invalid Shopify HMAC.", 401
    if SHOPIFY_CLIENT_SECRET and not (verify_state(state, shop) or state == session.get("oauth_state")):
        return "Invalid state parameter.", 401

    token_data = {}
    try:
        token_data = exchange_shopify_access_token(shop, code)
    except (HTTPError, URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        app.logger.warning("Shopify OAuth token exchange failed for %s: %s", shop, exc)
        if SHOPIFY_CLIENT_ID and SHOPIFY_CLIENT_SECRET and code:
            return "Could not complete Shopify authentication. Please try installing again.", 502

    session["installed_shop"] = shop
    save_shop_install(
        shop,
        token_data.get("access_token", ""),
        token_data.get("scope", ""),
        token_data.get("refresh_token", ""),
        token_data.get("expires_in", 0),
        token_data.get("refresh_token_expires_in", 0),
    )
    return redirect(f"/app?shop={shop}")


@app.route("/<path:filename>")
def static_files(filename):
    if filename.endswith((".html", ".png", ".ico", ".svg", ".css", ".js", ".md")):
        return send_from_directory(STATIC_DIR, filename)
    return "Not found", 404


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5050")))
