import os
from dataclasses import dataclass

@dataclass(frozen=True)
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    supabase_url: str = os.getenv("SUPABASE_URL", "")
    supabase_key: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    admin_ids: tuple = tuple(int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit())
    orders_channel_id: str = os.getenv("ORDERS_CHANNEL_ID", "")
    bsc_rpc_url: str = os.getenv("BSC_RPC_URL", "")
    usdt_bep20_contract: str = os.getenv("USDT_BEP20_CONTRACT", "")
    confirmations_required: int = int(os.getenv("BSC_CONFIRMATIONS_REQUIRED", "15"))
    deposit_timeout_minutes: int = 15

settings = Settings()
