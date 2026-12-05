"""Project-local configuration and reusable SDK clients; no connections on import."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def load_config() -> None:
    load_dotenv(ROOT / ".env")


def mistral_client():
    from mistralai.client import Mistral

    # Mistral Large 4 reasons before answering; a single call can take over 15 s.
    return Mistral(api_key=os.environ["MISTRAL_API_KEY"], timeout_ms=90_000)


def clickhouse_client():
    import clickhouse_connect

    return clickhouse_connect.get_client(
        host=os.environ["CLICKHOUSE_HOST"],
        port=int(os.getenv("CLICKHOUSE_PORT", "8443")),
        username=os.getenv("CLICKHOUSE_USER", "default"),
        password=os.getenv("CLICKHOUSE_PASSWORD", ""),
        database=os.getenv("CLICKHOUSE_DATABASE", "default"),
        secure=os.getenv("CLICKHOUSE_SECURE", "true").lower() == "true",
        connect_timeout=10,
        # An idle ClickHouse Cloud service takes up to ~30 s to wake on the first query.
        send_receive_timeout=60,
        # The Streamlit app shares one client across reruns and browser sessions; a session
        # id would make overlapping queries fail with "concurrent queries within the same
        # session". Nothing here relies on session state (temporary tables or SET).
        autogenerate_session_id=False,
    )


def langfuse_client():
    from langfuse import Langfuse

    return Langfuse(
        public_key=os.environ["LANGFUSE_PUBLIC_KEY"],
        secret_key=os.environ["LANGFUSE_SECRET_KEY"],
        base_url=os.getenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com"),
        environment=os.getenv("LANGFUSE_TRACING_ENVIRONMENT", "hackathon"),
        timeout=15,
    )
