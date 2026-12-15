import os, re, time, base64, threading, telebot, requests
from http.server import HTTPServer, BaseHTTPRequestHandler
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice

BOT_TOKEN = os.environ.get('BOT_TOKEN')
API_KEY = os.environ.get('GEMINI_KEY')
bot = telebot.TeleBot(BOT_TOKEN)
BOT_USER = bot.get_me().username
START_TIME = time.time()
ADMIN_ID = None
FREE_USES = {}
BONUS_USES = {}
REFERRED_BY = {}
PAID_USERS = set()
USER_LANG = {}
STARS_PRICE = 150

class H(BaseHTTPRequestHandler):
    def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b"OK")

threading.Thread(target=lambda: HTTPServer(("0.0.0.0", int(os.environ.get("PORT", 8080))), H).serve_forever(), daemon=True).start()

PROMPT_AR = (
    "أنت خبير فحص سيارات وميكانيكي محترف في السوق السعودي (السعودية). "
    "حلل تقرير فحص السيارة أو الصورة أو كود العطل المرسل باللهجة السعودية الواضحة والمهنية. "
    "لا تستخدم علامات النجوم ** إطلاقاً في ردك، واستخدم الإيموجي والشرطات لتنسيق النقاط. "
    "رتب الرد في النقاط التالية بدقة:\n"
    "1. 🔍 ملخص الأعطال المكتشفة (اشرح كل كود أو ملاحظة ببساطة).\n"
    "2. ⚠️ درجة الخطورة (بسيطة / متوسطة / خطيرة).\n"
    "3. 💰 التكلفة التقريبية للإصلاح في الورش السعودية (بالريال السعودي).\n"
    "4. 🤝 القرار ونصيحة التفاوض (هل تنصح بشراء السيارة؟ وكم تطلب خصم من البائع؟)."
)

PROMPT_EN = (
    "You are an expert car inspection specialist and mechanic in Saudi Arabia. "
    "Analyze the car inspection report, image, or OBD fault code clearly and professionally in English. "
    "Do NOT use asterisks ** anywhere in your response. "
    "Structure your response into these exact points:\n"
    "1. 🔍 Detected Faults Summary (explain each code or note simply).\n"
    "2. ⚠️ Severity Level (Minor / Moderate / Severe).\n"
    "3. 💰 Estimated Repair Cost in Saudi Workshops (in SAR).\n"
    "4. 🤝 Buying Verdict & Negotiation Tip (should they buy the car, and how much discount to ask for?)."
)

def clean_text(txt):
    txt = txt.replace("**", "").replace("###", "").replace("##", "")
    return re.sub(r'\n{3,}', '\n\n', txt).strip()

def get_lang(uid, text=""):
    if uid in USER_LANG:
        return USER_LANG[uid]
    if text and any('\u0600' <= c <= '\u06FF' for c in text):
        return 'ar'
    return 'en' if text else 'ar'

def get_models(headers):
    try:
        m_url = base64.b64decode("aHR0cHM6Ly9hcGkuZ3JvcS5jb20vb3BlbmFpL3YxL21vZGVscw==").decode()
        data = requests.get(m_url, headers=headers, timeout=10).json().get("data", [])
        ids = [m["id"] for m in data if "whisper" not in m["id"] and "guard" not in m["id"] and "tts" not in m["id"]]
        vision = [i for i in ids if "vision" in i or "scout" in i or "maverick" in i]
        text = [i for i in ids if "70b" in i or "llama" in i or "qwen" in i] or ids
        return (vision[0] if vision else (text[0] if text else "llama-3.1-8b-instant")), (text[0] if text else "llama-3.1-8b-instant")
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
        content = [
            {"type": "text", "text": prompt + ("\n\nملاحظات: " + text_input if text_input else "")},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}
        ]
        model = vis_m
    else:
        content = prompt + "\n\nبيانات الفحص:\n" + text_input
        model = txt_m
    payload = {"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": 1000}
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=30).json()
        if "choices" in r:
            return clean_text(r["choices"][0]["message"]["content"])
        return f"⚠️ خطأ من الخادم: {r.get('error', {}).get('message', str(r))}"
    except Exception as e:
        return f"⚠️ تعذر الاتصال: {str(e)}"

def share_markup(uid, lang):
    ref_link = f"https://t.me{BOT_USER}?start=ref_{uid}"
    share_txt = "جرب هذا البوت الذكي، يقرأ ورقة فحص السيارة ويعطيك تكلفة الإصلاح في الورش السعودية ونصيحة التفاوض فوراً 🚗👇" if lang == 'ar' else "Try this smart AI bot that analyzes car inspection reports & estimates Saudi workshop repair costs 🚗👇"
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton("📤 شارك البوت واكسب فحص مجاني" if lang == 'ar' else "📤 Share & Earn Free Scan", url=f"https://t.me{ref_link}&text={share_txt}"))
    return mk

def can_use(uid):
    if uid == ADMIN_ID or uid in PAID_USERS:
        return True
    allowed = 1 + BONUS_USES.get(uid, 0)
    used = FREE_USES.get(uid, 0)
    if used < allowed:
        FREE_USES[uid] = used + 1
        return True
    return False

