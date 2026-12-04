# Preparation build order and demonstration

The goal is a small system with credible evidence of useful decisions. No
research finding guarantees a competition outcome. We can improve our chances by
making the contribution easy to see and the evaluation easy to inspect.

## Before the event

1. Read the shortlist, then choose one user and action after its data gate passes.
2. Verify a small dataset sample, its units, terms and chronological split.
3. Keep the current local baseline and add the action simulator and numerical
   policy before spending time on the agent.
4. Once credentials are available, verify Mistral, ClickHouse and Langfuse with
   the doctor, then run one real model call and confirm the trace appears.
5. If choosing LangGraph, install and lock its selected dependencies together,
   then demonstrate a saved approval interrupt and resume before UI work.
6. Prepare ordinary, no-action, missing-evidence and rejected-proposal cases.

Check the event's policy on pre-existing code and external datasets before
turning preparation into submission work. The public listing advertises a
starter kit and datasets, which could change the best implementation choice.
[Event source](https://luma.com/clickh-mistral-hack-paris)

## Proposed seven-hour hacking schedule

The event lists a 10:30 technical kickoff and 17:30 finalist demos. This schedule
is our time allocation within that window, in Paris local time.

| Time | Concrete result |
| --- | --- |
| 10:30–11:00 | Confirm rules, data, model access and the exact decision; freeze the smallest scope |
| 11:00–12:00 | Load a bounded dataset into ClickHouse; generate and store a Timestral forecast |
| 12:00–13:00 | Working simulator, baseline policy and a first numerical comparison |
| 13:00–14:00 | Agent invokes bounded tools and produces a validated proposal; coordinate around lunch |
| 14:00–15:00 | Review/approve/reject workflow, trace visibility and outcome recording |
| 15:00–16:00 | Minimal demo interface, a useful contextual exception and failure handling |
| 16:00–16:45 | Freeze the implementation and run final evaluation; save successes and failures |
| 16:45–17:30 | Rehearse, prepare replay artifacts and record the demo if useful |

If behind schedule, remove extra scenarios and polish before removing the
baseline, approval boundary, trace or complete forecast-to-decision path.

## A demonstration that makes the contribution visible

Use one operator request, a concrete time cutoff and a decision deadline.
Show the following sequence in about three minutes, adjusting to the actual
presentation time announced by organizers:

1. **Problem and stakes:** who needs to decide what, and which two mistakes cost
   them something. State modeled costs as assumptions where appropriate.
2. **Evidence:** historical data from ClickHouse and a Timestral prediction with
   the relevant uncertainty. Show the held-out comparison in one compact view.
3. **Decision:** at least two feasible alternatives, including no change, with
   their evaluated tradeoffs. Surface one contextual constraint the agent found.
4. **Review:** change a budget or reject a proposal, then show the exact new
   proposal requiring approval. Approval applies to a concrete action.
5. **Accountability:** inspect its Langfuse trace and show the measured policy
   result alongside the baseline and a limitation.

For a fallback, use an explicitly labeled saved replay from a completed run.
Keep its trace ID and versions. Do not present a replay as a fresh live model call
or a simulated transition as a real operational deployment.

## A useful differentiation target

Many teams can produce a forecast and a chat response. Our proposed distinction
is **a reproducible decision comparison with uncertainty, constraints and review**.
One compelling example is a forecast that stays unchanged while a legitimate
cost or deadline change leads to a different optimal action. Another is an agent
that finds insufficient evidence and preserves the existing policy.

Use the local pilot to explain the concept, not to advertise a general result:
p80 reduced the selected cost proxy versus p50 on this slice, but its overcoverage
and uneven per-window results reveal what still needs calibration.

## Questions for mentors at kickoff

- What are the actual judging dimensions and presentation time?
- What does the unseen-data requirement mean, including model pretraining?
- What code preparation, external datasets and simulated actions are permitted?
- Does the supplied starter kit provide a preferred Timestral/SQL integration?
- Which exact Large 4 identifier and quotas apply to our credits?
- Is there a supplied dataset with real constraints, costs or action outcomes?

## Working together after selecting a project

Write the data contract, action contract, loss and comparator into the decision
log first. For each change, keep a short hypothesis, the experiment, its result
and whether we retained it. Add new concepts with [idea-template.md](idea-template.md)
rather than expanding the active project each time we find an interesting paper.

Before a feature enters the demo, verify it improves the intended task or makes
the evidence easier for the operator to understand. Preserve a clear stopping
point: one user, one decision, one complete run and one credible evaluation.
