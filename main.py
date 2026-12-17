import logging
from telegram.ext import Application
from config import settings
from handlers.start import register_start_handlers
from handlers.profile import register_profile_handlers
from handlers.admin import register_admin_handlers
from handlers.orders import register_order_handlers

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

def main():
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is missing. Set it in Render Environment.")
    app = Application.builder().token(settings.bot_token).build()
    register_start_handlers(app)
    register_profile_handlers(app)
    register_order_handlers(app)
    register_admin_handlers(app)
    logging.info("USDT Broker bot starting")
    app.run_polling(allowed_updates=["message", "callback_query"])

if __name__ == "__main__":
    main()
