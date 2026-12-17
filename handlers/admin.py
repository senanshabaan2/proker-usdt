from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters
from supabase import create_client
from config import settings
from blockchain.monitor import inspect_bep20_address


def _db():
    if not settings.supabase_url or not settings.supabase_key:
        raise RuntimeError("إعدادات Supabase غير مكتملة في Render")
    return create_client(settings.supabase_url, settings.supabase_key)


def _is_admin(user_id: int) -> bool:
    if user_id in settings.admin_ids:
        return True
    try:
        return bool(_db().table("admins").select("telegram_id").eq("telegram_id", user_id).limit(1).execute().data)
    except Exception:
        return False

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update.effective_user.id):
        await update.effective_message.reply_text("غير مصرح لك بالدخول.")
        return
    keyboard = [
        [InlineKeyboardButton("⏳ العمليات المعلقة", callback_data="ops:pending")],
        [InlineKeyboardButton("🔎 فحص عنوان BEP20", callback_data="ops:check_address")],
        [InlineKeyboardButton("👛 ربط محفظة الاستلام", callback_data="ops:set_wallet")],
        [InlineKeyboardButton("ℹ️ تعليمات سحب الرصيد", callback_data="ops:sweep_info")],
    ]
    await update.effective_message.reply_text("لوحة الإدارة – إدارة العمليات والعناوين", reply_markup=InlineKeyboardMarkup(keyboard))

