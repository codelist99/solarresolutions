import hashlib
import json
import re
from http.server import BaseHTTPRequestHandler

from psycopg.types.json import Jsonb

from api._db import DatabaseNotConfigured, connect, ensure_schema
from api._http import read_json, send_json


FORM_ID = "solar-form-scrc-cg308-agtww"
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")


def clean_text(value, maximum=500):
    if value is None:
        return ""
    return str(value).strip()[:maximum]


def clean_object(value):
    return value if isinstance(value, dict) else {}


def normalize_phone(value):
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return digits


def split_name(full_name):
    parts = full_name.split()
    return (parts[0], " ".join(parts[1:])) if len(parts) > 1 else (full_name, "")


def validate(payload):
    eventsiq = payload.get("eventsiq")
    if not isinstance(eventsiq, dict) or eventsiq.get("formId") != FORM_ID:
        return None, {"form": "Invalid form submission"}

    data = clean_object(eventsiq.get("data"))
    full_name = clean_text(data.get("fullname"), 200)
    email = clean_text(data.get("email"), 255).lower()
    phone = normalize_phone(data.get("phone"))
    errors = {}

    if len(full_name.split()) < 2:
        errors["fullname"] = "A first and last name are required"
    if not EMAIL_PATTERN.match(email):
        errors["email"] = "A valid email is required"
    if not re.fullmatch(r"[2-9]\d{2}[2-9]\d{6}", phone):
        errors["phone"] = "A valid 10-digit US phone number is required"
    if clean_text(eventsiq.get("honeypot"), 500):
        errors["form"] = "Invalid form submission"
    if errors:
        return None, errors

    first_name, last_name = split_name(full_name)
    request_id = clean_text(eventsiq.get("submissionId"), 200)
    eventsiq_response = clean_object(payload.get("eventsiqResponse"))
    lead_id = clean_text(
        eventsiq_response.get("leadId")
        or eventsiq_response.get("submissionId")
        or eventsiq_response.get("id"),
        200,
    )
    if not request_id:
        stable = json.dumps(
            [FORM_ID, email, phone, eventsiq.get("data"), eventsiq.get("navigationHistory")],
            sort_keys=True,
            default=str,
        )
        request_id = hashlib.sha256(stable.encode("utf-8")).hexdigest()

    return {
        "request_id": request_id,
        "form_id": FORM_ID,
        "eventsiq_lead_id": lead_id,
        "misled": clean_text(data.get("misled"), 50),
        "solar_loan": clean_text(data.get("solar_loan"), 100),
        "sales_process": clean_text(data.get("sales_process"), 100),
        "full_name": full_name,
        "first_name": first_name,
        "last_name": last_name,
        "phone": phone,
        "email": email,
        "trusted_form_cert_url": clean_text(data.get("trustedFormCertUrl"), 2000),
        "gclid": clean_text(data.get("gclid"), 500),
        "fbclid": clean_text(data.get("fbclid"), 500),
        "click_id": clean_text(data.get("click_id"), 500),
        "page_url": clean_text(payload.get("pageUrl"), 4000),
        "referrer": clean_text(payload.get("referrer"), 4000),
        "query": clean_object(payload.get("query")),
        "params": clean_object(eventsiq.get("params")),
        "runtime_data": clean_object(eventsiq.get("runtimeData")),
        "geo": clean_object(eventsiq.get("geo")),
    }, None


def insert_lead(connection, lead, payload, ip_address, user_agent):
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO solar_resolution_leads (
                request_id, form_id, eventsiq_lead_id, misled, solar_loan,
                sales_process, full_name, first_name, last_name, phone, email,
                trusted_form_cert_url, gclid, fbclid, click_id, consent,
                page_url, referrer, query, params, runtime_data, geo,
                raw_payload, ip_address, user_agent
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, TRUE, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (request_id) DO NOTHING
            RETURNING id, created_at
            """,
            (
                lead["request_id"], lead["form_id"], lead["eventsiq_lead_id"],
                lead["misled"], lead["solar_loan"], lead["sales_process"],
                lead["full_name"], lead["first_name"], lead["last_name"],
                lead["phone"], lead["email"], lead["trusted_form_cert_url"],
                lead["gclid"], lead["fbclid"], lead["click_id"],
                lead["page_url"], lead["referrer"], Jsonb(lead["query"]),
                Jsonb(lead["params"]), Jsonb(lead["runtime_data"]),
                Jsonb(lead["geo"]), Jsonb(payload), ip_address, user_agent,
            ),
        )
        row = cursor.fetchone()
        duplicate = row is None
        if duplicate:
            cursor.execute(
                "SELECT id, created_at FROM solar_resolution_leads WHERE request_id = %s",
                (lead["request_id"],),
            )
            row = cursor.fetchone()
    return row, duplicate


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            payload = read_json(self)
        except ValueError as exc:
            send_json(self, 400, {"ok": False, "error": str(exc)})
            return

        lead, errors = validate(payload)
        if errors:
            send_json(self, 422, {"ok": False, "error": "Invalid lead data", "fields": errors})
            return

        forwarded_for = self.headers.get("x-forwarded-for", "")
        ip_address = clean_text(forwarded_for.split(",")[0], 100)
        user_agent = clean_text(self.headers.get("user-agent"), 1000)
        try:
            with connect() as connection:
                ensure_schema(connection)
                row, duplicate = insert_lead(connection, lead, payload, ip_address, user_agent)
        except DatabaseNotConfigured:
            send_json(self, 503, {"ok": False, "error": "Lead storage is not configured"})
            return
        except Exception as exc:
            print(f"lead insert failed: {type(exc).__name__}: {exc}")
            send_json(self, 500, {"ok": False, "error": "Unable to archive lead"})
            return

        send_json(self, 200, {"ok": True, "id": row["id"] if row else None, "duplicate": duplicate})

    def do_GET(self):
        send_json(self, 405, {"ok": False, "error": "Method not allowed"})
