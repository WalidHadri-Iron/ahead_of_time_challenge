"""Langfuse tracing that degrades to no-ops when credentials are missing."""

from __future__ import annotations

import os
from contextlib import contextmanager, nullcontext


class _NullObservation:
    id = None

    def update(self, **_):
        return self


class Tracer:
    def __init__(self, client=None):
        if client is None and os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"):
            from scripts.clients import langfuse_client

            client = langfuse_client()
        self.client = client

    @property
    def enabled(self) -> bool:
        return self.client is not None

    @contextmanager
    def observe(self, name: str, as_type: str = "span", **kwargs):
        if not self.client:
            yield _NullObservation()
            return
        with self.client.start_as_current_observation(name=name, as_type=as_type, **kwargs) as obs:
            yield obs

    def attributes(self, **kwargs):
        """Propagate session/user/tags to every observation created inside the block."""
        if not self.client:
            return nullcontext()
        from langfuse import propagate_attributes

        return propagate_attributes(**kwargs)

    def current_trace(self) -> tuple[str, str]:
        if not self.client:
            return "", ""
        trace_id = self.client.get_current_trace_id() or ""
        return trace_id, (self.client.get_trace_url(trace_id=trace_id) or "") if trace_id else ""

    def trace_url(self, trace_id: str) -> str:
        if not (self.client and trace_id):
            return ""
        return self.client.get_trace_url(trace_id=trace_id) or ""

    def score(self, trace_id: str, name: str, value, data_type: str, comment: str = "") -> None:
        if self.client and trace_id:
            self.client.create_score(
                trace_id=trace_id, name=name, value=value, data_type=data_type, comment=comment
            )

    def flush(self) -> None:
        if self.client:
            self.client.flush()
