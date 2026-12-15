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

def clean_text(txt): return re.sub(r'\n{3,}', '\n\n', txt.replace("**", "").replace("###", "").replace("##", "")).strip()[:3500]
def get_lang(uid, text=""): return USER_LANG[uid] if uid in USER_LANG else ('ar' if (not text or any('\u0600' <= c <= '\u06FF' for c in text)) else 'en')

def call_groq(messages, is_vision=False, max_tok=650):
    key = "".join(str(API_KEY or "").split())
    u_m = base64.b64decode("aHR0cHM6Ly9hcGkuZ3JvcS5jb20vb3BlbmFpL3YxL21vZGVscw==").decode()
    u_c = base64.b64decode("aHR0cHM6Ly9hcGkuZ3JvcS5jb20vb3BlbmFpL3YxL2NoYXQvY29tcGxldGlvbnM=").decode()
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    try: ids = [m["id"] for m in requests.get(u_m, headers=headers, timeout=10).json().get("data", []) if not any(x in m["id"] for x in ["whisper", "guard", "tts", "embed"])]
    except Exception: ids = ["llama-3.2-11b-vision-preview", "llama-3.1-8b-instant"]
    if is_vision:
        vis = [i for i in ids if any(x in i for x in ["vision", "scout", "maverick", "vl", "pixtral", "4o", "gemini"])]
        for m in (vis + [i for i in ids if i not in vis])[:6]:
            r = requests.post(u_c, headers=headers, json={"model": m, "messages": messages, "max_tokens": max_tok}, timeout=30).json()
            if "choices" in r: return clean_text(r["choices"][0]["message"]["content"])
        return None
    txt_m = ([i for i in ids if any(x in i for x in ["70b", "llama", "qwen"])] or ids)[0]
    r = requests.post(u_c, headers=headers, json={"model": txt_m, "messages": messages, "max_tokens": max_tok}, timeout=30).json()
    return clean_text(r["choices"][0]["message"]["content"]) if "choices" in r else f"⚠️ خطأ: {r.get('error', {}).get('message', str(r))}"

