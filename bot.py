import os, re, time, base64, threading, telebot, requests
from urllib.parse import quote
from http.server import HTTPServer, BaseHTTPRequestHandler
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice

BOT_TOKEN, API_KEY = os.environ.get('BOT_TOKEN'), os.environ.get('GEMINI_KEY')
PAY_INFO = "محفظة urpay (يورباي)\nالاسم: علي آل رجب\nرقم الجوال: 0502363030\nالآيبان: SA5980201711181222121010\nالمبلغ: 19 ريال"
bot = telebot.TeleBot(BOT_TOKEN)
BOT_USER = bot.get_me().username
START_TIME, ADMIN_ID, STARS_PRICE, SAR_PRICE = time.time(), None, 150, 19
FREE_USES, BONUS_USES, REFERRED_BY, PAID_USERS, USER_LANG, WAIT_RECEIPT = {}, {}, {}, set(), {}, set()

class H(BaseHTTPRequestHandler):
    def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b"OK")

threading.Thread(target=lambda: HTTPServer(("0.0.0.0", int(os.environ.get("PORT", 8080))), H).serve_forever(), daemon=True).start()

PROMPT_AR = "أنت خبير فحص سيارات وميكانيكي محترف في السعودية. حلل تقرير فحص السيارة أو الصورة أو كود العطل باختصار ووضوح باللهجة السعودية بدون استخدام علامات النجوم ** نهائياً، ورتبه في:\n1. 🔍 ملخص الأعطال\n2. ⚠️ درجة الخطورة\n3. 💰 تكلفة الإصلاح التقريبية في الورش السعودية (بالريال)\n4. 🤝 القرار ونصيحة التفاوض وكم تطلب خصم"
PROMPT_EN = "You are an expert car mechanic in Saudi Arabia. Analyze the car inspection report, photo, or OBD code concisely without using asterisks ** anywhere, structured into:\n1. 🔍 Detected Faults\n2. ⚠️ Severity Level\n3. 💰 Estimated Repair Cost in Saudi Workshops (SAR)\n4. 🤝 Buying Verdict & Discount Tip"

def clean_text(txt):
    return re.sub(r'\n{3,}', '\n\n', txt.replace("**", "").replace("###", "").replace("##", "")).strip()[:3500]

def get_lang(uid, text=""):
    return USER_LANG[uid] if uid in USER_LANG else ('ar' if (not text or any('\u0600' <= c <= '\u06FF' for c in text)) else 'en')

def call_groq(messages, is_vision=False, max_tok=650):
    key = "".join(str(API_KEY or "").split())
    u_models = base64.b64decode("aHR0cHM6Ly9hcGkuZ3JvcS5jb20vb3BlbmFpL3YxL21vZGVscw==").decode()
    u_chat = base64.b64decode("aHR0cHM6Ly9hcGkuZ3JvcS5jb20vb3BlbmFpL3YxL2NoYXQvY29tcGxldGlvbnM=").decode()
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    try:
        ids = [m["id"] for m in requests.get(u_models, headers=headers, timeout=10).json().get("data", []) if not any(x in m["id"] for x in ["whisper", "guard", "tts", "embed"])]
    except Exception:
        ids = ["llama-3.2-11b-vision-preview", "llama-3.1-8b-instant"]
    if is_vision:
        vis = [i for i in ids if any(x in i for x in ["vision", "scout", "maverick", "vl", "pixtral", "4o", "gemini"])]
        for m in (vis + [i for i in ids if i not in vis])[:6]:
            r = requests.post(u_chat, headers=headers, json={"model": m, "messages": messages, "max_tokens": max_tok}, timeout=30).json()
            if "choices" in r: return clean_text(r["choices"][0]["message"]["content"])
        return None
    txt_m = ([i for i in ids if any(x in i for x in ["70b", "llama", "qwen"])] or ids)[0]
    r = requests.post(u_chat, headers=headers, json={"model": txt_m, "messages": messages, "max_tokens": max_tok}, timeout=30).json()
    return clean_text(r["choices"][0]["message"]["content"]) if "choices" in r else f"⚠️ خطأ: {r.get('error', {}).get('message', str(r))}"