async def admin_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if not _is_admin(q.from_user.id):
        await q.edit_message_text("غير مصرح لك.")
        return
    action = q.data.split(":", 1)[1]
    try:
        db = _db()
        if action == "pending":
            rows = db.table("escrow_trades").select("id,order_id,buyer_telegram_id,seller_telegram_id,deposit_address,required_usdt,received_usdt,status,created_at").in_("status", ["awaiting_deposit", "awaiting_fiat_payment", "disputed"]).order("created_at", desc=True).limit(20).execute().data or []
            if not rows:
                await q.edit_message_text("لا توجد عمليات معلقة حالياً.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("رجوع", callback_data="ops:home")]]))
                return
            buttons = []
            for row in rows:
                short_id = str(row["id"])[:8]
                buttons.append([InlineKeyboardButton(f"{short_id} | {row.get('status')} | {row.get('received_usdt', 0)}/{row.get('required_usdt', 0)} USDT", callback_data=f"ops:detail:{row['id']}")])
            buttons.append([InlineKeyboardButton("رجوع", callback_data="ops:home")])
            await q.edit_message_text("العمليات المعلقة (آخر 20):", reply_markup=InlineKeyboardMarkup(buttons))
        elif action.startswith("detail:"):
            trade_id = action.split(":", 1)[1]
            row = db.table("escrow_trades").select("*").eq("id", trade_id).single().execute().data
            text = (f"العملية: {row['id']}\nالحالة: {row.get('status')}\nالعنوان: {row.get('deposit_address') or 'غير مخصص'}\n"
                    f"المطلوب: {row.get('required_usdt')} USDT\nالمستلم: {row.get('received_usdt')} USDT\n"
                    f"المشتري: {row.get('buyer_telegram_id')}\nالبائع: {row.get('seller_telegram_id')}\n"
                    f"حالة الإيداع: {row.get('deposit_status')}\nحالة الدفع النقدي: {row.get('fiat_payment_status')}\n"
                    f"النزاع: {row.get('dispute_status')}\nوقت الإنشاء: {row.get('created_at')}")
            buttons = []
            if row.get("status") in ("awaiting_deposit", "awaiting_fiat_payment"):
                buttons.append([InlineKeyboardButton("إلغاء العملية", callback_data=f"ops:cancel:{trade_id}")])
            buttons.append([InlineKeyboardButton("رجوع للقائمة", callback_data="ops:pending")])
            await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(buttons))
        elif action.startswith("cancel:"):
            trade_id = action.split(":", 1)[1]
            row = db.table("escrow_trades").select("status").eq("id", trade_id).single().execute().data
            if row.get("status") not in ("awaiting_deposit", "awaiting_fiat_payment"):
                await q.edit_message_text("لا يمكن إلغاء هذه العملية من هذه الحالة. العمليات المتنازع عليها أو التي وصلها رصيد تحتاج مراجعة يدوية.")
                return
            db.table("escrow_trades").update({"status": "cancelled", "deposit_status": "cancelled"}).eq("id", trade_id).execute()
            db.table("audit_log").insert({"actor_telegram_id": q.from_user.id, "action": "admin_cancel_trade", "entity_type": "escrow_trade", "entity_id": trade_id, "details": {"reason": "cancelled from admin panel"}}).execute()
            await q.edit_message_text("تم إلغاء العملية وتسجيل الإجراء في سجل الإدارة.")
        elif action == "check_address":
            context.user_data["awaiting_bep20_check"] = True
            await q.edit_message_text("أرسل عنوان BEP20 الذي تريد فحصه. الفحص للقراءة فقط ولن يرسل أي معاملة.")
        elif action == "set_wallet":
            context.user_data["awaiting_treasury_wallet"] = True
            await q.edit_message_text("أرسل عنوان محفظة الاستلام BEP20 التي تريد اعتمادها لسحب الأرصدة إليها. تحقق من العنوان والشبكة قبل الإرسال.")
        elif action == "sweep_info":
            await q.edit_message_text("يمكن فحص رصيد USDT وBNB على العنوان من هذه اللوحة. أما سحب USDT من عنوان الإيداع فيحتاج توقيعاً بمفتاح ذلك العنوان؛ عنوان xpub وحده لا يسمح بالسحب. لن نخزن seed phrase أو private keys في البوت أو Render أو Supabase. يجب ربط خدمة توقيع منفصلة وآمنة قبل تفعيل زر السحب.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("رجوع", callback_data="ops:home")]]))
        elif action == "home":
            keyboard = [[InlineKeyboardButton("⏳ العمليات المعلقة", callback_data="ops:pending")], [InlineKeyboardButton("🔎 فحص عنوان BEP20", callback_data="ops:check_address")], [InlineKeyboardButton("👛 ربط محفظة الاستلام", callback_data="ops:set_wallet")], [InlineKeyboardButton("ℹ️ تعليمات سحب الرصيد", callback_data="ops:sweep_info")]]
            await q.edit_message_text("لوحة الإدارة – إدارة العمليات والعناوين", reply_markup=InlineKeyboardMarkup(keyboard))
    except Exception as exc:
        await q.edit_message_text(f"تعذر تنفيذ الطلب: {str(exc)[:700]}")

async def set_order_setting(update: Update, context: ContextTypes.DEFAULT_TYPE, setting_key: str, prompt: str):
    if not _is_admin(update.effective_user.id):
        await update.effective_message.reply_text("غير مصرح لك.")
        return
    context.user_data["awaiting_order_setting"] = setting_key
    await update.effective_message.reply_text(prompt + "\nأرسل كل خيار في سطر مستقل. أرسل /cancel للإلغاء.")

async def set_order_notes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await set_order_setting(update, context, "order_notes", "إعداد ملاحظات الطلبات")

async def set_payment_methods(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await set_order_setting(update, context, "payment_methods", "إعداد طرق الدفع")

async def admin_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    setting_key = context.user_data.get("awaiting_order_setting")
    if setting_key:
        if not _is_admin(update.effective_user.id):
            context.user_data.pop("awaiting_order_setting", None)
            return
        values = [line.strip() for line in (update.effective_message.text or "").splitlines() if line.strip()]
        if not values:
            await update.effective_message.reply_text("لم يتم حفظ أي خيارات. أرسل سطراً واحداً على الأقل.")
            return
        try:
            _db().table("app_settings").upsert({"key": setting_key, "value": {"items": values}}).execute()
            _db().table("audit_log").insert({"actor_telegram_id": update.effective_user.id, "action": "update_" + setting_key, "entity_type": "app_setting", "entity_id": setting_key, "details": {"items": values}}).execute()
            context.user_data.pop("awaiting_order_setting", None)
            await update.effective_message.reply_text("تم حفظ الخيارات بنجاح.")
        except Exception as exc:
            await update.effective_message.reply_text(f"تعذر الحفظ: {str(exc)[:400]}")
        return
    waiting_check = context.user_data.get("awaiting_bep20_check")
    waiting_wallet = context.user_data.get("awaiting_treasury_wallet")
    if not (waiting_check or waiting_wallet):
        return
    if not _is_admin(update.effective_user.id):
        context.user_data.pop("awaiting_bep20_check", None)
        context.user_data.pop("awaiting_treasury_wallet", None)
        return
    address = (update.effective_message.text or "").strip()
    if waiting_wallet:
        context.user_data.pop("awaiting_treasury_wallet", None)
        try:
            from web3 import Web3
            if not Web3.is_address(address):
                raise ValueError("صيغة عنوان BEP20 غير صحيحة")
            checksum = Web3.to_checksum_address(address)
            _db().table("app_settings").upsert({"key": "treasury_wallet_address", "value": {"address": checksum}}).execute()
            _db().table("audit_log").insert({"actor_telegram_id": update.effective_user.id, "action": "set_treasury_wallet", "entity_type": "app_setting", "entity_id": "treasury_wallet_address", "details": {"address": checksum}}).execute()
            await update.effective_message.reply_text(f"تم حفظ محفظة الاستلام:\n{checksum}\n\nهذا يحدد وجهة الاستلام فقط؛ لا يفعّل التوقيع أو السحب التلقائي.")
        except Exception as exc:
            await update.effective_message.reply_text(f"تعذر حفظ العنوان: {str(exc)[:500]}")
        return
    context.user_data.pop("awaiting_bep20_check", None)
    try:
        result = inspect_bep20_address(address)
        await update.effective_message.reply_text(
            "نتيجة فحص BEP20 (قراءة فقط)\n"
            f"العنوان: {result['address']}\nUSDT: {result['usdt']:.8f}\nBNB للغاز: {result['bnb']:.8f}\n"
            f"آخر كتلة: {result['block']}\nعقد USDT: {result['contract']}\n\n"
            "الفحص لا يعني إمكانية السحب؛ السحب يحتاج توقيعاً آمناً منفصلاً."
        )
    except Exception as exc:
        await update.effective_message.reply_text(f"فشل الفحص: {str(exc)[:700]}")

def register_admin_handlers(app):
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CommandHandler("setordernotes", set_order_notes))
    app.add_handler(CommandHandler("setpaymentmethods", set_payment_methods))
    app.add_handler(CallbackQueryHandler(admin_callbacks, pattern=r"^ops:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, admin_text_input))
