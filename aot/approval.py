"""Human approval gate. The agent can only propose; these functions are called by the UI.

Execution here is a simulated scheduler: approved slots are written to `scheduled_jobs`.
Swapping that for a real scheduler (Kubernetes CronJob, Slurm, an EV-charger API) would
happen only in `_execute`, still behind the same checks.
"""

from __future__ import annotations

import json
from datetime import datetime

import pandas as pd

from aot.store import now_utc


class ApprovalError(RuntimeError):
    pass


def _pending(store, proposal_id: str) -> dict:
    proposal = store.get_proposal(proposal_id)
    if proposal is None:
        raise ApprovalError(f"Unknown proposal {proposal_id}")
    status = store.status(proposal_id)
    if status != "proposed":
        raise ApprovalError(
            f"Proposal {proposal_id} is {status}; only proposed items can be decided"
        )
    return proposal


def approve(
    store, proposal_id: str, reviewer: str, note: str = "", now: datetime | None = None
) -> str:
    """Approve and execute once. Refuses stale or already-decided proposals."""
    if not reviewer.strip():
        raise ApprovalError("A named reviewer is required")
    proposal = _pending(store, proposal_id)
    after = json.loads(proposal["job_json"]).get("after_proposal", "")
    if after and store.status(after) not in ("approved", "executed"):
        raise ApprovalError(
            f"This job must run after {after}, which is {store.status(after) or 'unknown'}: "
            "approve that one first"
        )
    first_slot = min(pd.Timestamp(s) for s in proposal["slots"])
    if first_slot.tzinfo is None:
        first_slot = first_slot.tz_localize("UTC")
    if first_slot <= pd.Timestamp(now or now_utc()):
        store.add_event(proposal_id, "expired", "system", "first slot already started")
        raise ApprovalError("The proposed start time has passed; ask the agent for a fresh plan")
    store.add_event(proposal_id, "approved", reviewer, note)
    _execute(store, proposal)
    store.add_event(proposal_id, "executed", "system", "written to simulated job queue")
    return "executed"


def reject(store, proposal_id: str, reviewer: str, note: str = "") -> str:
    if not reviewer.strip():
        raise ApprovalError("A named reviewer is required")
    _pending(store, proposal_id)
    store.add_event(proposal_id, "rejected", reviewer, note)
    return "rejected"


def _execute(store, proposal: dict) -> None:
    import json

    job = json.loads(proposal["job_json"])
    store.schedule(proposal["proposal_id"], job["name"], proposal["slots"], job["power_kw"])
