import os, re, time, base64, threading, telebot, requests
from http.server import HTTPServer, BaseHTTPRequestHandler
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice

BOT_TOKEN = os.environ.get('BOT_TOKEN')
API_KEY = os.environ.get('GEMINI_KEY')
bot = telebot.TeleBot(BOT_TOKEN)
BOT_USER = bot.get_me().username
START_TIME = time.time()
ADMIN_ID = None
FREE_USES, BONUS_USES, REFERRED_BY, PAID_USERS, USER_LANG = {}, {}, {}, set(), {}
STARS_PRICE = 150

class H(BaseHTTPRequestHandler):
    def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b"OK")

threading.Thread(target=lambda: HTTPServer(("0.0.0.0", int(os.environ.get("PORT", 8080))), H).serve_forever(), daemon=True).start()

PROMPT_AR = (
    "أنت خبير فحص سيارات وميكانيكي محترف في السوق السعودي. حلل تقرير فحص السيارة أو الصورة أو كود العطل باللهجة السعودية الواضحة بدون استخدام علامات النجوم ** نهائياً، ورتبه في:\n"
    "1. 🔍 ملخص الأعطال المكتشفة\n2. ⚠️ درجة الخطورة (بسيطة / متوسطة / خطيرة)\n3. 💰 التكلفة التقريبية للإصلاح في الورش السعودية (بالريال)\n4. 🤝 القرار ونصيحة التفاوض وكم تطلب خصم"
)
PROMPT_EN = (
    "You are an expert car mechanic in Saudi Arabia. Analyze the car inspection report, photo, or OBD code professionally without using asterisks ** anywhere, structured into:\n"
    "1. 🔍 Detected Faults\n2. ⚠️ Severity Level\n3. 💰 Estimated Repair Cost in Saudi Workshops (SAR)\n4. 🤝 Buying Verdict & Discount Negotiation Tip"
)

def clean_text(txt):
    return re.sub(r'\n{3,}', '\n\n', txt.replace("**", "").replace("###", "").replace("##", "")).strip()

def get_lang(uid, text=""):
    if uid in USER_LANG: return USER_LANG[uid]
    return 'ar' if (not text or any('\u0600' <= c <= '\u06FF' for c in text)) else 'en'

def get_models(headers):
    try:
        u = base64.b64decode("aHR0cHM6Ly9hcGkuZ3JvcS5jb20vb3BlbmFpL3YxL21vZGVscw==").decode()
        ids = [m["id"] for m in requests.get(u, headers=headers, timeout=10).json().get("data", []) if not any(x in m["id"] for x in ["whisper", "guard", "tts"])]
        vis = [i for i in ids if any(x in i for x in ["vision", "scout", "maverick"])]
        txt = [i for i in ids if any(x in i for x in ["70b", "llama", "qwen"])] or ids
        return (vis[0] if vis else "meta-llama/llama-4-scout-17b-16e-instruct"), (txt[0] if txt else "llama-3.1-8b-instant")
    except Exception:
        return "meta-llama/llama-4-scout-17b-16e-instruct", "llama-3.1-8b-instant"

def ask_ai(uid, text_input="", img_bytes=None):
    lang = get_lang(uid, text_input)
    prompt = PROMPT_AR if lang == 'ar' else PROMPT_EN
    key = "".join(str(API_KEY or "").split())
    url = base64.b64decode("aHR0cHM6Ly9hcGkuZ3JvcS5jb20vb3BlbmFpL3YxL2NoYXQvY29tcGxldGlvbnM=").decode()
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    vis_m, txt_m = get_models(headers)
    if img_bytes:
        b64 = base64.b64encode(img_bytes).decode()
        content = [{"type": "text", "text": prompt + ("\n" + text_input if text_input else "")}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]
        model = vis_m
    else:
        content, model = prompt + "\n\nبيانات الفحص:\n" + text_input, txt_m
    try:
        r = requests.post(url, headers=headers, json={"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": 1000}, timeout=30).json()
        return clean_text(r["choices"][0]["message"]["content"]) if "choices" in r else f"⚠️ خطأ: {r.get('error', {}).get('message', str(r))}"
    except Exception as e:
        return f"⚠️ تعذر الاتصال: {str(e)}"

def share_markup(uid, lang):
    ref = f"https://t.me{BOT_USER}?start=ref_{uid}"
    st = "جرب هذا البوت الذكي، يقرأ ورقة فحص السيارة ويعطيك تكلفة الإصلاح في الورش السعودية ونصيحة التفاوض فوراً 🚗👇" if lang == 'ar' else "Try this AI bot that analyzes car inspection reports & estimates Saudi repair costs 🚗👇"
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton("📤 شارك البوت واكسب فحص مجاني" if lang == 'ar' else "📤 Share & Earn Free Scan", url=f"https://t.me{ref}&text={st}"))
    return mk

def can_use(uid):
    if uid == ADMIN_ID or uid in PAID_USERS: return True
    if FREE_USES.get(uid, 0) < 1 + BONUS_USES.get(uid, 0):
        FREE_USES[uid] = FREE_USES.get(uid, 0) + 1
        return True
    return False

