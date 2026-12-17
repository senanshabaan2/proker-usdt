from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import CommandHandler, ContextTypes

def register_start_handlers(app):
    app.add_handler(CommandHandler("start", start))

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("شراء USDT", callback_data="trade:new:buy"),
         InlineKeyboardButton("بيع USDT", callback_data="trade:new:sell")],
        [InlineKeyboardButton("ملفي الشخصي", callback_data="profile:home"),
         InlineKeyboardButton("طلباتي", callback_data="orders:mine")],
    ]
    await update.effective_message.reply_text(
        "مرحباً بك في وسيط USDT.\nاختر الخدمة المطلوبة:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )
