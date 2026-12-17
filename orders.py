import logging
from decimal import Decimal, InvalidOperation
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import CallbackQueryHandler, MessageHandler, ContextTypes, filters
from supabase import create_client
from config import settings

log = logging.getLogger(__name__)
DEFAULT_METHODS = ["شام كاش – ليرة سورية", "شام كاش – دولار", "سيرياتل كاش"]
DEFAULT_NOTES = ["بدون ملاحظات"]

def _db():
    if not settings.supabase_url or not settings.supabase_key:
        raise RuntimeError("إعدادات Supabase غير مكتملة في Render")
    return create_client(settings.supabase_url, settings.supabase_key)

def _setting(key, default):
    try:
        row = _db().table("app_settings").select("value").eq("key", key).maybe_single().execute().data
        if row and row.get("value") is not None:
            value = row["value"]
            return value.get("items", default) if isinstance(value, dict) else value
    except Exception:
        log.exception("Could not read setting %s", key)
    return default

def _save_profile(user):
    _db().table("profiles").upsert({"telegram_id": user.id, "username": user.username, "display_name": user.full_name}).execute()

def _menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("شراء USDT", callback_data="trade:new:buy"), InlineKeyboardButton("بيع USDT", callback_data="trade:new:sell")],
        [InlineKeyboardButton("ملفي الشخصي", callback_data="profile:home"), InlineKeyboardButton("طلباتي", callback_data="orders:mine")],
    ])

async def begin_order(update, context, side):
    try:
        _save_profile(update.effective_user)
    except Exception as exc:
        await update.effective_message.reply_text(f"تعذر بدء الطلب: {str(exc)[:250]}")
        return
    context.user_data["new_order"] = {"side": side, "step": "price"}
    await update.effective_message.reply_text(
        f"إنشاء طلب {'شراء' if side == 'buy' else 'بيع'} USDT\n\nأولاً: أرسل سعر 1 USDT بالعملة التي ستدفع/تستلم بها.\nمثال: 15000"
    )

async def order_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    if data.startswith("trade:new:"):
        await begin_order(update, context, data.rsplit(":", 1)[1]); return
    if data.startswith("order:pickmethod:"):
        methods = context.user_data.get("order_methods", [])
        idx = int(data.rsplit(":", 1)[1])
        if idx >= len(methods):
            await q.edit_message_text("انتهت صلاحية الاختيار. ابدأ الطلب من جديد."); return
        context.user_data["new_order"]["payment_method"] = methods[idx]
        context.user_data["new_order"]["step"] = "negotiable"
        await q.edit_message_text("هل تقبل التفاوض على السعر؟", reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("مع تفاوض", callback_data="order:neg:yes"), InlineKeyboardButton("بدون تفاوض", callback_data="order:neg:no")]
        ])); return
    if data.startswith("order:neg:"):
        order = context.user_data.get("new_order")
        if not order:
            await q.edit_message_text("لا يوجد طلب قيد الإنشاء. ابدأ من جديد."); return
        order["negotiable"] = data.endswith("yes")
        notes = _setting("order_notes", DEFAULT_NOTES)
        if not isinstance(notes, list) or not notes: notes = DEFAULT_NOTES
        context.user_data["order_notes"] = notes
        buttons = [[InlineKeyboardButton(str(note)[:60], callback_data=f"order:note:{i}")] for i, note in enumerate(notes)]
        buttons.append([InlineKeyboardButton("بدون ملاحظات", callback_data="order:note:none")])
        await q.edit_message_text("اختر الملاحظات المتاحة لهذا الطلب:", reply_markup=InlineKeyboardMarkup(buttons)); return
    if data.startswith("order:note:"):
        order = context.user_data.get("new_order")
        if not order:
            await q.edit_message_text("لا يوجد طلب قيد الإنشاء. ابدأ من جديد."); return
        choice = data.split(":", 2)[2]
        notes = context.user_data.get("order_notes", DEFAULT_NOTES)
        order["note"] = "" if choice == "none" else str(notes[int(choice)])
        await _publish_order(q, context); return
    if data.startswith("market:"):
        await _market_action(q, context); return
    if data == "orders:mine":
        try:
            rows = _db().table("orders").select("id,side,price_per_usdt,min_usdt,max_usdt,status,created_at").eq("creator_telegram_id", q.from_user.id).order("created_at", desc=True).limit(10).execute().data or []
            if not rows:
                await q.edit_message_text("ليس لديك طلبات منشورة حالياً.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("رجوع", callback_data="menu:home")]])); return
            lines = ["آخر طلباتك:"]
            for row in rows:
                lines.append(f"• {str(row['id'])[:8]} | {row.get('side')} | {row.get('min_usdt')}-{row.get('max_usdt')} USDT | السعر {row.get('price_per_usdt')} | {row.get('status')}")
            await q.edit_message_text("\n".join(lines), reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("رجوع", callback_data="menu:home")]]))
        except Exception as exc:
            await q.edit_message_text(f"تعذر عرض الطلبات: {str(exc)[:300]}")
        return
    if data == "menu:home":
        await q.edit_message_text("اختر الخدمة المطلوبة:", reply_markup=_menu())

