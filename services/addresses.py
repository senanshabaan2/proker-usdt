"""Per-trade BEP20 address allocation design.

Use a reviewed HD-wallet provider with an offline-held xpub/watch-only service.
Never store seed phrases or private keys in this bot, GitHub, Render, or Supabase.
"""

def allocate_trade_address(derivation_index: int, address_provider):
    if derivation_index < 0:
        raise ValueError("Invalid derivation index")
    address = address_provider.derive_address(derivation_index)
    if not address:
        raise RuntimeError("Address provider returned no address")
    return address
