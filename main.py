"""
FastAPI entry point.

Endpoints:
  POST /accounts/{account_id}/transactions/upload   -- CSV upload
  GET  /accounts/{account_id}/subscriptions          -- run/return detection
  GET  /accounts/{account_id}/insights/summary       -- AI plain-English summary
  GET  /accounts/{account_id}/insights/savings       -- AI savings suggestions

This is a scaffold: DB session handling below is simplified (raw asyncpg
pool) rather than a full ORM layer, so it's easy to swap in SQLAlchemy
later without changing the detection/AI logic.
"""

import csv
import io
from datetime import date, datetime

import asyncpg
from fastapi import FastAPI, UploadFile, HTTPException
from pydantic import BaseModel

from detection import Transaction, detect_subscriptions, normalize_merchant, estimate_annual_cost
import ai_service

app = FastAPI(title="Subscription & Spending Analyzer")

DB_DSN = "postgresql://user:password@localhost:5432/subscriptions"
pool: asyncpg.Pool | None = None


@app.on_event("startup")
async def startup():
    global pool
    pool = await asyncpg.create_pool(DB_DSN)


@app.on_event("shutdown")
async def shutdown():
    await pool.close()


class SubscriptionOut(BaseModel):
    merchant: str
    cadence: str
    avg_amount: float
    last_amount: float
    first_charge_date: date
    last_charge_date: date
    next_expected_date: date | None
    confidence: float
    status: str


@app.post("/accounts/{account_id}/transactions/upload")
async def upload_transactions(account_id: str, file: UploadFile):
    """Parse a CSV of transactions and store them. Expected columns:
    date, description, amount (negative for spend, positive for credit)."""
    if not file.filename.endswith(".csv"):
        raise HTTPException(400, "Only CSV upload is supported in this scaffold")

    raw = (await file.read()).decode("utf-8", errors="ignore")
    reader = csv.DictReader(io.StringIO(raw))

    rows = []
    for row in reader:
        try:
            posted_date = datetime.strptime(row["date"], "%Y-%m-%d").date()
            amount = float(row["amount"])
        except (KeyError, ValueError):
            continue  # skip malformed rows rather than fail the whole upload
        merchant = normalize_merchant(row["description"])
        rows.append((account_id, posted_date, amount, row["description"], merchant))

    if not rows:
        raise HTTPException(422, "No valid rows found in file")

    async with pool.acquire() as conn:
        await conn.executemany(
            """
            INSERT INTO transactions
                (account_id, posted_date, amount, raw_description, normalized_merchant, external_id)
            VALUES ($1, $2, $3, $4, $5, md5($2::text || $3::text || $4))
            ON CONFLICT (account_id, external_id) DO NOTHING
            """,
            rows,
        )

    return {"inserted": len(rows)}


@app.get("/accounts/{account_id}/subscriptions", response_model=list[SubscriptionOut])
async def get_subscriptions(account_id: str):
    async with pool.acquire() as conn:
        records = await conn.fetch(
            "SELECT id, posted_date, amount, raw_description, normalized_merchant "
            "FROM transactions WHERE account_id = $1 AND amount > 0",
            account_id,
        )

    txns = [
        Transaction(
            id=str(r["id"]),
            posted_date=r["posted_date"],
            amount=float(r["amount"]),
            raw_description=r["raw_description"],
            normalized_merchant=r["normalized_merchant"] or "",
        )
        for r in records
    ]

    detected = detect_subscriptions(txns)

    # Persist detected subscriptions (upsert by account + merchant + cadence)
    async with pool.acquire() as conn:
        for sub in detected:
            await conn.execute(
                """
                INSERT INTO subscriptions
                    (account_id, merchant, cadence, avg_amount, last_amount,
                     first_charge_date, last_charge_date, next_expected_date,
                     confidence, status)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
                ON CONFLICT DO NOTHING
                """,
                account_id, sub.merchant, sub.cadence, sub.avg_amount, sub.last_amount,
                sub.first_charge_date, sub.last_charge_date, sub.next_expected_date,
                sub.confidence, sub.status,
            )

    return [SubscriptionOut(**vars(s)) for s in detected]


@app.get("/accounts/{account_id}/insights/summary")
async def get_summary(account_id: str):
    subs = await get_subscriptions(account_id)
    active = [s for s in subs if s.status == "active"]
    per_year = {"weekly": 52, "biweekly": 26, "monthly": 12, "quarterly": 4, "semiannual": 2, "annual": 1}
    stats = {
        "active_subscription_count": len(active),
        "estimated_annual_cost": round(sum(s.avg_amount * per_year.get(s.cadence, 12) for s in active), 2),
        "top_merchants": sorted(
            [{"merchant": s.merchant, "amount": s.avg_amount} for s in active],
            key=lambda x: x["amount"], reverse=True,
        )[:5],
    }
    summary_text = ai_service.generate_monthly_summary(stats)
    return {"stats": stats, "summary": summary_text}


@app.get("/accounts/{account_id}/insights/savings")
async def get_savings(account_id: str):
    subs = await get_subscriptions(account_id)
    suggestions = ai_service.suggest_savings([s.dict() for s in subs])
    return {"suggestions": suggestions}
