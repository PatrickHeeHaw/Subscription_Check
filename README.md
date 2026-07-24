# AI Subscription & Spending Analyzer — scaffold

## Structure
```
backend/
  schema.sql       PostgreSQL schema (users, accounts, transactions, subscriptions, insights)
  detection.py      Deterministic recurrence-detection algorithm (no LLM in the math path)
  ai_service.py     OpenAI calls: merchant normalization, plain-English summaries, savings suggestions
  main.py           FastAPI app: upload CSV, run detection, serve insights
frontend/
  Dashboard.jsx     React dashboard (subscription list, category chart, duplicate-service alert)
```

## Design decisions
- **Detection is rule-based, not LLM-based.** `detection.py` groups transactions by merchant,
  measures the gaps between charges against known cadences (weekly/monthly/quarterly/annual),
  and scores confidence from cadence-fit + amount-stability. This keeps results deterministic,
  auditable, and free of per-transaction API costs. The LLM is used only where it adds real
  value: cleaning up noisy merchant strings and phrasing summaries from numbers you already computed.
- **Structured outputs everywhere the AI touches data.** `ai_service.py` uses OpenAI's
  `json_schema` response format so the app never has to regex-parse a paragraph.
- **Price-hike and duplicate-service detection** are handled as explicit, testable rules
  (`detection.py::detect_subscriptions` status logic, `find_duplicate_categories`) rather than
  left to the model to "notice."

## Next steps to make this real
1. Swap the raw `asyncpg` pool in `main.py` for SQLAlchemy + Alembic migrations if the schema will evolve.
2. Add Plaid (or similar) as a second ingestion path alongside CSV upload.
3. Wire `Dashboard.jsx` to the live `/accounts/{id}/subscriptions` and `/insights/*` endpoints
   (currently using sample data so it renders standalone).
4. Add auth (the `users` table exists but nothing enforces it yet).
5. Cache `ai_service` calls per merchant so repeat uploads don't re-spend API calls on merchants already categorized.
