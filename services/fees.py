from decimal import Decimal

def calculate_fee(amount: Decimal, tiers: list[dict], enabled: bool = True) -> Decimal:
    """Tiers are admin-configurable: [{min_amount, max_amount, fee}]."""
    if not enabled:
        return Decimal("0")
    for tier in sorted(tiers, key=lambda x: Decimal(str(x["min_amount"]))):
        low = Decimal(str(tier["min_amount"]))
        high = None if tier.get("max_amount") is None else Decimal(str(tier["max_amount"]))
        if amount >= low and (high is None or amount <= high):
            return Decimal(str(tier["fee"]))
    return Decimal("0")