async def _publish_order(q, context):
    order = context.user_data.get("new_order")
    if not order:
        await q.edit_message_text("انتهت جلسة إنشاء الطلب. ابدأ من جديد."); return
    try:
        user = q.from_user
        _save_profile(user)
        payload = {
            "creator_telegram_id": user.id, "side": order["side"],
            "price_per_usdt": str(order["price"]), "min_usdt": str(order["min"]), "max_usdt": str(order["max"]),
            "payment_method": order["payment_method"], "negotiable": bool(order["negotiable"]),
            "note": order.get("note", ""), "fiat_currency": "USD" if "دولار" in order["payment_method"] else "SYP",
            "usdt_amount": str(order["max"]), "fiat_amount": str(Decimal(order["price"]) * Decimal(order["max"])), "status": "open"
        }
        saved = _db().table("orders").insert(payload).execute().data
        if not saved: raise RuntimeError("لم تُرجع قاعدة البيانات الطلب بعد الحفظ")
        row = saved[0]; order_id = row["id"]
        title = "طلب شراء USDT" if order["side"] == "buy" else "طلب بيع USDT"
        response_label = "بيع وتصفح عروض" if order["side"] == "buy" else "شراء وتصفح عروض"
        body = (f"📣 {title}\n\n💵 السعر: {order['price']} لكل 1 USDT\n"
                f"📉 أقل كمية: {order['min']} USDT\n📈 أكبر كمية: {order['max']} USDT\n"
                f"💳 طريقة الدفع: {order['payment_method']}\n🤝 التفاوض: {'متاح' if order['negotiable'] else 'غير متاح'}\n"
                f"📝 ملاحظات: {order.get('note') or 'لا يوجد'}\n👤 صاحب الطلب: {user.full_name}\n🆔 رقم الطلب: {str(order_id)[:8]}\n\n"
                "يرجى عدم إرسال الأموال خارج آلية الوساطة المعتمدة.")
        buttons = [[InlineKeyboardButton(response_label, callback_data=f"market:respond:{order_id}")]]
        if order["negotiable"]: buttons.append([InlineKeyboardButton("💬 التفاوض", callback_data=f"market:negotiate:{order_id}")])
        channel = _setting("orders_channel_id", settings.orders_channel_id)
        if isinstance(channel, dict): channel = channel.get("value") or channel.get("channel_id") or ""
        if not channel: raise RuntimeError("لم يتم تحديد قناة الطلبات: اضبط ORDERS_CHANNEL_ID في Render")
        msg = await context.bot.send_message(chat_id=str(channel), text=body, reply_markup=InlineKeyboardMarkup(buttons))
        _db().table("orders").update({"channel_message_id": msg.message_id, "channel_id": str(channel)}).eq("id", order_id).execute()
        context.user_data.pop("new_order", None)
        await q.edit_message_text("✅ تم نشر طلبك تلقائياً في قناة الطلبات.", reply_markup=_menu())
    except Exception as exc:
        log.exception("Order publishing failed")
        await q.edit_message_text(f"تعذر نشر الطلب: {str(exc)[:500]}\nراجع طلباتك قبل إعادة المحاولة.")

