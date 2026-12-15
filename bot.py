import os, re, time, base64, threading, telebot, requests
from urllib.parse import quote
from http.server import HTTPServer, BaseHTTPRequestHandler
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice

BOT_TOKEN, GROQ_KEY, OR_KEY = os.environ.get('BOT_TOKEN'), os.environ.get('GEMINI_KEY'), os.environ.get('OR_KEY')
PAY_INFO = "محفظة urpay (يورباي)\nالاسم: علي آل رجب\nالجوال: 0502363030\nالآيبان: SA5980201711181222121010\nالمبلغ: 19 ريال"
bot = telebot.TeleBot(BOT_TOKEN)
BOT_USER = bot.get_me().username
START_TIME, ADMIN_ID, STARS_PRICE, SAR_PRICE = time.time(), None, 150, 19
FREE_USES, BONUS_USES, REFERRED_BY, PAID_USERS, WAIT_RECEIPT = {}, {}, {}, set(), set()

class H(BaseHTTPRequestHandler):
    def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b"OK")

threading.Thread(target=lambda: HTTPServer(("0.0.0.0", int(os.environ.get("PORT", 8080))), H).serve_forever(), daemon=True).start()

PROMPT_AR = "أنت خبير فحص سيارات وميكانيكي محترف في السعودية. حلل تقرير فحص السيارة أو الصورة أو كود العطل باختصار باللهجة السعودية بدون نجوم **، ورتبه في:\n1. 🔍 ملخص الأعطال\n2. ⚠️ درجة الخطورة\n3. 💰 تكلفة الإصلاح في الورش السعودية (بالريال)\n4. 🤝 القرار ونصيحة التفاوض وكم تطلب خصم"

def clean_text(txt):
    return re.sub(r'\n{3,}', '\n\n', txt.replace("**", "").replace("###", "").replace("##", "")).strip()[:3500]

def ask_vision(prompt_txt, img_bytes):
    key = "".join(str(OR_KEY or "").split())
    if not key:
        return None
    u_or = base64.b64decode("aHR0cHM6Ly9vcGVucm91dGVyLmFpL2FwaS92MS9jaGF0L2NvbXBsZXRpb25z").decode()
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    content = [{"type": "text", "text": prompt_txt}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(img_bytes).decode()}"}}]
    for m in ["google/gemma-3-27b-it:free", "qwen/qwen2.5-vl-72b-instruct:free", "meta-llama/llama-3.2-11b-vision-instruct:free", "openrouter/auto"]:
        try:
            r = requests.post(u_or, headers=headers, json={"model": m, "messages": [{"role": "user", "content": content}], "max_tokens": 550}, timeout=35).json()
            if "choices" in r:
                return clean_text(r["choices"][0]["message"]["content"])
        except Exception:
            continue
    return None

def ask_text(txt):
    key = "".join(str(GROQ_KEY or "").split())
    u_m = base64.b64decode("aHR0cHM6Ly9hcGkuZ3JvcS5jb20vb3BlbmFpL3YxL21vZGVscw==").decode()
    u_c = base64.b64decode("aHR0cHM6Ly9hcGkuZ3JvcS5jb20vb3BlbmFpL3YxL2NoYXQvY29tcGxldGlvbnM=").decode()
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    try:
        ids = [m["id"] for m in requests.get(u_m, headers=headers, timeout=10).json().get("data", []) if not any(x in m["id"] for x in ["whisper", "guard", "tts", "embed"])]
    except Exception:
        ids = ["llama-3.1-8b-instant"]
    for m in ids[:5]:
        r = requests.post(u_c, headers=headers, json={"model": m, "messages": [{"role": "user", "content": PROMPT_AR + "\n\nبيانات الفحص:\n" + txt}], "max_tokens": 450}, timeout=30).json()
        if "choices" in r:
            return clean_text(r["choices"][0]["message"]["content"])
    return "⚠️ تعذر التحليل حالياً، حاول مرة أخرى."

def get_ref_url(uid):
    return f"{base64.b64decode('aHR0cHM6Ly90Lm1lLw==').decode()}{BOT_USER}?start=ref_{uid}"

