import hmac
import json
import os


MAX_BODY_BYTES = 64 * 1024


def send_json(handler, status, payload):
    body = json.dumps(payload, separators=(",", ":"), default=str).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    handler.wfile.write(body)


def read_json(handler):
    try:
        length = int(handler.headers.get("content-length", "0"))
    except ValueError as exc:
        raise ValueError("Invalid content length") from exc
    if length <= 0 or length > MAX_BODY_BYTES:
        raise ValueError("Invalid request size")
    try:
        payload = json.loads(handler.rfile.read(length))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("JSON body must be an object")
    return payload


def require_admin(handler):
    expected = os.environ.get("ADMIN_PASSWORD", "")
    if not expected:
        return False, 503, "Admin access is not configured"
    authorization = handler.headers.get("authorization", "")
    supplied = authorization[7:] if authorization.lower().startswith("bearer ") else ""
    if not supplied or not hmac.compare_digest(supplied, expected):
        return False, 401, "Invalid admin password"
    return True, 200, ""