async def _market_action(q, context):
    _, action, order_id = q.data.split(":", 2)
    try:
        row = _db().table("orders").select("*").eq("id", order_id).single().execute().data
        if row.get("status") != "open":
            await q.answer("هذا الطلب لم يعد متاحاً.", show_alert=True); return
        if int(row["creator_telegram_id"]) == q.from_user.id:
            await q.answer("لا يمكنك التفاعل مع طلبك الخاص.", show_alert=True); return
        if action == "respond":
            opposite_side = "sell" if row["side"] == "buy" else "buy"
            offers = (_db().table("orders").select("id,creator_telegram_id,side,price_per_usdt,min_usdt,max_usdt,payment_method,negotiable,note")
                      .eq("status", "open").eq("side", opposite_side).neq("creator_telegram_id", q.from_user.id)
                      .order("created_at", desc=True).limit(10).execute().data or [])
            if not offers:
                await context.bot.send_message(chat_id=q.from_user.id, text="لا توجد عروض مقابلة منشورة حالياً. حاول لاحقاً.")
            else:
                for offer in offers:
                    if str(offer["id"]) == str(order_id):
                        continue
                    caption = (f"عرض {'بيع' if offer['side'] == 'sell' else 'شراء'} USDT\n"
                               f"السعر: {offer.get('price_per_usdt')} لكل USDT\n"
                               f"الكمية: {offer.get('min_usdt')} - {offer.get('max_usdt')} USDT\n"
                               f"الدفع: {offer.get('payment_method')}\n"
                               f"التفاوض: {'متاح' if offer.get('negotiable') else 'غير متاح'}\n"
                               f"ملاحظات: {offer.get('note') or 'لا يوجد'}\nرقم العرض: {str(offer['id'])[:8]}")
                    buttons = [[InlineKeyboardButton("إبداء اهتمام", callback_data=f"market:interest:{offer['id']}")]]
                    if offer.get("negotiable"):
                        buttons.append([InlineKeyboardButton("التفاوض", callback_data=f"market:negotiate:{offer['id']}")])
                    await context.bot.send_message(chat_id=q.from_user.id, text=caption, reply_markup=InlineKeyboardMarkup(buttons))
            await q.answer("أرسلت لك العروض المتاحة في الخاص.", show_alert=True)
            return
        await context.bot.send_message(chat_id=int(row["creator_telegram_id"]),
            text=f"📩 {'طلب تفاوض' if action == 'negotiate' else 'اهتمام بعرضك'}\nالطلب: {str(order_id)[:8]}\n"
                 f"من: {q.from_user.full_name}\nالمعرف: {q.from_user.id}\nاسم المستخدم: @{q.from_user.username or 'غير متوفر'}")
        await q.answer("تم إرسال إشعار لصاحب العرض.", show_alert=True)
    except Exception:
        log.exception("Market action failed")
        await q.answer("تعذر تنفيذ الطلب حالياً.", show_alert=True)

async def order_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    order = context.user_data.get("new_order")
    if not order: return
    text = (update.effective_message.text or "").strip().replace(",", ".")
    step = order.get("step")
    try:
        if step == "price":
            value = Decimal(text)
            if value <= 0: raise ValueError()
            order["price"] = value; order["step"] = "min"
            await update.effective_message.reply_text("ثانياً: أرسل أقل كمية USDT تقبلها في الطلب.")
        elif step == "min":
            value = Decimal(text)
            if value <= 0: raise ValueError()
            order["min"] = value; order["step"] = "max"
            await update.effective_message.reply_text("ثالثاً: أرسل أكبر كمية USDT تقبلها في الطلب.")
        elif step == "max":
            value = Decimal(text)
            if value < order["min"]: raise ValueError()
            order["max"] = value
            methods = _setting("payment_methods", DEFAULT_METHODS)
            if not isinstance(methods, list) or not methods: methods = DEFAULT_METHODS
            context.user_data["order_methods"] = methods; order["step"] = "method"
            buttons = [[InlineKeyboardButton(str(m)[:60], callback_data=f"order:pickmethod:{i}")] for i, m in enumerate(methods)]
            await update.effective_message.reply_text("رابعاً: اختر طريقة الدفع:", reply_markup=InlineKeyboardMarkup(buttons))
        else:
            await update.effective_message.reply_text("تابع الاختيار من الأزرار الظاهرة.")
    except (InvalidOperation, ValueError):
        prompts = {"price": "أرسل سعراً رقمياً أكبر من صفر.", "min": "أرسل أقل كمية رقمية أكبر من صفر.", "max": "يجب أن تكون أكبر كمية مساوية أو أكبر من أقل كمية."}
        await update.effective_message.reply_text(prompts.get(step, "القيمة غير صحيحة."))
    except Exception as exc:
        await update.effective_message.reply_text(f"حدث خطأ: {str(exc)[:250]}")

def register_order_handlers(app):
    app.add_handler(CallbackQueryHandler(order_callbacks, pattern=r"^(trade:new:|order:|market:|orders:mine$|menu:home$)"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, order_text), group=1)
