# GridFlex web API (contract for the frontend)

Served by `api/server.py` (Starlette + Uvicorn) at http://127.0.0.1:8600. The same server
serves `web/` at `/` (`/` → `web/index.html`, every other file by path, e.g. `/app.js`).
All times are ISO 8601 UTC strings; the UI shows Paris time (Europe/Paris). Money in €,
prices in €/MWh. Errors: HTTP 4xx/5xx with `{"error": "..."}`. Never invent values: when a
field is null, show an explicit "unavailable" state.

## GET /api/status
```json
{"now":"2026-12-05T13:00:00+00:00","zones":["AT","BE",...,"FR",...],"default_zone":"FR",
 "model":"mistralai/Timestral-209M","store":"clickhouse",
 "services":{"clickhouse":true,"mistral":true,"langfuse":true}}
```

## GET /api/market?zone=FR&as_of=&hours=72
`as_of` empty = live (current hour). Returns the price path the planner would use.
```json
{"zone":"FR","as_of":"...","replay":false,"published_until":"2026-12-06T22:00:00+00:00",
 "model":"mistralai/Timestral-209M",
 "rows":[{"t":"...","kind":"past","p50":231.0,"p10":null,"p90":null,"actual":null},
         {"t":"...","kind":"published","p10":250.1,"p50":250.1,"p90":250.1,"actual":null},
         {"t":"...","kind":"forecast","p10":180.2,"p50":201.3,"p90":240.9,"actual":null}]}
```
`kind`: `past` (48 h before as_of), `published` (known future hours), `forecast`
(Timestral). In replay, `actual` holds the price that really cleared (for past/forecast
rows after as_of), so the UI can overlay "what actually happened".

## POST /api/plan  (runs the multi-agent orchestrator; 15–40 s)
Body: `{"session":"s-abc","message":"...","zone":"FR","as_of":null,
        "risk":"Cheapest","idle_cost":0}`
`risk` ∈ "Cheapest" | "Cheapest with buffer" | "Safest (p90)". Same `session` keeps the
conversation (e.g. reply "Yes, proceed." after the critic asks).
Returns the **session state** (also from `GET /api/session/{session}`):
```json
{"session":"s-abc","zone":"FR","as_of":"...","replay":false,
 "chat":[{"role":"user","content":"..."},{"role":"assistant","content":"..."}],
 "reply":"last assistant reply",
 "turn":{"cost_usd":0.041,"latency_s":24.3,"trace_url":"https://cloud.langfuse.com/...",
         "steps":[{"agent":"Forecast agent","tool":"forecast_prices","ok":true,"ms":820,
                   "summary":"13 published h + 59 forecast h, Timestral-209M"},
                  {"agent":"Scheduling agent","tool":"compare_schedules","ok":true,"ms":310,
                   "summary":"fine-tune: 6 options"},
                  {"agent":"Risk critic","tool":"review_plan","ok":true,"ms":900,
                   "summary":"Cheapest: ok"},
                  {"agent":"Drafter","tool":"draft_proposal","ok":true,"ms":40,
                   "summary":"fine-tune → prop-1a2b3c"}]},
 "market":{ ...same object as GET /api/market... },
 "jobs":[{"name":"fine-tune","duration_hours":12,"power_kw":300,
          "earliest_start":"...","deadline":"...","max_chunks":3,
          "blackouts":[["...","..."]],"after":null,"idle_cost":0,"color":0}],
 "plans":{"fine-tune":[{"option":"Run now","policy":"run_now","when":"Sat 05 Dec 14:00–02:00",
          "chunks":[["...","..."]],"expected_eur_mwh":283.9,"p90_eur_mwh":283.9,
          "expected_eur":1022.0,"p90_eur":1022.0,"vs_run_now_pct":0.0,"saving_eur":0.0,
          "idle_eur":null,"net_eur":null,"gco2_kwh":47.6,"note":"","chosen":false}, ...]},
 "proposals":[{"proposal_id":"prop-1a2b3c","job":"fine-tune","option":"Cheapest",
          "chunks":[["...","..."]],"when":"Sun 06 Dec 02:00–09:00 + ...",
          "expected_eur":725.0,"p90_eur":865.0,"run_now_eur":1022.0,"saving_eur":297.0,
          "status":"proposed","rationale":"...","job_spec":"# fine-tune ...\nsbatch ...",
          "review":{"verdict":"ok","concerns":[],"question":null,"critique":"...",
                    "deadline_respected":true,"blackouts_respected":true,
                    "dependency_respected":null,"idle_hardware_eur":null,
                    "relative_spread":0.5,"share_of_hours_forecast":1.0}}]}
```
`color` is the job's index (0..3) → `--job-a..--job-d`. `status` ∈ proposed | approved |
executed | rejected | expired | superseded. Show "executed" only when the API says so.

## POST /api/replan  (no LLM; deterministic re-plan of one edited job; <2 s)
Body: `{"session":"s-abc","risk":"Cheapest","confirm":false,
        "job":{"name":"fine-tune","duration_hours":12,"power_kw":300,
               "deadline":"2026-12-07T05:00","earliest_start":null,"max_chunks":3,
               "blackouts":[["2026-12-06T14:00","2026-12-06T17:00"]],"after":null,
               "idle_cost":0}}`
Times without offset are Paris time. Picks the option from `risk` (with an idle cost, the
lowest net cost). If the critic says `ask_human` and `confirm` is false, nothing is drafted
and the response's `pending_review` holds the critic's question; resend with
`"confirm":true` after the user agrees. Returns the session state (+ `pending_review`).

## Proposals and approval (human only)
- `GET /api/proposals` → `[{"proposal_id","created_at","job","option","when","unit",
  "expected_total","run_now_total","status","rationale","trace_id"}]` newest first.
- `GET /api/proposals/{id}/events` → `[{"at","event","actor","note"}]` oldest first.
- `POST /api/proposals/{id}/approve` body `{"reviewer":"Walid","note":""}` →
  `{"proposal_id","status":"executed"}`; 400 `{"error":...}` if the reviewer is empty, the
  proposal is not pending, or its first hour has started.
- `POST /api/proposals/{id}/reject` same body → `{"status":"rejected"}`.

## GET /api/evidence
```json
{"backtest":{...artifacts/gridflex-backtest.json: policies{run_now,night_habit,published_only,
             published_plus_naive,published_plus_timestral,oracle}{eur_mwh,vs_run_now_pct,
             vs_published_only_pct,oracle_saving_captured_pct}, timestral_vs_published_only,
             forecast_tail{timestral_mae,seasonal_naive_mae,p10_p90_coverage}, period, job, model},
 "backtest_28m":{...}|null, "spring":{...}|null,
 "holdout":{"issued_at":"2026-12-05T10:01:08+00:00",
            "rows":[{"zone":"FR","hours":24,"timestral_mae":25.4,"naive_mae":19.4,"coverage":1.0}],
            "fr":[{"t":"...","p10":..,"p50":..,"p90":..,"naive":..,"actual":..}]}|null,
 "evals":{"run_name":"gridflex-20261205-1346","experiment_url":"https://...",
          "run":{"mean_all_checks_passed":1.0,"total_cost_usd":0.30,...},
          "items":[...per scenario...]}|null}
```

## GET /api/zones?hours=48
```json
{"as_of":"...","zones":[{"zone":"FR","published_until":"...",
   "rows":[{"t":"...","kind":"published","p50":250.1},{"t":"...","kind":"forecast","p50":201.3}]}]}
```
