from datetime import datetime, timedelta, timezone

DEPOSIT_WINDOW = timedelta(minutes=15)

def deposit_deadline(accepted_at: datetime) -> datetime:
    return accepted_at.astimezone(timezone.utc) + DEPOSIT_WINDOW

def should_expire(now: datetime, deadline: datetime, confirmed_amount, required_amount) -> bool:
    # Never expire an order with a detected pending/confirmed matching deposit.
    return now.astimezone(timezone.utc) >= deadline and confirmed_amount < required_amount