def send_paywall(chat_id, uid):
    lang = get_lang(uid)
    ref_link = f"https://t.me{BOT_USER}?start=ref_{uid}"
    mk = InlineKeyboardMarkup()
    btn_txt = f"⭐ فتح فحص غير محدود ({STARS_PRICE} نجمة)" if lang == 'ar' else f"⭐ Unlock Unlimited Scans ({STARS_PRICE} Stars)"
    mk.add(InlineKeyboardButton(btn_txt, callback_data="buy_stars"))
    share_txt = "جرب بوت فاحص تقارير السيارات الذكي باللهجة السعودية 🚗" if lang == 'ar' else "Try Smart Car Inspection AI Bot 🚗"
    mk.add(InlineKeyboardButton("🎁 ادعُ صديقاً واحصل على فحص مجاني" if lang == 'ar' else "🎁 Invite a Friend for a Free Scan", url=f"https://t.me{ref_link}&text={share_txt}"))
    msg = (
        f"🔒 <b>انتهى رصيدك المجاني!</b>\n\nيمكنك فتح فحص غير محدود الآن عبر نجوم تيليجرام، أو مشاركة رابطك الخاص مع صديق للحصول على <b>فحص مجاني إضافي</b> فوراً:\n<code>{ref_link}</code>"
        if lang == 'ar' else
        f"🔒 <b>You're Out of Free Scans!</b>\n\nUnlock unlimited scans via Telegram Stars, or share your invite link to get a <b>FREE bonus scan</b>:\n<code>{ref_link}</code>"
    )
    bot.send_message(chat_id, msg, parse_mode="HTML", reply_markup=mk)

@bot.callback_query_handler(func=lambda c: c.data in ["lang_ar", "lang_en"])
def set_lang_cb(c):
    lang = 'ar' if c.data == "lang_ar" else 'en'
    USER_LANG[c.from_user.id] = lang
    bot.answer_callback_query(c.id, "تم اختيار العربية ✅" if lang == 'ar' else "English selected ✅")
    send_welcome_msg(c.message.chat.id, c.from_user.id, lang)

@bot.callback_query_handler(func=lambda c: c.data == "buy_stars")
def buy_stars_cb(c):
    lang = get_lang(c.from_user.id)
    bot.answer_callback_query(c.id)
    bot.send_invoice(
        c.message.chat.id,
        title="باقة فاحص السيارات الشاملة" if lang == 'ar' else "Unlimited Car Scan Pro",
        description="فحص تقارير السيارات وأكواد الأعطال والصور بالذكاء الاصطناعي بدون حدود." if lang == 'ar' else "Unlimited AI car inspection report & OBD fault code scans.",
        invoice_payload="vip_car_scan",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice("Unlimited Scans", STARS_PRICE)]
    )

@bot.pre_checkout_query_handler(func=lambda q: True)
def checkout(q):
    bot.answer_pre_checkout_query(q.id, ok=True)

@bot.message_handler(content_types=['successful_payment'])
def got_payment(m):
    lang = get_lang(m.from_user.id)
    PAID_USERS.add(m.from_user.id)
    msg = "✅ <b>تم التفعيل بنجاح!</b>\nأرسل الآن صورة ورقة الفحص أو أكواد الأعطال وسأحللها لك فوراً." if lang == 'ar' else "✅ <b>Activated Successfully!</b>\nSend your car inspection report photo or fault codes now."
    bot.reply_to(m, msg, parse_mode="HTML")

@bot.message_handler(commands=['status'])
def status_cmd(m):
    global ADMIN_ID
    if ADMIN_ID is None: ADMIN_ID = m.from_user.id
    if m.from_user.id != ADMIN_ID: return
    up = int(time.time() - START_TIME)
    d, r = divmod(up, 86400); h, r = divmod(r, 3600); mn, _ = divmod(r, 60)
    bot.reply_to(m, f"🟢 <b>حالة بوت السيارات: يعمل 24/7</b>\n⏱️ <b>مدة العمل:</b> {d} يوم، {h} ساعة، {mn} دقيقة\n👥 <b>المستخدمون:</b> {len(FREE_USES)} | 💎 <b>المشتركون:</b> {len(PAID_USERS)}", parse_mode="HTML")

def send_welcome_msg(chat_id, uid, lang='ar'):
    mk = InlineKeyboardMarkup()
    mk.row(InlineKeyboardButton("🇸🇦 العربية", callback_data="lang_ar"), InlineKeyboardButton("🇺🇸 English", callback_data="lang_en"))
    if lang == 'ar':
        txt = (
            "🚗 <b>أهلاً بك في فاحص تقارير السيارات الذكي!</b>\n\n"
            "📸 <b>أرسل صورة ورقة فحص الكمبيوتر أو الفحص الدوري</b>، أو اكتب أكواد الأعطال ونوع السيارة، وسأعطيك فوراً:\n"
            "• شرح الأعطال باللهجة السعودية\n"
            "• تكلفة الإصلاح التقريبية في الورش\n"
            "• نصيحة الشراء والتفاوض مع البائع\n\n"
            "🎁 <i>لديك فحص مجاني أول لتجربة دقة البوت!</i>"
        )
    else:
        txt = (
            "🚗 <b>Welcome to Smart Car Inspection AI!</b>\n\n"
            "📸 <b>Send a photo of your car inspection / Fahas report</b>, or type the OBD fault codes and car model to get:\n"
            "• Clear explanation of all detected faults\n"
            "• Estimated repair cost in Saudi workshops (SAR)\n"
            "• Buying verdict & price negotiation tips\n\n"
            "🎁 <i>Your first scan is FREE!</i>"
        )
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
                try:
