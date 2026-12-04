# Proposed system architecture

This is a design for the hackathon project, not a description of a completed
application. The workspace currently provides SDK clients, local forecasting and
a notebook. No additional agent framework or optimization package was installed
as part of this research.

## A small stateful workflow

```text
request and constraints
        ↓
load a ClickHouse snapshot at an explicit cutoff
        ↓
validate units, ordering, frequency and available context
        ↓
Timestral forecast and uncertainty diagnostics
        ↓
agent investigates a bounded set of relevant facts
        ↓
numerical planner scores feasible actions, including doing nothing
        ↓
validate and present a specific proposal
        ↓
human approves, rejects, or changes the constraints
        ↓
recheck current state → execute once in simulation → record outcome
```

Create a Langfuse trace for each agent invocation and correlate related invocations
with one decision/session ID. An approval may occur much later than the initial
invocation; preserve its state in the workflow store rather than keeping a
network span open while waiting.

## Framework choice

**Provisional recommendation: LangGraph**, because approval and resumed execution
are central to this workflow. Its
[interrupt mechanism](https://docs.langchain.com/oss/python/langgraph/interrupts)
supports pausing with persisted state and later resuming. Use a persistent
checkpointer for resumable decisions. In-memory state is acceptable only for a
clearly limited local demonstration that does not claim restart persistence.

For model access, use our existing Mistral SDK inside graph nodes or the
[`langchain-mistralai` integration](https://docs.langchain.com/oss/python/integrations/chat/mistralai).
If the direct SDK path is simpler, LangGraph need not dictate the model wrapper.

**Alternative: PydanticAI**, particularly if typed tools and outputs are our main
need and the approval workflow remains simple. Its
[Mistral integration](https://pydantic.dev/docs/ai/models/mistral/) is documented.
Langfuse documents integrations for both
[LangGraph/LangChain](https://langfuse.com/integrations/frameworks/langchain) and
[PydanticAI](https://langfuse.com/integrations/frameworks/pydantic-ai).
Select one orchestration approach and verify the installed versions together
before building the full workflow.

## Responsibilities

| Component | Owns | Evidence it returns |
| --- | --- | --- |
| ClickHouse | Historical facts, dated events and queryable result records | Dataset/version ID, cutoff, query parameters, row count |
| Python validation | Frequency, time visibility, units and missing-value handling | Validation result and preprocessing version |
| Timestral | Numerical forecasts | Model revision, context/covariates, quantiles and forecast ID |
| Mistral agent | Investigation, requirement interpretation and a grounded proposal | Tool requests, referenced facts, unresolved assumptions |
| Planner | Objective calculation and feasible action comparison | Scores, constraints, solver status and candidate IDs |
| Approval handler | Human review and authorization | Reviewed proposal hash, actor, time, expiry and decision |
| Simulator/executor | State transition and duplicate protection | Execution ID, action result and updated state |
| Langfuse | Observation of the complete run | Trace IDs, generation usage, timings, failures and evaluation scores |

The agent may propose constraints, but application code validates types, bounds
and authority. Store state and commitments outside the conversation. These choices
directly address the operational failure cases in
[AutoVend](https://arxiv.org/html/2610.36980v2).

## Tool interfaces

Keep the initial catalog small and make tools return structured data:

```text
get_history(entity_id, cutoff, lookback, frequency) -> snapshot
get_relevant_context(entity_id, cutoff, question) -> dated facts
forecast(snapshot_id, model_config_id, horizon) -> forecast_id
evaluate_actions(forecast_id, state_id, constraint_id) -> scored candidates
create_proposal(candidate_id, evidence_ids, explanation) -> proposal_id
```

Approval and execution are separate application operations. The LLM should not
receive a function that can impersonate the reviewer. Handle a missing forecast
or a timed-out planner as a visible failure state, not an invitation to invent
numbers. Use [structured outputs](https://docs.mistral.ai/inference/conversations/structured-output)
and Pydantic validation for the proposal contract.

## A proposal contract

```json
{
  "proposal_id": "proposal-001",
  "state_version": "state-017",
  "data_cutoff": "2026-12-05T11:00:00Z",
  "forecast_id": "forecast-009",
  "action": {"type": "reserve_capacity", "units": 4},
  "alternatives": ["candidate-keep", "candidate-defer"],
  "objective": "simulated_capacity_loss",
  "assumptions": ["declared service rate; startup delay supplied by operator"],
  "evidence_ids": ["snapshot-006", "runbook-003", "scores-009"],
  "requires_approval": true,
  "expires_at": "2026-12-05T11:10:00Z"
}
```

Values above illustrate the schema; they are not experiment results. Keep expected
and observed outcomes in separate fields. A future result cannot appear in the
evidence available to the planning agent.

## Approval that survives changes and retries

Bind approval to the exact action, constraints and state version reviewed.
If price, availability, forecast freshness or the action changes materially,
recompute and require review of the new proposal. Derive a stable idempotency key
from the approved proposal and ensure duplicate requests cannot apply the
transition twice.

Keep side effects after the approval boundary. LangGraph can restart a node when
resuming an interrupt; code before the interrupt may execute again.
[Interrupt execution rules](https://docs.langchain.com/oss/python/langgraph/interrupts)
explain why this matters. Budget reservations and simulated orders must also be
designed for retries.

## ClickHouse and trace records

Suggested tables are `observations`, `context_events`, `forecast_runs`,
`forecast_values`, `proposals` and `evaluation_results`. Record event time and
availability/publication time separately when they differ. Use parameterized,
bounded historical queries through the
[Python client](https://clickhouse.com/docs/integrations/language-clients/python/index).
The LLM needs summaries and references, not thousands of raw rows in its prompt.

Trace validation, forecast, retrieval, model calls, planner, proposal checks and
the final result. Attach objective scores, not just a “success” label. Choose
either automatic callbacks or explicit spans for a given model call to avoid
double-counting it. Flush short-lived processes and verify actual trace arrival
in the dashboard; authentication alone is insufficient.