def ask_ai(uid, text_input="", img_bytes=None):
    lang = get_lang(uid, text_input)
    prompt = PROMPT_AR if lang == 'ar' else PROMPT_EN
    if img_bytes:
        b64 = base64.b64encode(img_bytes).decode()
        res = call_groq([{"role": "user", "content": [{"type": "text", "text": prompt + ("\n" + text_input if text_input else "")}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]}], is_vision=True)
        return res if res else ("⚠️ تعذر قراءة الصورة حالياً." if lang == 'ar' else "⚠️ Could not read image.")
    return call_groq([{"role": "user", "content": prompt + "\n\nبيانات الفحص:\n" + text_input}], is_vision=False)

def verify_receipt(img_bytes):
    b64 = base64.b64encode(img_bytes).decode()
    q = f"أنت مدقق إيصالات بنكية في السعودية. افحص هذه الصورة بدقة: هل هي إيصال تحويل بنكي أو urpay حقيقي وناجح يطابق المستفيد (علي آل رجب أو 0502363030 أو SA5980201711181222121010) والمبلغ ({SAR_PRICE} ريال)؟ أجب بكلمة APPROVED فقط في أول السطر إذا كان صحيحاً وناجحاً، أو REJECTED مع السبب المختصر."
    res = call_groq([{"role": "user", "content": [{"type": "text", "text": q}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]}], is_vision=True, max_tok=150)
    return res or "REJECTED تعذر فحص الإيصال"

def get_ref_url(uid): return f"{base64.b64decode('aHR0cHM6Ly90Lm1lLw==').decode()}{BOT_USER}?start=ref_{uid}"

def share_markup(uid, lang):
    ref, st = quote(get_ref_url(uid), safe=""), quote("جرب بوت فاحص تقارير السيارات الذكي باللهجة السعودية" if lang == 'ar' else "Try Smart Car Inspection AI Bot", safe="")
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton("📤 شارك البوت واكسب فحص مجاني" if lang == 'ar' else "📤 Share & Earn Free Scan", url=f"{base64.b64decode('aHR0cHM6Ly90Lm1lL3NoYXJlL3VybD91cmw9').decode()}{ref}&text={st}"))
    return mk

def can_use(uid):
    if uid == ADMIN_ID or uid in PAID_USERS: return True
    if FREE_USES.get(uid, 0) < 1 + BONUS_USES.get(uid, 0):
        FREE_USES[uid] = FREE_USES.get(uid, 0) + 1; return True
    return False

def send_paywall(chat_id, uid):
    lang, raw_ref = get_lang(uid), get_ref_url(uid)
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton(f"💳 تحويل urpay / بنكي ({SAR_PRICE} ريال)" if lang == 'ar' else f"💳 urpay / Bank Transfer ({SAR_PRICE} SAR)", callback_data="pay_bank"))
    mk.add(InlineKeyboardButton(f"⭐ نجوم تيليجرام ({STARS_PRICE} نجمة)" if lang == 'ar' else f"⭐ Telegram Stars ({STARS_PRICE} Stars)", callback_data="buy_stars"))
    mk.add(InlineKeyboardButton("🎁 ادعُ صديقاً واحصل على فحص مجاني" if lang == 'ar' else "🎁 Invite Friend for Free Scan", url=f"{base64.b64decode('aHR0cHM6Ly90Lm1lL3NoYXJlL3VybD91cmw9').decode()}{quote(raw_ref, safe='')}&text={quote('فاحص السيارات الذكي', safe='')}"))
    bot.send_message(chat_id, f"🔒 <b>انتهى رصيدك المجاني!</b>\n\nاختر طريقة تفعيل الباقة الشاملة (فحص غير محدود)، أو شارك رابطك مع صديق لتحصل على <b>فحص مجاني إضافي</b>:\n<code>{raw_ref}</code>" if lang == 'ar' else f"🔒 <b>Out of Free Scans!</b>\n\nChoose a payment method to unlock unlimited scans, or share your link for a <b>FREE scan</b>:\n<code>{raw_ref}</code>", parse_mode="HTML", reply_markup=mk)

