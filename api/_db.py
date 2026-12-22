import os

import psycopg
from psycopg.rows import dict_row


class DatabaseNotConfigured(RuntimeError):
    pass


_schema_ready = False


def connect():
    database_url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if not database_url:
        raise DatabaseNotConfigured("DATABASE_URL is not configured")
    return psycopg.connect(database_url, autocommit=True, row_factory=dict_row)


def ensure_schema(connection):
    global _schema_ready
    if _schema_ready:
        return

    statements = [
        """
        CREATE TABLE IF NOT EXISTS solar_resolution_leads (
            id BIGSERIAL PRIMARY KEY,
            request_id TEXT NOT NULL UNIQUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            status VARCHAR(32) NOT NULL DEFAULT 'new',
            notes TEXT NOT NULL DEFAULT '',
            form_id TEXT NOT NULL,
            eventsiq_lead_id TEXT,
            misled TEXT,
            solar_loan TEXT,
            sales_process TEXT,
            full_name TEXT NOT NULL,
            first_name TEXT,
            last_name TEXT,
            phone TEXT NOT NULL,
            email TEXT NOT NULL,
            trusted_form_cert_url TEXT,
            gclid TEXT,
            fbclid TEXT,
            click_id TEXT,
            consent BOOLEAN NOT NULL DEFAULT TRUE,
            page_url TEXT,
            referrer TEXT,
            query JSONB NOT NULL DEFAULT '{}'::jsonb,
            params JSONB NOT NULL DEFAULT '{}'::jsonb,
            runtime_data JSONB NOT NULL DEFAULT '{}'::jsonb,
            geo JSONB NOT NULL DEFAULT '{}'::jsonb,
            raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            ip_address TEXT,
            user_agent TEXT
        )
        """,
        "CREATE INDEX IF NOT EXISTS solar_resolution_leads_created_at_idx ON solar_resolution_leads (created_at DESC)",
        "CREATE INDEX IF NOT EXISTS solar_resolution_leads_email_idx ON solar_resolution_leads (LOWER(email))",
        "CREATE INDEX IF NOT EXISTS solar_resolution_leads_phone_idx ON solar_resolution_leads (phone)",
        "CREATE INDEX IF NOT EXISTS solar_resolution_leads_status_idx ON solar_resolution_leads (status)",
    ]
    with connection.cursor() as cursor:
        for statement in statements:
            cursor.execute(statement)
    _schema_ready = True