def share_markup(uid):
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton("📤 شارك البوت واكسب فحص مجاني", url=f"{base64.b64decode('aHR0cHM6Ly90Lm1lL3NoYXJlL3VybD91cmw9').decode()}{quote(get_ref_url(uid), safe='')}&text={quote('فاحص السيارات الذكي', safe='')}"))
    return mk

def can_use(uid):
    if uid == ADMIN_ID or uid in PAID_USERS:
        return True
    if FREE_USES.get(uid, 0) < 1 + BONUS_USES.get(uid, 0):
        FREE_USES[uid] = FREE_USES.get(uid, 0) + 1
        return True
    return False

def send_paywall(chat_id, uid):
    raw_ref = get_ref_url(uid)
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton(f"💳 تحويل urpay / بنكي ({SAR_PRICE} ريال)", callback_data="pay_bank"))
    mk.add(InlineKeyboardButton(f"⭐ نجوم تيليجرام ({STARS_PRICE} نجمة)", callback_data="buy_stars"))
    mk.add(InlineKeyboardButton("🎁 ادعُ صديقاً واحصل على فحص مجاني", url=f"{base64.b64decode('aHR0cHM6Ly90Lm1lL3NoYXJlL3VybD91cmw9').decode()}{quote(raw_ref, safe='')}&text={quote('فاحص السيارات الذكي', safe='')}"))
    bot.send_message(chat_id, f"🔒 <b>انتهى رصيدك المجاني!</b>\n\nاختر طريقة تفعيل الباقة الشاملة (فحص غير محدود)، أو شارك رابطك لتحصل على <b>فحص مجاني إضافي</b>:\n<code>{raw_ref}</code>", parse_mode="HTML", reply_markup=mk)

@bot.callback_query_handler(func=lambda c: c.data == "pay_bank")
def pay_bank_cb(c):
    WAIT_RECEIPT.add(c.from_user.id)
    bot.answer_callback_query(c.id)
    bot.send_message(c.message.chat.id, f"💳 <b>التفعيل عبر التحويل البنكي / urpay</b>\n\n🏦 <b>بيانات التحويل (اضغط للنسخ):</b>\n<code>{PAY_INFO}</code>\n\n📸 <b>بعد التحويل، أرسل صورة الإيصال هنا مباشرة</b> وسيتم تفعيل اشتراكك فور مراجعتها!", parse_mode="HTML")

@bot.callback_query_handler(func=lambda c: c.data.startswith("approve_"))
def approve_cb(c):
    if c.from_user.id != ADMIN_ID:
        return
    tid = int(c.data.split("_")[1])
    PAID_USERS.add(tid)
    WAIT_RECEIPT.discard(tid)
    bot.answer_callback_query(c.id, "تم التفعيل ✅")
    bot.edit_message_caption(f"✅ <b>تم اعتماد الإيصال وتفعيل VIP للعميل:</b> <code>{tid}</code>", c.message.chat.id, c.message.message_id, parse_mode="HTML")
    try:
        bot.send_message(tid, "🎉 <b>تم اعتماد إيصال التحويل وتفعيل اشتراكك بنجاح!</b>\nأرسل فحوصاتك الآن بلا حدود.", parse_mode="HTML")
    except Exception:
        pass

@bot.callback_query_handler(func=lambda c: c.data == "buy_stars")
def buy_stars_cb(c):
    bot.answer_callback_query(c.id)
    bot.send_invoice(c.message.chat.id, "باقة فاحص السيارات الشاملة", "فحص تقارير السيارات وأكواد الأعطال بدون حدود.", "vip_car_scan", "", "XTR", [LabeledPrice("Unlimited Scans", STARS_PRICE)])

@bot.pre_checkout_query_handler(func=lambda q: True)
def checkout(q):
    bot.answer_pre_checkout_query(q.id, ok=True)

@bot.message_handler(content_types=['successful_payment'])
def got_payment(m):
    PAID_USERS.add(m.from_user.id)
    bot.reply_to(m, "✅ <b>تم التفعيل بنجاح!</b>", parse_mode="HTML")