def ask_ai(uid, text_input="", img_bytes=None):
    lang, prompt = get_lang(uid, text_input), PROMPT_AR if get_lang(uid, text_input) == 'ar' else PROMPT_EN
    if img_bytes:
        res = call_groq([{"role": "user", "content": [{"type": "text", "text": prompt + ("\n" + text_input if text_input else "")}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(img_bytes).decode()}"}}]}], is_vision=True)
        return res if res else ("⚠️ تعذر قراءة الصورة حالياً." if lang == 'ar' else "⚠️ Could not read image.")
    return call_groq([{"role": "user", "content": prompt + "\n\nبيانات الفحص:\n" + text_input}], is_vision=False)

def verify_receipt(img_bytes):
    q = f"هل هذه الصورة إيصال تحويل بنكي أو urpay حقيقي وناجح للمستفيد (علي آل رجب أو 0502363030 أو SA5980201711181222121010) بمبلغ ({SAR_PRICE} ريال)؟ أجب بكلمة APPROVED فقط في أول السطر إذا كان صحيحاً، أو REJECTED."
    return call_groq([{"role": "user", "content": [{"type": "text", "text": q}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(img_bytes).decode()}"}}]}], is_vision=True, max_tok=100) or "REJECTED"

def get_ref_url(uid): return f"{base64.b64decode('aHR0cHM6Ly90Lm1lLw==').decode()}{BOT_USER}?start=ref_{uid}"

def share_markup(uid, lang):
    ref, st = quote(get_ref_url(uid), safe=""), quote("جرب بوت فاحص تقارير السيارات الذكي" if lang == 'ar' else "Try Smart Car Inspection AI Bot", safe="")
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton("📤 شارك البوت واكسب فحص مجاني" if lang == 'ar' else "📤 Share & Earn Free Scan", url=f"{base64.b64decode('aHR0cHM6Ly90Lm1lL3NoYXJlL3VybD91cmw9').decode()}{ref}&text={st}"))
    return mk

def can_use(uid):
    if uid == ADMIN_ID or uid in PAID_USERS: return True
    if FREE_USES.get(uid, 0) < 1 + BONUS_USES.get(uid, 0): FREE_USES[uid] = FREE_USES.get(uid, 0) + 1; return True
    return False

def send_paywall(chat_id, uid):
    lang, raw_ref = get_lang(uid), get_ref_url(uid)
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton(f"💳 تحويل urpay / بنكي ({SAR_PRICE} ريال)", callback_data="pay_bank"))
    mk.add(InlineKeyboardButton(f"⭐ نجوم تيليجرام ({STARS_PRICE} نجمة)", callback_data="buy_stars"))
    mk.add(InlineKeyboardButton("🎁 ادعُ صديقاً واحصل على فحص مجاني", url=f"{base64.b64decode('aHR0cHM6Ly90Lm1lL3NoYXJlL3VybD91cmw9').decode()}{quote(raw_ref, safe='')}&text={quote('فاحص السيارات الذكي', safe='')}"))
    bot.send_message(chat_id, f"🔒 <b>انتهى رصيدك المجاني!</b>\n\nاختر طريقة تفعيل الباقة الشاملة (فحص غير محدود)، أو شارك رابطك لتحصل على <b>فحص مجاني إضافي</b>:\n<code>{raw_ref}</code>", parse_mode="HTML", reply_markup=mk)

@bot.callback_query_handler(func=lambda c: c.data == "pay_bank")
def pay_bank_cb(c):
    WAIT_RECEIPT.add(c.from_user.id); bot.answer_callback_query(c.id)
    bot.send_message(c.message.chat.id, f"💳 <b>التفعيل عبر التحويل البنكي / urpay</b>\n\n🏦 <b>بيانات التحويل (اضغط للنسخ):</b>\n<code>{PAY_INFO}</code>\n\n📸 <b>بعد التحويل، أرسل صورة الإيصال هنا مباشرة</b> وسيتم تفعيل اشتراكك تلقائياً!", parse_mode="HTML")

@bot.callback_query_handler(func=lambda c: c.data in ["lang_ar", "lang_en"])
def set_lang_cb(c):
    USER_LANG[c.from_user.id] = 'ar' if c.data == "lang_ar" else 'en'; bot.answer_callback_query(c.id, "✅"); send_welcome_msg(c.message.chat.id, USER_LANG[c.from_user.id])

@bot.callback_query_handler(func=lambda c: c.data == "buy_stars")
def buy_stars_cb(c):
    bot.answer_callback_query(c.id); bot.send_invoice(c.message.chat.id, "باقة فاحص السيارات الشاملة", "فحص تقارير السيارات وأكواد الأعطال بدون حدود.", "vip_car_scan", "", "XTR", [LabeledPrice("Unlimited Scans", STARS_PRICE)])

@bot.pre_checkout_query_handler(func=lambda q: True)
def checkout(q): bot.answer_pre_checkout_query(q.id, ok=True)

@bot.message_handler(content_types=['successful_payment'])
def got_payment(m): PAID_USERS.add(m.from_user.id); bot.reply_to(m, "✅ <b>تم التفعيل بنجاح!</b>", parse_mode="HTML")

@bot.message_handler(commands=['status', 'vip', 'ban', 'testpay'])
def admin_cmds(m):
    global ADMIN_ID
    if ADMIN_ID is None: ADMIN_ID = m.from_user.id
    if m.from_user.id != ADMIN_ID: return
    parts = m.text.split()
    if parts[0] == '/testpay': return send_paywall(m.chat.id, m.from_user.id)
    if parts[0] == '/vip' and len(parts) > 1: PAID_USERS.add(int(parts[1])); bot.reply_to(m, f"✅ تم تفعيل VIP لـ <code>{parts[1]}</code>", parse_mode="HTML"); return
    if parts[0] == '/ban' and len(parts) > 1: PAID_USERS.discard(int(parts[1])); bot.reply_to(m, f"🚫 تم إلغاء <code>{parts[1]}</code>", parse_mode="HTML"); return
    d, r = divmod(int(time.time() - START_TIME), 86400); h, r = divmod(r, 3600); mn, _ = divmod(r, 60)
    bot.reply_to(m, f"🟢 <b>حالة البوت: يعمل 24/7</b>\n⏱️ {d} يوم، {h} ساعة، {mn} دقيقة\n👥 المستخدمون: {len(FREE_USES)} | 💎 المشتركون: {len(PAID_USERS)}\n\n🛠️ أوامر المدير:\n<code>/testpay</code> لمعاينة الدفع\n<code>/vip ID</code> للتفعيل\n<code>/ban ID</code> للإلغاء", parse_mode="HTML")

def send_welcome_msg(chat_id, lang='ar'):
    mk = InlineKeyboardMarkup(); mk.row(InlineKeyboardButton("🇸🇦 العربية", callback_data="lang_ar"), InlineKeyboardButton("🇺🇸 English", callback_data="lang_en"))
    bot.send_message(chat_id, "🚗 <b>أهلاً بك في فاحص تقارير السيارات الذكي!</b>\n\n📸 <b>أرسل صورة ورقة فحص الكمبيوتر أو الفحص الدوري</b>، أو اكتب أكواد الأعطال ونوع السيارة، وسأعطيك فوراً:\n• شرح الأعطال باللهجة السعودية\n• تكلفة الإصلاح التقريبية في الورش\n• نصيحة الشراء والتفاوض مع البائع\n\n🎁 <i>لديك فحص مجاني أول لتجربة دقة البوت!</i>", parse_mode="HTML", reply_markup=mk)

@bot.message_handler(commands=['start', 'help'])
def welcome(m):
    global ADMIN_ID
    uid = m.from_user.id
    if ADMIN_ID is None: ADMIN_ID = uid
    parts = m.text.split()
    if len(parts) > 1 and parts[1].startswith("ref_"):
        try:
            ref_id = int(parts[1].replace("ref_", ""))
            if ref_id != uid and uid not in REFERRED_BY: REFERRED_BY[uid], BONUS_USES[ref_id] = ref_id, BONUS_USES.get(ref_id, 0) + 1; bot.send_message(ref_id, "🎉 <b>مبروك!</b> انضم صديق عبر رابط دعوتك وحصلت على <b>فحص مجاني إضافي</b>!", parse_mode="HTML")
        except Exception: pass
    send_welcome_msg(m.chat.id, get_lang(uid))

@bot.message_handler(content_types=['photo'])
def handle_photo(m):
    uid, lang = m.from_user.id, get_lang(m.from_user.id, m.caption or "")
    if uid in WAIT_RECEIPT:
        w = bot.reply_to(m, "⏳ جاري التحقق من إيصال التحويل بالذكاء الاصطناعي...")
        img = bot.download_file(bot.get_file(m.photo[-1].file_id).file_path)
        if "APPROVED" in verify_receipt(img).upper():
            WAIT_RECEIPT.discard(uid); PAID_USERS.add(uid)
