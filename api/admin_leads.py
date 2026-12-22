from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

from api._db import DatabaseNotConfigured, connect, ensure_schema
from api._http import read_json, require_admin, send_json


STATUSES = {"new", "contacted", "qualified", "closed", "not-qualified"}


def serialize_lead(row):
    return {
        "id": row["id"],
        "requestId": row["request_id"],
        "createdAt": row["created_at"].isoformat(),
        "updatedAt": row["updated_at"].isoformat(),
        "status": row["status"],
        "notes": row["notes"],
        "formId": row["form_id"],
        "eventsiqLeadId": row["eventsiq_lead_id"],
        "misled": row["misled"],
        "solarLoan": row["solar_loan"],
        "salesProcess": row["sales_process"],
        "fullName": row["full_name"],
        "firstName": row["first_name"],
        "lastName": row["last_name"],
        "phone": row["phone"],
        "email": row["email"],
        "trustedFormCertUrl": row["trusted_form_cert_url"],
        "gclid": row["gclid"],
        "fbclid": row["fbclid"],
        "clickId": row["click_id"],
        "consent": row["consent"],
        "pageUrl": row["page_url"],
        "referrer": row["referrer"],
        "query": row["query"] or {},
        "params": row["params"] or {},
        "runtimeData": row["runtime_data"] or {},
        "geo": row["geo"] or {},
        "ipAddress": row["ip_address"],
        "userAgent": row["user_agent"],
    }


class handler(BaseHTTPRequestHandler):
    def authenticate(self):
        allowed, status, error = require_admin(self)
        if not allowed:
            send_json(self, status, {"ok": False, "error": error})
            return False
        return True

    def do_GET(self):
        if not self.authenticate():
            return
        params = parse_qs(urlparse(self.path).query)
        query = (params.get("q", [""])[0] or "").strip()[:200]
        try:
            limit = min(max(int(params.get("limit", ["50"])[0]), 1), 200)
            offset = max(int(params.get("offset", ["0"])[0]), 0)
        except ValueError:
            send_json(self, 400, {"ok": False, "error": "Invalid pagination"})
            return

        where = ""
        values = []
        if query:
            where = """
                WHERE full_name ILIKE %s OR email ILIKE %s OR phone ILIKE %s OR
                      status ILIKE %s OR solar_loan ILIKE %s OR sales_process ILIKE %s
            """
            values = [f"%{query}%"] * 6

        try:
            with connect() as connection:
                ensure_schema(connection)
                with connection.cursor() as cursor:
                    cursor.execute(f"SELECT COUNT(*) AS count FROM solar_resolution_leads {where}", values)
                    filtered_total = cursor.fetchone()["count"]
                    cursor.execute(
                        """
                        SELECT COUNT(*) AS total,
                               COUNT(*) FILTER (
                                   WHERE created_at >= (
                                       DATE_TRUNC('day', NOW() AT TIME ZONE 'America/Chicago')
                                       AT TIME ZONE 'America/Chicago'
                                   )
                               ) AS today,
                               COUNT(*) FILTER (WHERE LOWER(misled) = 'yes') AS qualified
                        FROM solar_resolution_leads
                        """
                    )
                    stats = cursor.fetchone()
                    cursor.execute(
                        f"""
                        SELECT id, request_id, created_at, updated_at, status, notes,
                               form_id, eventsiq_lead_id, misled, solar_loan,
                               sales_process, full_name, first_name, last_name,
                               phone, email, trusted_form_cert_url, gclid, fbclid,
                               click_id, consent, page_url, referrer, query, params,
                               runtime_data, geo, ip_address, user_agent
                        FROM solar_resolution_leads
                        {where}
                        ORDER BY created_at DESC
                        LIMIT %s OFFSET %s
                        """,
                        [*values, limit, offset],
                    )
                    rows = cursor.fetchall()
        except DatabaseNotConfigured:
            send_json(self, 503, {"ok": False, "error": "Lead storage is not configured"})
            return
        except Exception as exc:
            print(f"admin lead query failed: {type(exc).__name__}: {exc}")
            send_json(self, 500, {"ok": False, "error": "Unable to load leads"})
            return

        send_json(self, 200, {
            "ok": True,
            "leads": [serialize_lead(row) for row in rows],
            "filteredTotal": filtered_total,
            "stats": {"total": stats["total"], "today": stats["today"], "qualified": stats["qualified"]},
            "limit": limit,
            "offset": offset,
        })

    def do_PATCH(self):
        if not self.authenticate():
            return
        try:
            payload = read_json(self)
            lead_id = int(payload.get("id"))
        except (ValueError, TypeError):
            send_json(self, 400, {"ok": False, "error": "A valid lead ID is required"})
            return

        status = str(payload.get("status") or "").strip().lower()
        notes = str(payload.get("notes") or "").strip()[:5000]
        if status not in STATUSES:
            send_json(self, 422, {"ok": False, "error": "Invalid lead status"})
            return
        try:
            with connect() as connection:
                ensure_schema(connection)
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        UPDATE solar_resolution_leads
                        SET status = %s, notes = %s, updated_at = NOW()
                        WHERE id = %s
                        RETURNING id, updated_at
                        """,
                        (status, notes, lead_id),
                    )
                    row = cursor.fetchone()
        except DatabaseNotConfigured:
            send_json(self, 503, {"ok": False, "error": "Lead storage is not configured"})
            return
        except Exception as exc:
            print(f"admin lead update failed: {type(exc).__name__}: {exc}")
            send_json(self, 500, {"ok": False, "error": "Unable to update lead"})
            return
        if not row:
            send_json(self, 404, {"ok": False, "error": "Lead not found"})
            return
        send_json(self, 200, {"ok": True, "id": row["id"], "updatedAt": row["updated_at"].isoformat()})