@bot.message_handler(commands=['status', 'testpay'])
def admin_cmds(m):
    global ADMIN_ID
    if ADMIN_ID is None:
        ADMIN_ID = m.from_user.id
    if m.from_user.id != ADMIN_ID:
        return
    if m.text.startswith('/testpay'):
        return send_paywall(m.chat.id, m.from_user.id)
    d, r = divmod(int(time.time() - START_TIME), 86400)
    h, r = divmod(r, 3600)
    mn, _ = divmod(r, 60)
    bot.reply_to(m, f"🟢 <b>حالة البوت: يعمل 24/7</b>\n⏱️ {d} يوم، {h} ساعة، {mn} دقيقة\n👥 المستخدمون: {len(FREE_USES)} | 💎 المشتركون: {len(PAID_USERS)}\n🛠️ <code>/testpay</code> لمعاينة الدفع", parse_mode="HTML")

@bot.message_handler(commands=['start', 'help'])
def welcome(m):
    uid = m.from_user.id
    parts = m.text.split()
    if len(parts) > 1 and parts[1].startswith("ref_"):
        try:
            ref_id = int(parts[1].replace("ref_", ""))
            if ref_id != uid and uid not in REFERRED_BY:
                REFERRED_BY[uid] = ref_id
                BONUS_USES[ref_id] = BONUS_USES.get(ref_id, 0) + 1
                bot.send_message(ref_id, "🎉 <b>مبروك!</b> انضم صديق عبر رابط دعوتك وحصلت على <b>فحص مجاني إضافي</b>!", parse_mode="HTML")
        except Exception:
            pass
    bot.send_message(m.chat.id, "🚗 <b>أهلاً بك في فاحص تقارير السيارات الذكي!</b>\n\n📸 <b>أرسل صورة ورقة فحص الكمبيوتر أو الفحص الدوري</b>، أو اكتب أكواد الأعطال ونوع السيارة، وسأعطيك فوراً:\n• شرح الأعطال باللهجة السعودية\n• تكلفة الإصلاح التقريبية في الورش\n• نصيحة الشراء والتفاوض مع البائع\n\n🎁 <i>لديك فحص مجاني أول لتجربة دقة البوت!</i>", parse_mode="HTML")

@bot.message_handler(content_types=['photo'])
def handle_photo(m):
    uid = m.from_user.id
    if uid in WAIT_RECEIPT:
        bot.reply_to(m, "⏳ <b>تم استلام صورة الإيصال بنجاح!</b>\nجاري مراجعتها وتفعيل اشتراكك خلال لحظات...", parse_mode="HTML")
        if ADMIN_ID:
            mk = InlineKeyboardMarkup()
            mk.add(InlineKeyboardButton("✅ اعتماد وتفعيل الاشتراك", callback_data=f"approve_{uid}"))
            try:
                bot.send_photo(ADMIN_ID, m.photo[-1].file_id, caption=f"💰 إيصال تحويل جديد (19 ريال)!\n👤 الاسم: {m.from_user.first_name}\n🆔 المعرف: <code>{uid}</code>", parse_mode="HTML", reply_markup=mk)
            except Exception:
                pass
        return
    if not can_use(uid):
        return send_paywall(m.chat.id, uid)
    w = bot.reply_to(m, "🔍 جاري قراءة ورقة الفحص وتحليل الأعطال...")
    img = bot.download_file(bot.get_file(m.photo[-1].file_id).file_path)
    ans = ask_vision(PROMPT_AR + ("\n" + m.caption if m.caption else ""), img)
    bot.edit_message_text(ans or "⚠️ تعذر قراءة الصورة حالياً، تأكد من وضوحها أو اكتب الأكواد نصاً.", m.chat.id, w.message_id, reply_markup=share_markup(uid))

@bot.message_handler(func=lambda m: True)
def handle_text(m):
    uid = m.from_user.id
    if not can_use(uid):
        return send_paywall(m.chat.id, uid)
    w = bot.reply_to(m, "🔍 جاري تحليل الأعطال وتقدير الأسعار...")
    bot.edit_message_text(ask_text(m.text), m.chat.id, w.message_id, reply_markup=share_markup(uid))

bot.infinity_polling()
