from telegram import Update
from telegram.ext import CommandHandler, ContextTypes

def register_profile_handlers(app):
    app.add_handler(CommandHandler("profile", profile))

async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await update.effective_message.reply_text(
        f"الملف الشخصي\nالمعرف: {user.id}\nالاسم: {user.full_name}\n"
        "التوثيق: غير موثق\nتوثيق شام كاش: غير موثق"
    )