@bot.callback_query_handler(func=lambda c: c.data == "pay_bank")
def pay_bank_cb(c):
    uid, lang = c.from_user.id, get_lang(c.from_user.id)
    WAIT_RECEIPT.add(uid)
    bot.answer_callback_query(c.id)
    msg = (f"💳 <b>التفعيل عبر التحويل البنكي / urpay</b>\n\n🏦 <b>بيانات التحويل (اضغط للنسخ):</b>\n<code>{PAY_INFO}</code>\n\n📸 <b>بعد التحويل، أرسل صورة الإيصال هنا مباشرة</b> وسيتم التحقق منه وتفعيل اشتراكك تلقائياً خلال ثوانٍ!" if lang == 'ar' else f"💳 <b>urpay / Bank Transfer</b>\n\n🏦 <b>Details (tap to copy):</b>\n<code>{PAY_INFO}</code>\n\n📸 <b>Send the transfer receipt photo here</b> for instant automatic activation!")
    bot.send_message(c.message.chat.id, msg, parse_mode="HTML")

@bot.callback_query_handler(func=lambda c: c.data in ["lang_ar", "lang_en"])
def set_lang_cb(c):
    USER_LANG[c.from_user.id] = 'ar' if c.data == "lang_ar" else 'en'
    bot.answer_callback_query(c.id, "✅")
    send_welcome_msg(c.message.chat.id, USER_LANG[c.from_user.id])

@bot.callback_query_handler(func=lambda c: c.data == "buy_stars")
def buy_stars_cb(c):
    lang = get_lang(c.from_user.id)
    bot.answer_callback_query(c.id)
    bot.send_invoice(c.message.chat.id, "باقة فاحص السيارات الشاملة" if lang == 'ar' else "Unlimited Car Scan Pro", "فحص تقارير السيارات وأكواد الأعطال بدون حدود." if lang == 'ar' else "Unlimited AI car inspection scans.", "vip_car_scan", "", "XTR", [LabeledPrice("Unlimited Scans", STARS_PRICE)])

@bot.pre_checkout_query_handler(func=lambda q: True)
def checkout(q): bot.answer_pre_checkout_query(q.id, ok=True)

@bot.message_handler(content_types=['successful_payment'])
def got_payment(m):
    PAID_USERS.add(m.from_user.id)
    bot.reply_to(m, "✅ <b>تم التفعيل بنجاح!</b> أرسل ورقة الفحص أو كود العطل الآن." if get_lang(m.from_user.id) == 'ar' else "✅ <b>Activated!</b> Send your report now.", parse_mode="HTML")

@bot.message_handler(commands=['status', 'vip', 'ban'])
def admin_cmds(m):
    global ADMIN_ID
    if ADMIN_ID is None: ADMIN_ID = m.from_user.id
    if m.from_user.id != ADMIN_ID: return
    parts = m.text.split()
    if parts[0] == '/vip' and len(parts) > 1:
        tid = int(parts[1]); PAID_USERS.add(tid)
        bot.reply_to(m, f"✅ تم تفعيل VIP للمستخدم <code>{tid}</code>", parse_mode="HTML")
        try: bot.send_message(tid, "🎉 <b>تم تفعيل اشتراكك بنجاح من قِبل الإدارة!</b> أرسل فحوصاتك الآن بلا حدود.", parse_mode="HTML")
        except Exception: pass
        return
    if parts[0] == '/ban' and len(parts) > 1:
        tid = int(parts[1]); PAID_USERS.discard(tid)
        bot.reply_to(m, f"🚫 تم إلغاء اشتراك المستخدم <code>{tid}</code>", parse_mode="HTML"); return
    d, r = divmod(int(time.time() - START_TIME), 86400); h, r = divmod(r, 3600); mn, _ = divmod(r, 60)
    bot.reply_to(m, f"🟢 <b>حالة البوت: يعمل 24/7</b>\n⏱️ {d} يوم، {h} ساعة، {mn} دقيقة\n👥 المستخدمون: {len(FREE_USES)} | 💎 المشتركون: {len(PAID_USERS)}\n\n🛠️ أوامر المدير:\n<code>/vip ID</code> للتفعيل\n<code>/ban ID</code> للإلغاء", parse_mode="HTML")

def send_welcome_msg(chat_id, lang='ar'):
    mk = InlineKeyboardMarkup()
    mk.row(InlineKeyboardButton("🇸🇦 العربية", callback_data="lang_ar"), InlineKeyboardButton("🇺🇸 English", callback_data="lang_en"))