def send_paywall(chat_id, uid):
    lang, ref = get_lang(uid), f"https://t.me{BOT_USER}?start=ref_{uid}"
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton(f"⭐ فتح فحص غير محدود ({STARS_PRICE} نجمة)" if lang == 'ar' else f"⭐ Unlock Unlimited Scans ({STARS_PRICE} Stars)", callback_data="buy_stars"))
    st = "جرب بوت فاحص تقارير السيارات الذكي باللهجة السعودية 🚗" if lang == 'ar' else "Try Smart Car Inspection AI Bot 🚗"
    mk.add(InlineKeyboardButton("🎁 ادعُ صديقاً واحصل على فحص مجاني" if lang == 'ar' else "🎁 Invite Friend for Free Scan", url=f"https://t.me{ref}&text={st}"))
    msg = (f"🔒 <b>انتهى رصيدك المجاني!</b>\n\nافتح فحص غير محدود عبر نجوم تيليجرام، أو شارك رابطك مع صديق لتحصل على <b>فحص مجاني إضافي</b> فوراً:\n<code>{ref}</code>" if lang == 'ar' else f"🔒 <b>Out of Free Scans!</b>\n\nUnlock unlimited scans via Stars, or share your link to get a <b>FREE bonus scan</b>:\n<code>{ref}</code>")
    bot.send_message(chat_id, msg, parse_mode="HTML", reply_markup=mk)

@bot.callback_query_handler(func=lambda c: c.data in ["lang_ar", "lang_en"])
def set_lang_cb(c):
    lang = 'ar' if c.data == "lang_ar" else 'en'
    USER_LANG[c.from_user.id] = lang
    bot.answer_callback_query(c.id, "تم اختيار العربية ✅" if lang == 'ar' else "English selected ✅")
    send_welcome_msg(c.message.chat.id, lang)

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

@bot.message_handler(commands=['status'])
def status_cmd(m):
    global ADMIN_ID
    if ADMIN_ID is None: ADMIN_ID = m.from_user.id
    if m.from_user.id != ADMIN_ID: return
    d, r = divmod(int(time.time() - START_TIME), 86400); h, r = divmod(r, 3600); mn, _ = divmod(r, 60)
    bot.reply_to(m, f"🟢 <b>حالة البوت: يعمل 24/7</b>\n⏱️ {d} يوم، {h} ساعة، {mn} دقيقة\n👥 المستخدمون: {len(FREE_USES)} | 💎 المشتركون: {len(PAID_USERS)}", parse_mode="HTML")

def send_welcome_msg(chat_id, lang='ar'):
    mk = InlineKeyboardMarkup()
    mk.row(InlineKeyboardButton("🇸🇦 العربية", callback_data="lang_ar"), InlineKeyboardButton("🇺🇸 English", callback_data="lang_en"))
    txt = ("🚗 <b>أهلاً بك في فاحص تقارير السيارات الذكي!</b>\n\n📸 <b>أرسل صورة ورقة فحص الكمبيوتر أو الفحص الدوري</b>، أو اكتب أكواد الأعطال ونوع السيارة، وسأعطيك فوراً:\n• شرح الأعطال باللهجة السعودية\n• تكلفة الإصلاح التقريبية في الورش\n• نصيحة الشراء والتفاوض مع البائع\n\n🎁 <i>لديك فحص مجاني أول لتجربة دقة البوت!</i>" if lang == 'ar' else "🚗 <b>Welcome to Smart Car Inspection AI!</b>\n\n📸 <b>Send a photo of your car inspection / Fahas report</b>, or type OBD codes & car model for:\n• Clear fault explanation\n• Estimated repair cost in Saudi workshops (SAR)\n• Buying verdict & negotiation tips\n\n🎁 <i>Your first scan is FREE!</i>")
    bot.send_message(chat_id, txt, parse_mode="HTML", reply_markup=mk)

@bot.message_handler(commands=['start', 'help'])
def welcome(m):
    global ADMIN_ID
    uid = m.from_user.id
    if ADMIN_ID is None: ADMIN_ID = uid
    parts = m.text.split()
    if len(parts) > 1 and parts[1].startswith("ref_"):
        try:
            ref_id = int(parts[1].replace("ref_", ""))
            if ref_id != uid and uid not in REFERRED_BY:
                REFERRED_BY[uid] = ref_id
                BONUS_USES[ref_id] = BONUS_USES.get(ref_id, 0) + 1
                bot.send_message(ref_id, "🎉 <b>مبروك!</b> انضم صديق عبر رابط دعوتك وحصلت على <b>فحص مجاني إضافي</b>!", parse_mode="HTML")
        except Exception: pass
    send_welcome_msg(m.chat.id, get_lang(uid))

@bot.message_handler(content_types=['photo'])
def handle_photo(m):
    uid, lang = m.from_user.id, get_lang(m.from_user.id, m.caption or "")
    if not can_use(uid): return send_paywall(m.chat.id, uid)
    w = bot.reply_to(m, "🔍 جاري قراءة ورقة الفحص وتحليل الأعطال..." if lang == 'ar' else "🔍 Analyzing report photo...")
    try:
        img = bot.download_file(bot.get_file(m.photo[-1].file_id).file_path)
        bot.edit_message_text(ask_ai(uid, m.caption or "", img), m.chat.id, w.message_id, reply_markup=share_markup(uid, lang))
    except Exception:
        bot.edit_message_text("⚠️ تعذر قراءة الصورة، تأكد من وضوحها." if lang == 'ar' else "⚠️ Could not read image.", m.chat.id, w.message_id)

@bot.message_handler(func=lambda m: True)
def handle_text(m):
    uid, lang = m.from_user.id, get_lang(m.from_user.id, m.text)
    if not can_use(uid): return send_paywall(m.chat.id, uid)
    w = bot.reply_to(m, "🔍 جاري تحليل الأعطال وتقدير الأسعار..." if lang == 'ar' else "🔍 Analyzing faults & repair costs...")
    try:
        bot.edit_message_text(ask_ai(uid, m.text), m.chat.id, w.message_id, reply_markup=share_markup(uid, lang))
    except Exception:
        bot.edit_message_text("⚠️ خطأ في الاتصال، حاول مرة أخرى." if lang == 'ar' else "⚠️ Connection error.", m.chat.id, w.message_id)

bot.infinity_polling()
