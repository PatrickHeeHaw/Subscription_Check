"""
Subscription detection engine.

Strategy: group transactions by normalized merchant, then look at the
intervals between charges and the amount stability within each group to
decide (a) whether it's a recurring subscription, (b) its cadence, and
(c) a confidence score. This is deliberately rule-based / deterministic —
the LLM is used only for merchant name normalization and categorization
(see ai_service.py), never for the recurrence math itself, so results are
reproducible and auditable.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import mean, pstdev
from typing import Optional
import re

# ---- Cadence definitions: (label, nominal days, tolerance in days) ----
CADENCES = [
    ("weekly", 7, 2),
    ("biweekly", 14, 3),
    ("monthly", 30, 4),
    ("quarterly", 91, 7),
    ("semiannual", 182, 10),
    ("annual", 365, 14),
]

# Common noise to strip when normalizing a raw statement description into
# a merchant name, e.g. "NETFLIX.COM 8882000000 CA" -> "Netflix"
_NOISE_PATTERNS = [
    r"\d{3}-?\d{3}-?\d{4}",       # phone numbers
    r"#\d+",                      # store/location numbers
    r"\*\d+",                     # trailing reference numbers
    r"\b(inc|llc|ltd|co)\b\.?",   # legal suffixes
    r"\b[A-Z]{2}\b$",             # trailing two-letter state codes
    r"\bwww\.\S+\b",
    r"\.(com|net|org|io)\b",
]


def normalize_merchant(raw_description: str) -> str:
    """Cheap deterministic cleanup pass; run before/alongside any LLM-based
    normalization so we're not dependent on an API call for basic grouping."""
    text = raw_description.strip().upper()
    for pattern in _NOISE_PATTERNS:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE)
    text = re.sub(r"[^A-Z0-9 &']", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text.title()


@dataclass
class Transaction:
    id: str
    posted_date: date
    amount: float          # positive = money out (we work in absolute spend)
    raw_description: str
    normalized_merchant: str = ""


@dataclass
class DetectedSubscription:
    merchant: str
    cadence: str
    avg_amount: float
    last_amount: float
    first_charge_date: date
    last_charge_date: date
    next_expected_date: Optional[date]
    confidence: float
    status: str
    transaction_ids: list = field(default_factory=list)


def _classify_cadence(intervals: list[int]) -> tuple[Optional[str], float]:
    """Given day-gaps between consecutive charges, find the best-fit cadence
    and a 0-1 confidence score based on how tight the gaps cluster."""
    if not intervals:
        return None, 0.0

    avg_interval = mean(intervals)
    best_label, best_score = None, 0.0

    for label, nominal, tolerance in CADENCES:
        deviations = [abs(i - nominal) for i in intervals]
        within_tolerance = sum(1 for d in deviations if d <= tolerance) / len(deviations)
        # closeness of the average interval to the nominal cadence
        center_fit = max(0.0, 1 - abs(avg_interval - nominal) / nominal)
        score = 0.6 * within_tolerance + 0.4 * center_fit
        if score > best_score:
            best_label, best_score = label, score

    return best_label, round(best_score, 3)


def _amount_stability(amounts: list[float]) -> float:
    """1.0 = identical amount every time, decays as variance grows."""
    if len(amounts) < 2:
        return 0.5  # not enough data to judge, so don't fully reward or punish
    avg = mean(amounts)
    if avg == 0:
        return 0.0
    coefficient_of_variation = pstdev(amounts) / avg
    return max(0.0, 1 - min(coefficient_of_variation * 4, 1))


def detect_subscriptions(
    transactions: list[Transaction],
    min_occurrences: int = 2,
    confidence_threshold: float = 0.55,
    as_of: Optional[date] = None,
) -> list[DetectedSubscription]:
    """Main entry point: takes all of an account's outgoing transactions and
    returns the subset that look like recurring subscriptions."""
    as_of = as_of or date.today()

    groups: dict[str, list[Transaction]] = {}
    for txn in transactions:
        if txn.amount <= 0:
            continue  # only consider money going out
        merchant = txn.normalized_merchant or normalize_merchant(txn.raw_description)
        groups.setdefault(merchant, []).append(txn)

    results: list[DetectedSubscription] = []

    for merchant, txns in groups.items():
        if len(txns) < min_occurrences:
            continue

        txns.sort(key=lambda t: t.posted_date)
        dates = [t.posted_date for t in txns]
        amounts = [abs(t.amount) for t in txns]
        intervals = [(dates[i + 1] - dates[i]).days for i in range(len(dates) - 1)]

        cadence, cadence_confidence = _classify_cadence(intervals)
        if cadence is None:
            continue

        amount_confidence = _amount_stability(amounts)
        confidence = round(0.7 * cadence_confidence + 0.3 * amount_confidence, 3)

        if confidence < confidence_threshold:
            continue

        nominal_days = next(days for label, days, _tol in CADENCES if label == cadence)
        next_expected = dates[-1] + timedelta(days=nominal_days)

        # A subscription is "dormant" if we're well past when the next charge
        # should have landed — likely cancelled or the card was declined.
        tolerance = next(tol for label, _n, tol in CADENCES if label == cadence)
        status = "dormant" if (as_of - dates[-1]).days > nominal_days + tolerance * 2 else "active"

        # Flag a price change if the most recent charge deviates >10% from
        # the trailing average of prior charges.
        if len(amounts) >= 3 and amounts[:-1]:
            prior_avg = mean(amounts[:-1])
            if prior_avg > 0 and abs(amounts[-1] - prior_avg) / prior_avg > 0.10:
                status = "price_changed"

        results.append(
            DetectedSubscription(
                merchant=merchant,
                cadence=cadence,
                avg_amount=round(mean(amounts), 2),
                last_amount=amounts[-1],
                first_charge_date=dates[0],
                last_charge_date=dates[-1],
                next_expected_date=next_expected if status == "active" else None,
                confidence=confidence,
                status=status,
                transaction_ids=[t.id for t in txns],
            )
        )

    results.sort(key=lambda s: s.avg_amount, reverse=True)
    return results


def find_duplicate_categories(
    subscriptions: list[DetectedSubscription],
    category_lookup: dict[str, str],
) -> dict[str, list[DetectedSubscription]]:
    """Group active subscriptions by category and return groups with 2+
    services — a classic 'you have Netflix AND Hulu AND Max' savings flag."""
    by_category: dict[str, list[DetectedSubscription]] = {}
    for sub in subscriptions:
        if sub.status != "active":
            continue
        category = category_lookup.get(sub.merchant, "Uncategorized")
        by_category.setdefault(category, []).append(sub)
    return {cat: subs for cat, subs in by_category.items() if len(subs) > 1}


def estimate_annual_cost(subscriptions: list[DetectedSubscription]) -> float:
    """Rough annualized cost across all active subscriptions, used for the
    top-line 'you're spending $X/year on subscriptions' figure."""
    per_year = {
        "weekly": 52, "biweekly": 26, "monthly": 12,
        "quarterly": 4, "semiannual": 2, "annual": 1,
    }
    total = 0.0
    for sub in subscriptions:
        if sub.status == "active":
            total += sub.avg_amount * per_year.get(sub.cadence, 12)
    return round(total, 2)
