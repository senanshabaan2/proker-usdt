"""Admin authorization. ADMIN_IDS in Render defines the permanent owner(s)."""
from config import settings

def is_owner(telegram_id: int) -> bool:
    return telegram_id in settings.admin_ids

def can_manage_admins(telegram_id: int, db_admin_ids: set[int]) -> bool:
    return is_owner(telegram_id)

def is_admin(telegram_id: int, db_admin_ids: set[int]) -> bool:
    return is_owner(telegram_id) or telegram_id in db_admin_ids
