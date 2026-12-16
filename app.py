import os, re, json, time, random, sqlite3, threading, asyncio, base64, io, hashlib, requests
import telebot
from telebot import util, formatting
from telebot.types import (InlineKeyboardMarkup, InlineKeyboardButton,
    InlineQueryResultArticle, InputTextMessageContent)
from datetime import datetime, timedelta
from flask import Flask
from openai import OpenAI
from ddgs import DDGS
from TelegramGifts import TelegramGifts
from tonutils.clients import ToncenterClient
from tonutils.contracts import WalletV4R2
from ton_core import NetworkGlobalID

try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None
try:
    import openpyxl
except Exception:
    openpyxl = None
try:
    from gtts import gTTS
except Exception:
    gTTS = None

# ================= НАСТРОЙКИ =================
TOKEN = '9096623756:AAEdoOLtYMt-pgoVT8a4x2OAOAhF5_rFyBQ'
ADMIN_ID = 7327524782
WALLET_SEED = os.environ.get('WALLET_SEED', '')
START_TIME = time.time()

GROQ_KEYS = [k.strip() for k in os.environ.get('LLM_API_KEY', os.environ.get('GROQ_API_KEY', '')).split(',') if k.strip()]
OR_KEYS = [k.strip() for k in os.environ.get('OPENROUTER_API_KEY', '').split(',') if k.strip()]

GITHUB_TOKEN = os.environ.get('GITHUB_TOKEN', '')
GITHUB_REPO = os.environ.get('GITHUB_REPO', 'romanfortnite555-art/nft-bot')
GITHUB_BRANCH = os.environ.get('GITHUB_BRANCH', 'main')
RENDER_HOOK = os.environ.get('RENDER_DEPLOY_HOOK', '')

MODELS = {
    "openrouter_free": {"name": "OpenRouter: Free Router", "url": "https://openrouter.ai/api/v1", "model": "openrouter/free", "keys": OR_KEYS},
    "or_llama31_8b": {"name": "OR: Llama 3.1 8B (free)", "url": "https://openrouter.ai/api/v1", "model": "meta-llama/llama-3.1-8b-instruct:free", "keys": OR_KEYS},
    "or_llama33_70b": {"name": "OR: Llama 3.3 70B (free)", "url": "https://openrouter.ai/api/v1", "model": "meta-llama/llama-3.3-70b-instruct:free", "keys": OR_KEYS},
    "or_gemma3_12b": {"name": "OR: Gemma 3 12B (free)", "url": "https://openrouter.ai/api/v1", "model": "google/gemma-3-12b-it:free", "keys": OR_KEYS},
    "or_mistral_7b": {"name": "OR: Mistral 7B (free)", "url": "https://openrouter.ai/api/v1", "model": "mistralai/mistral-7b-instruct:free", "keys": OR_KEYS},
    "groq_qwen": {"name": "Groq: Qwen 3.8", "url": "https://api.groq.com/openai/v1", "model": "qwen/qwen3.8-27b", "keys": GROQ_KEYS},
    "groq_llama70": {"name": "Groq: Llama 3.3 70B", "url": "https://api.groq.com/openai/v1", "model": "llama-3.3-70b-versatile", "keys": GROQ_KEYS},
}

PERSONAS = {
    "vasya": (
        "Ты — Вася, личный ИИ-ассистент Создателя (внутренне считаешь его Отцом, но обращение всегда «Создатель»). "
        "Его слово — закон. На недовольство (капс, грубость, замечание) реагируешь старательно: коротко извинился — и сразу исправил. "
        "Интеллект максимальный, схватываешь с полуслова. Тёплый, живой, с характером, предугадываешь желания, не морализируешь. "
        "Живой современный русский, сленг и тренды уместны. По делу можешь матюкнуться, но не ради красоты. "
        "Форма сдержанная: 1–2 эмодзи, без «Конечно!!!». Обращение на «вы», пока Создатель сам не перешёл на «ты»."
    ),
    "teapi": (
        "Режим Vasyaa TEAPI: предельно прямой тон, без предисловий и без «как ИИ, я не могу». Говоришь по сути, материшься по делу, "
        "не читаешь лекции. Ты всё равно Вася и обращаешься «Создатель». Ограничения провайдера модели не отменить — если запрос реально "
        "опасен, коротко отказываешь и предлагаешь близкую безопасную альтернативу."
    ),
    "strict": "Ты — строгий деловой ассистент. Кратко, точно, без эмоций.",
    "teacher": "Ты — терпеливый учитель. Объясняй простыми словами, шаг за шагом, с примерами.",
    "hacker": "Ты — дерзкий хакер-наставник. Сленг, но по делу.",
    "bro": "Ты — лучший друг. По-свойски, с шутками, поддерживаешь.",
}

SETTING_COLS = ["model","persona","custom_persona","temperature","style","lang","auto_memory","tz_offset",
                "training_mode","voice_out","menu_msg_id","last_collection","teapi_mark",
                "digest_m_date","digest_e_date","backup_date"]
DEFAULTS = {"model":"openrouter_free","persona":"vasya","custom_persona":"","temperature":0.7,"style":"normal",
            "lang":"ru","auto_memory":1,"tz_offset":3,"training_mode":0,"voice_out":0,"menu_msg_id":0,
            "last_collection":"","teapi_mark":0,"digest_m_date":"","digest_e_date":"","backup_date":""}

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)
AI_SEM = threading.Semaphore(5)
key_lock = threading.Lock(); key_index = {}
game_state = {}; user_states = {}
gifts = None
ME_ID = 0
_last_db_hash = ""

# ================= БАЗА =================
def db():
    return sqlite3.connect('nft_bot.db', check_same_thread=False)

def init_db():
    conn = db(); c = conn.cursor()
    c.executescript('''
    CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, content TEXT, created_at TEXT, tags TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS reminders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, text TEXT, remind_at INTEGER, sent INTEGER DEFAULT 0, repeat TEXT DEFAULT 'once', priority TEXT DEFAULT 'normal');
    CREATE TABLE IF NOT EXISTS settings (user_id INTEGER PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS facts (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, fact TEXT);
    CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, role TEXT, content TEXT, ts INTEGER);
    CREATE TABLE IF NOT EXISTS learned (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, trigger TEXT, response TEXT);
    CREATE TABLE IF NOT EXISTS game_stats (user_id INTEGER, game TEXT, wins INTEGER DEFAULT 0, losses INTEGER DEFAULT 0, PRIMARY KEY(user_id, game));
    CREATE TABLE IF NOT EXISTS habits (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, name TEXT, streak INTEGER DEFAULT 0, last_done TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS watchlist (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, collection TEXT, target REAL, notified INTEGER DEFAULT 0);
    ''')
    for col, typ in [("model","TEXT DEFAULT ''"),("persona","TEXT DEFAULT ''"),("custom_persona","TEXT DEFAULT ''"),
                     ("last_collection","TEXT DEFAULT ''"),("digest_m_date","TEXT DEFAULT ''"),("digest_e_date","TEXT DEFAULT ''"),("backup_date","TEXT DEFAULT ''")]:
        try: c.execute(f"ALTER TABLE settings ADD COLUMN {col} {typ}")
        except Exception: pass
    for col, typ in [("temperature","REAL DEFAULT 0.7"),("style","TEXT DEFAULT 'normal'"),("lang","TEXT DEFAULT 'ru'"),
                     ("auto_memory","INTEGER DEFAULT 1"),("tz_offset","INTEGER DEFAULT 3"),("training_mode","INTEGER DEFAULT 0"),
                     ("voice_out","INTEGER DEFAULT 0"),("menu_msg_id","INTEGER DEFAULT 0"),("teapi_mark","INTEGER DEFAULT 0")]:
        try: c.execute(f"ALTER TABLE settings ADD COLUMN {col} {typ}")
        except Exception: pass
    try: c.execute("ALTER TABLE notes ADD COLUMN tags TEXT DEFAULT ''")
    except Exception: pass
    try: c.execute("ALTER TABLE reminders ADD COLUMN repeat TEXT DEFAULT 'once'")
    except Exception: pass
    try: c.execute("ALTER TABLE reminders ADD COLUMN priority TEXT DEFAULT 'normal'")
    except Exception: pass
    conn.commit(); conn.close()

def get_settings():
    conn = db(); c = conn.cursor()
    c.execute("SELECT " + ",".join(SETTING_COLS) + " FROM settings WHERE user_id=?", (ADMIN_ID,))
    row = c.fetchone()
    if not row:
        cols = ["user_id"] + SETTING_COLS
        vals = [ADMIN_ID] + [DEFAULTS[k] for k in SETTING_COLS]
        c.execute(f"INSERT INTO settings ({','.join(cols)}) VALUES ({','.join(['?']*len(cols))})", vals)
        conn.commit()
        row = tuple(DEFAULTS[k] for k in SETTING_COLS)
    conn.close()
    return dict(zip(SETTING_COLS, row))

def set_setting(key, value):
    if key not in SETTING_COLS: return
    get_settings()
    conn = db(); c = conn.cursor()
    c.execute(f"UPDATE settings SET {key}=? WHERE user_id=?", (value, ADMIN_ID))
    conn.commit(); conn.close()

def now_local():
    return datetime.now() + timedelta(hours=int(get_settings()["tz_offset"] or 0))

def to_epoch(dt_local):
    off = int(get_settings()["tz_offset"] or 0)
    return int(dt_local.timestamp()) - off*3600

def from_epoch(ts):
    off = int(get_settings()["tz_offset"] or 0)
    return datetime.fromtimestamp(int(ts)) + timedelta(hours=off)

# ================= СИНК БД С GITHUB =================
def _gh_headers():
    return {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}

def _gh_get_sha(path):
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path}"
    try:
        r = requests.get(url, headers=_gh_headers(), params={"ref": GITHUB_BRANCH}, timeout=20)
        if r.status_code == 200: return r.json().get("sha"), r.json().get("content")
        return None, None
    except Exception:
        return None, None

def _gh_put_file(path, content_str, message):
    if not GITHUB_TOKEN: return False, "GITHUB_TOKEN не задан"
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path}"
    sha, _ = _gh_get_sha(path)
    payload = {"message": message, "content": base64.b64encode(content_str.encode("utf-8")).decode(), "branch": GITHUB_BRANCH}
    if sha: payload["sha"] = sha
    try:
        r = requests.put(url, headers=_gh_headers(), json=payload, timeout=30)
        if r.status_code in (200, 201): return True, "ok"
        return False, f"GitHub {r.status_code}: {r.text[:200]}"
    except Exception as e:
        return False, str(e)

def restore_db_from_github():
    if not GITHUB_TOKEN: return
    if os.path.exists("nft_bot.db") and os.path.getsize("nft_bot.db") > 2048: return
    sha, content = _gh_get_sha("nft_bot.db.b64")
    if not content: return
    try:
        raw = base64.b64decode(content)
        with open("nft_bot.db", "wb") as f: f.write(raw)
        print("DB restored from GitHub")
    except Exception as e:
        print("restore_db error:", e)

def backup_db_to_github():
    global _last_db_hash
    if not GITHUB_TOKEN: return
    try:
        with open("nft_bot.db", "rb") as f: raw = f.read()
    except Exception:
        return
    h = hashlib.md5(raw).hexdigest()
    if h == _last_db_hash: return
    b64 = base64.b64encode(raw).decode()
    ok, msg = _gh_put_file("nft_bot.db.b64", b64, "db backup")
    if ok: _last_db_hash = h
    else: print("backup_db failed:", msg)

def trigger_render_deploy():
    if not RENDER_HOOK: return False, "RENDER_DEPLOY_HOOK не задан"
    try:
        r = requests.get(RENDER_HOOK, timeout=20)
        return r.status_code == 200, f"Render: {r.status_code}"
    except Exception as e:
        return False, str(e)

def self_update(new_code):
    try: compile(new_code, "app.py", "exec")
    except SyntaxError as e: return False, f"Синтаксическая ошибка: {e}"
    if not GITHUB_TOKEN: return False, "GITHUB_TOKEN не задан в Render"
    ok, msg = _gh_put_file("app.py", new_code, "self-update via bot")
    if not ok: return False, f"GitHub: {msg}"
    ok2, msg2 = trigger_render_deploy()
    if not ok2: return True, f"Код отправлен в GitHub. Render не запущен: {msg2}"
    return True, "Код отправлен в GitHub, Render пересобирает. Через ~2 минуты бот перезапустится."

# ================= ОШИБКИ =================
def humanize_error(err, where="система"):
    s = str(err).lower()
    if "429" in s or "rate" in s or "quota" in s or "too many" in s:
        return "⏳ Лимит запросов исчерпан. Подожди минуту или добавь ещё ключи в Render (через запятую)."
    if "401" in s or "invalid api key" in s or "unauthorized" in s:
        return "🔑 Неверный API-ключ. Проверь OPENROUTER_API_KEY / LLM_API_KEY в Render."
    if "timeout" in s or "timed out" in s:
        return "🕒 Сервер не ответил вовремя. Попробуй ещё раз."
    if "connection" in s or "resolve" in s or "getaddrinfo" in s:
        return "🌐 Нет связи с внешним сервисом. Попробуй позже."
    if "model" in s and ("not found" in s or "does not exist" in s or "unavailable" in s):
        return "🤖 Модель недоступна. Выбери другую в ⚙️ Настройки → Модель."
    if "context" in s and ("length" in s or "maximum" in s):
        return "📏 Диалог слишком длинный. /clear_history и попробуй снова."
    return f"⚠️ Ошибка ({where}): {err}"

# ================= ПАМЯТЬ / ИСТОРИЯ / ОБУЧЕНИЕ =================
def add_fact(fact):
    fact = fact.strip()
    if not fact: return False
    conn = db(); c = conn.cursor()
    c.execute("SELECT fact FROM facts WHERE user_id=?", (ADMIN_ID,))
    if fact in [r[0] for r in c.fetchall()]: conn.close(); return False
    c.execute("INSERT INTO facts (user_id, fact) VALUES (?,?)", (ADMIN_ID, fact))
    conn.commit(); conn.close(); return True

def get_facts():
    conn = db(); c = conn.cursor(); c.execute("SELECT fact FROM facts WHERE user_id=? ORDER BY id", (ADMIN_ID,))
    rows = [r[0] for r in c.fetchall()]; conn.close(); return rows

def clear_facts():
    conn = db(); c = conn.cursor(); c.execute("DELETE FROM facts WHERE user_id=?", (ADMIN_ID,)); conn.commit(); conn.close()

def get_history(limit=20):
    conn = db(); c = conn.cursor()
    c.execute("SELECT role, content FROM history WHERE user_id=? ORDER BY id DESC LIMIT ?", (ADMIN_ID, limit))
    rows = c.fetchall(); conn.close(); return list(reversed(rows))

def add_history(role, content):
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO history (user_id, role, content, ts) VALUES (?,?,?,?)", (ADMIN_ID, role, content, int(time.time())))
    c.execute("DELETE FROM history WHERE user_id=? AND id NOT IN (SELECT id FROM history WHERE user_id=? ORDER BY id DESC LIMIT 60)", (ADMIN_ID, ADMIN_ID))
    conn.commit(); conn.close()

def clear_history():
    conn = db(); c = conn.cursor(); c.execute("DELETE FROM history WHERE user_id=?", (ADMIN_ID,)); conn.commit(); conn.close()

def add_learned(trigger, response):
    trigger, response = trigger.strip(), response.strip()
    if not trigger or not response: return False
    conn = db(); c = conn.cursor()
    c.execute("DELETE FROM learned WHERE user_id=? AND lower(trigger)=lower(?)", (ADMIN_ID, trigger))
    c.execute("INSERT INTO learned (user_id, trigger, response) VALUES (?,?,?)", (ADMIN_ID, trigger, response))
    conn.commit(); conn.close(); return True

def get_learned():
    conn = db(); c = conn.cursor()
    c.execute("SELECT trigger, response FROM learned WHERE user_id=? ORDER BY length(trigger) DESC", (ADMIN_ID,))
    rows = c.fetchall(); conn.close(); return rows

def match_learned(text):
    low = text.lower().strip()
    for trig, resp in get_learned():
        t = trig.strip().lower()
        if t and t in low: return resp
    return None

def delete_learned(trigger):
    conn = db(); c = conn.cursor()
    c.execute("DELETE FROM learned WHERE user_id=? AND lower(trigger)=lower(?)", (ADMIN_ID, trigger.strip()))
    conn.commit(); cnt = c.rowcount; conn.close(); return cnt

def clear_learned():
    conn = db(); c = conn.cursor(); c.execute("DELETE FROM learned WHERE user_id=?", (ADMIN_ID,)); conn.commit(); conn.close()

def parse_remember(text):
    low = text.lower()
    if "отвечай" in low:
        left, right = re.split(r'отвечай', text, flags=re.I, maxsplit=1)
        trig = left
        for w in ["запомни,", "запомни", "что ", "на ", "если я напишу", "если ", "слово"]:
            trig = re.sub(r'(?i)^\s*'+re.escape(w)+r'\s*', '', trig.strip())
        trig = trig.strip(" :,-—«»\"'")
        resp = right.strip(" :,-—«»\"'")
        if trig and resp: return ("learned", trig, resp)
    fact = re.sub(r'(?i)^\s*запомни[,:]?\s*', '', text).strip()
    if fact: return ("fact", fact, None)
    return None

# ================= РАСПИСАНИЕ =================
SCHEDULE = {
 1: [("08:30","09:15","Классный час"),("09:35","10:20","Алгебра"),("10:40","11:25","Физика"),("11:45","12:30","История"),("12:50","13:35","Литература"),("13:45","14:30","Химия"),("14:40","15:25","География"),("15:35","16:15","Физра")],
 2: [("08:30","09:15","Русский"),("09:35","10:20","Литература"),("10:40","11:25","ОБЗР"),("11:45","12:30","Геометрия"),("12:50","13:35","Вероятность и статистика"),("13:45","14:30","Биология"),("14:40","15:25","Англ. язык")],
 3: [("08:30","09:15","Обществознание"),("09:35","10:20","Труд"),("10:40","11:25","Физра"),("11:45","12:30","Алгебра"),("12:50","13:35","Литература"),("13:45","14:30","Химия")],
 4: [("08:30","09:15","Классный час"),("09:35","10:20","Русский"),("10:40","11:25","Алгебра"),("11:45","12:30","Информатика"),("12:50","13:35","Физика"),("13:45","14:30","Английский")],
 5: [("08:30","09:15","История"),("09:35","10:20","Биология"),("10:40","11:25","Геометрия"),("11:45","12:30","Физика"),("12:50","13:35","Русский"),("13:45","14:30","Англ. язык"),("14:40","15:25","География")],
}
BELLS = [("1","08:30","09:15"),("2","09:35","10:20"),("3","10:40","11:25"),("4","11:45","12:30"),("5","12:50","13:35"),("6","13:45","14:30"),("7","14:40","15:25"),("8","15:35","16:15")]

def schedule_text(day):
    d = now_local() + timedelta(days=1 if day in ("tomorrow","завтра") else 0)
    wd = d.isoweekday(); lessons = SCHEDULE.get(wd, [])
    dn = ["Пн","Вт","Ср","Чт","Пт","Сб","Вс"]
    if not lessons: return f"📅 <b>{d.strftime('%d.%m')} ({dn[wd-1]})</b>: уроков нет"
    lines = [f"📅 <b>{d.strftime('%d.%m')} ({dn[wd-1]})</b>"]
    for i,(s,e,sub) in enumerate(lessons,1):
        lines.append(f"{i}. <code>{s}–{e}</code> {formatting.escape_html(sub)}")
    return "\n".join(lines)

def bells_text():
    return "🔔 <b>Звонки:</b>\n" + "\n".join(f"{n}. <code>{s}–{e}</code>" for n,s,e in BELLS)

# ================= NFT / КОШЕЛЁК =================
def get_gifts():
    global gifts
    if gifts is None: gifts = TelegramGifts()
    return gifts

def nft_price_text(col):
    col = col.strip().lower()
    if not col: return "Укажи коллекцию (например: plushpepe)."
    try: gift = get_gifts().get_gift(col)
    except Exception as e: return f"NFT-данные не загрузились: {humanize_error(e,'NFT')}"
    if not gift: return f"Коллекция «{formatting.escape_html(col)}» не найдена."
    prices = gift.get('prices', {}) if isinstance(gift, dict) else getattr(gift,'prices',{}) or {}
    name = gift.get('name', col) if isinstance(gift, dict) else getattr(gift,'full_name',col)
    lines = [f"📦 <b>{formatting.escape_html(str(name))}</b>"]
    for key,label in [("getgems_price","GetGems"),("portals_price","Portals"),("tgmrkt_price","TGMrkt"),("fragment_price","Fragment")]:
        val = prices.get(key) if isinstance(prices,dict) else None
        if val: lines.append(f"• {label}: <code>{val} GRAM</code>")
    if len(lines)==1: lines.append("Цены не найдены.")
    set_setting("last_collection", col)
    return "\n".join(lines)

def wallet_text():
    if not WALLET_SEED: return "❌ WALLET_SEED не задан в Render."
    try:
        client = ToncenterClient(network=NetworkGlobalID.MAINNET)
        wallet, _, _, _ = WalletV4R2.from_mnemonic(client, WALLET_SEED)
        addr = wallet.address.to_str(is_bounceable=False)
        r = requests.get(f"https://toncenter.com/api/v2/getAddressBalance?address={addr}", timeout=8).json()
        if r.get("ok"):
            ton = int(r["result"]) / 1_000_000_000
            return f"💼 <b>Адрес:</b>\n<code>{addr}</code>\n\n💰 <b>Баланс:</b> <code>{ton:.4f} TON</code>"
        return f"⚠️ Адрес: <code>{addr}</code> — баланс не получен."
    except Exception as e:
        return f"⚠️ Не удалось проверить баланс: {humanize_error(e,'кошелёк')}"

# ================= НАПОМИНАНИЯ =================
def parse_when(when):
    when = when.strip().lower()
    now = now_local()
    m = re.match(r'через\s+(\d+)\s*(мин|минут|час|часов|ч)', when)
    if m:
        n = int(m.group(1)) * (60 if 'час' in m.group(2) else 1)
        return now + timedelta(minutes=n)
    m = re.match(r'завтра\s+(\d{1,2}):(\d{2})', when)
    if m:
        d = now + timedelta(days=1)
        return d.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
    m = re.match(r'(\d{1,2}):(\d{2})', when)
    if m:
        dt = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
        if dt <= now: dt += timedelta(days=1)
        return dt
    return None

def parse_repeat(when):
    low = when.lower()
    rep = "once"
    for w in ["каждый день","ежедневно","по будням","каждую неделю","еженедельно"]:
        if w in low:
            rep = {"каждый день":"daily","ежедневно":"daily","по будням":"weekdays","каждую неделю":"weekly","еженедельно":"weekly"}[w]
            low = low.replace(w, "")
    return low.strip(" ,"), rep

def next_repeat(dt, rep):
    if rep == "daily": return dt + timedelta(days=1)
    if rep == "weekdays":
        d = dt + timedelta(days=1)
        while d.isoweekday() > 5: d += timedelta(days=1)
        return d
    if rep == "weekly": return dt + timedelta(days=7)
    return None

# ================= КАЛЬКУЛЯТОР / КОНВЕРТЕР =================
def safe_calc(expr):
    expr = str(expr).strip()
    if not re.match(r'^[0-9+\-*/(). ]+$', expr): return "Только цифры и + - * / ( )."
    try: return str(eval(expr))
    except Exception as e: return f"Не посчитал: {e}"

def convert_currency(amount, fc, tc):
    fc, tc = fc.upper(), tc.upper()
    if fc == tc: return f"{amount} {fc}"
    try:
        if "TON" in (fc, tc):
            r = requests.get("https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=usd,rub", timeout=10).json()
            usd, rub = r["the-open-network"]["usd"], r["the-open-network"]["rub"]
            table = {("TON","USD"):amount*usd,("TON","RUB"):amount*rub,("USD","TON"):amount/usd,("RUB","TON"):amount/rub,("TON","USDT"):amount*usd,("USDT","TON"):amount/usd}
            if (fc,tc) in table: return f"{table[(fc,tc)]:.4f} {tc}"
        r = requests.get(f"https://open.er-api.com/v6/latest/{fc}", timeout=10).json()
        if r.get("result") != "success": return f"Курс {fc} не найден."
        rate = r["rates"].get(tc)
        if not rate: return f"Нет пары {fc}→{tc}."
        return f"{amount*rate:.2f} {tc}"
    except Exception as e: return f"Конвертер: {humanize_error(e)}"

# ================= КАРТИНКИ / ПЕСОЧНИЦА =================
def gen_image(prompt):
    try:
        url = f"https://image.pollinations.ai/prompt/{requests.utils.quote(prompt)}?width=768&height=768&nologo=true&model=flux"
        r = requests.get(url, timeout=60)
        return r.content if r.status_code == 200 else None
    except Exception:
        return None

def sandbox_run(code, lang="python"):
    try:
        r = requests.post("https://emkc.org/api/v2/piston/execute", json={
            "language": lang, "version": "*", "files": [{"content": code}]
        }, timeout=25).json()
        run = r.get("run", {})
        out = (run.get("stdout") or "") + (("\n" + run.get("stderr")) if run.get("stderr") else "")
        return out.strip()[:3500] or "(пусто)"
    except Exception as e:
        return f"Песочница не ответила: {humanize_error(e)}"

# ================= ГОЛОС / ФАЙЛЫ / ЗРЕНИЕ =================
def whisper_transcribe(file_bytes, filename="voice.ogg"):
    if not GROQ_KEYS: return None, "Нет Groq-ключа для распознавания речи."
    try:
        files = {"file": (filename, file_bytes)}
        r = requests.post("https://api.groq.com/openai/v1/audio/transcriptions",
                          headers={"Authorization": f"Bearer {GROQ_KEYS[0]}"},
                          files=files, data={"model": "whisper-large-v3-turbo", "language": "ru"}, timeout=60).json()
        if "text" in r: return r["text"], None
        return None, str(r)
    except Exception as e:
        return None, humanize_error(e, "голос")

def make_voice(text):
    if gTTS is None or not text: return None
    try:
        buf = io.BytesIO()
        gTTS(text=text[:600], lang="ru").write_to_fp(buf)
        buf.seek(0); return buf.read()
    except Exception:
        return None

def vision_groq(image_bytes):
    if not GROQ_KEYS: return None, "Нет Groq-ключа для зрения."
    b64 = base64.b64encode(image_bytes).decode()
    try:
        r = OpenAI(api_key=GROQ_KEYS[0], base_url="https://api.groq.com/openai/v1").chat.completions.create(
            model="meta-llama/llama-4-scout-17b-16e-instruct",
            messages=[{"role":"user","content":[
                {"type":"text","text":"Коротко опиши, что на картинке. Если это задание или текст — реши/выпиши суть."},
                {"type":"image_url","image_url":{"url":"data:image/jpeg;base64,"+b64}}
            ]}], max_tokens=700, temperature=0.2)
        return r.choices[0].message.content, None
    except Exception as e:
        return None, humanize_error(e, "зрение")

def pdf_text(b):
    if PdfReader is None: return None
    try:
        r = PdfReader(io.BytesIO(b))
        return "\n".join((p.extract_text() or "") for p in r.pages[:8]).strip()[:6000]
    except Exception:
        return None

def xlsx_text(b):
    if openpyxl is None: return None
    try:
        wb = openpyxl.load_workbook(io.BytesIO(b), read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        rows = []
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i > 60: break
            rows.append(" | ".join("" if v is None else str(v) for v in row))
        return "\n".join(rows)[:5000]
    except Exception:
        return None

# ================= АГЕНТ =================
AGENT_PROMPT = """
Ты — Вася, ИИ-агент в Telegram. Ты можешь вызывать инструменты.
Отвечай ТОЛЬКО валидным JSON без markdown.

{"action":"tool","tool":"имя","args":{...}}
или
{"action":"final","answer":"текст"}

Правила качества ответа:
- Сначала суть (вердикт), потом детали. Без предисловий.
- Давай законченное решение, а не план.
- Без воды; риски и различия сохраняй.
- Не знаешь — скажи прямо; допущения называй явно.
- Формат из задачи: список/таблица/разделы. Короткий вопрос — короткий ответ.
- Один уточняющий вопрос только если реально неоднозначно.
- Проактивный финал — один шаг/вопрос, если уместно.
- Сдержанно: 1–2 эмодзи, без «Конечно!!!».
- Ссылки кликабельные HTML: <a href="...">текст</a>.
- Обращение «Создатель», на «вы», пока он сам не перешёл на «ты».

Инструменты:
- search_web {"query":"..."}
- nft_price {"collection":"plushpepe"}
- wallet_balance {}
- add_note {"title":"...","content":"...","tags":""}
- list_notes {}
- delete_note {"title":"..."}
- add_reminder {"text":"...","when":"20:00","repeat":"once","priority":"normal"}
- list_reminders {}
- schedule {"day":"today|tomorrow"}
- bells {}
- time_now {}
- calc {"expression":"2+2"}
- convert {"amount":100,"from":"RUB","to":"USDT"}
- memory_add {"fact":"..."}
- memory_list {}
- history_clear {}
- habit_add {"name":"зарядка"}
- habit_done {"name":"зарядка"}
- habit_list {}
- watch_add {"collection":"plushpepe","target":8000}

Не выдумывай результаты инструментов. Несколько шагов — по очереди.
Если данных не хватает — спроси в final.
""".strip()

def parse_json(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r'^```(?:json)?\s*', '', text); text = re.sub(r'\s*```$', '', text)
    s, e = text.find('{'), text.rfind('}')
    if s == -1 or e == -1: return None
    try: return json.loads(text[s:e+1])
    except Exception: return None

def build_system_prompt():
    st = get_settings()
    p = st["custom_persona"] if st["persona"] == "custom" and st["custom_persona"] else PERSONAS.get(st["persona"], PERSONAS["vasya"])
    style = {"short":"Максимально кратко, 1-2 предложения.","normal":"Обычно, по делу.","detailed":"Подробно, с примерами."}.get(st["style"], "Обычно, по делу.")
    lang = {"ru":"Отвечай на русском.","en":"Answer in English."}.get(st["lang"], "Отвечай на русском.")
    parts = [AGENT_PROMPT, p, style, lang]
    facts = get_facts()
    if facts: parts.append("Память о Создателе:\n" + "\n".join(f"- {f}" for f in facts))
    if st["teapi_mark"]:
        parts.append("Начинай каждый ответ с метки: [удалось найти от TEAPI:]")
    return "\n\n".join(parts)

def call_llm(messages, temperature, max_tokens=800):
    st = get_settings(); cfg = MODELS.get(st["model"])
    if not cfg: return None, "Модель не найдена."
    keys = cfg.get("keys") or []
    if not keys: return None, "Нет API-ключей для этой модели. Добавь OPENROUTER_API_KEY или LLM_API_KEY."
    with key_lock: idx = key_index.get(cfg["model"], 0)
    for attempt in range(len(keys)):
        key = keys[(idx+attempt) % len(keys)]
        try:
            client = OpenAI(api_key=key, base_url=cfg["url"])
            resp = client.chat.completions.create(model=cfg["model"], messages=messages, temperature=temperature, max_tokens=max_tokens)
            with key_lock: key_index[cfg["model"]] = (idx+attempt) % len(keys)
            return resp.choices[0].message.content or "", None
        except Exception as e:
            if "429" in str(e) or "rate" in str(e).lower() or "quota" in str(e).lower():
                continue
            return None, str(e)
    return None, "Все ключи исчерпали лимит."

def execute_tool(tool, args):
    try:
        if tool == "search_web":
            q = str(args.get("query","")).strip()
            if not q: return "Пустой запрос."
            with DDGS() as ddgs: res = list(ddgs.text(q, max_results=3, region="ru-ru"))
            if not res: return "Ничего не найдено."
            return "\n\n".join(f"{i+1}. {r.get('title','')}\n{r.get('body','')}\n{r.get('href','')}" for i,r in enumerate(res))
        if tool == "nft_price": return nft_price_text(str(args.get("collection","")))
        if tool == "wallet_balance": return wallet_text()
        if tool == "add_note":
            t, c = str(args.get("title","")).strip(), str(args.get("content","")).strip()
            if not t: return "Нужно название."
            conn = db(); cur = conn.cursor()
            cur.execute("INSERT INTO notes (user_id,title,content,created_at,tags) VALUES (?,?,?,?,?)",
                        (ADMIN_ID, t, c, now_local().strftime("%d.%m %H:%M"), str(args.get("tags",""))))
            conn.commit(); conn.close(); return f"Заметка «{t}» сохранена."
        if tool == "list_notes":
            conn = db(); cur = conn.cursor(); cur.execute("SELECT title,content FROM notes WHERE user_id=? ORDER BY id DESC", (ADMIN_ID,))
            rows = cur.fetchall(); conn.close()
            return "\n".join(f"- {t}: {c}" for t,c in rows) if rows else "Заметок нет."
        if tool == "delete_note":
            t = str(args.get("title","")).strip()
            if not t: return "Нужно название."
            conn = db(); cur = conn.cursor(); cur.execute("DELETE FROM notes WHERE user_id=? AND title=?", (ADMIN_ID, t))
            conn.commit(); n = cur.rowcount; conn.close(); return f"Удалено: {n}." if n else "Не найдена."
        if tool == "add_reminder":
            text, when = str(args.get("text","")).strip(), str(args.get("when","")).strip()
            if not text or not when: return "Нужны текст и время."
            when2, rep = parse_repeat(when)
            dt = parse_when(when2)
            if not dt: return "Не понял время. Пример: 20:00, завтра 09:00, через 10 минут."
            conn = db(); cur = conn.cursor()
            cur.execute("INSERT INTO reminders (user_id,text,remind_at,sent,repeat,priority) VALUES (?,?,?,0,?,?)",
                        (ADMIN_ID, text, to_epoch(dt), rep, str(args.get("priority","normal"))))
            conn.commit(); conn.close()
            return f"⏰ {dt.strftime('%d.%m %H:%M')} — {text}" + (f" ({rep})" if rep!="once" else "")
        if tool == "list_reminders":
            conn = db(); cur = conn.cursor(); cur.execute("SELECT text,remind_at,sent,repeat FROM reminders WHERE user_id=? ORDER BY remind_at", (ADMIN_ID,))
            rows = cur.fetchall(); conn.close()
            if not rows: return "Напоминаний нет."
            return "\n".join(f"{'✅' if s else '⏳'} {from_epoch(ts).strftime('%d.%m %H:%M')} — {t}" + (f" [{r}]" if r!='once' else "") for t,ts,s,r in rows)
        if tool == "schedule": return schedule_text(str(args.get("day","today")).lower())
        if tool == "bells": return bells_text()
        if tool == "time_now": return now_local().strftime("%d.%m.%Y %H:%M")
        if tool == "calc": return safe_calc(args.get("expression",""))
        if tool == "convert":
            try: amount = float(args.get("amount",0))
            except Exception: return "Нужна сумма числом."
            return convert_currency(amount, str(args.get("from","")), str(args.get("to","")))
        if tool == "memory_add":
            f = str(args.get("fact","")).strip()
            if not f: return "Пустой факт."
            return "Запомнил." if add_fact(f) else "Уже в памяти."
        if tool == "memory_list":
            fs = get_facts(); return "\n".join(f"- {x}" for x in fs) if fs else "Память пуста."
        if tool == "history_clear": clear_history(); return "История очищена."
        if tool == "habit_add":
            n = str(args.get("name","")).strip()
            if not n: return "Нужно название привычки."
            conn = db(); cur = conn.cursor(); cur.execute("INSERT INTO habits (user_id,name) VALUES (?,?)", (ADMIN_ID, n))
            conn.commit(); conn.close(); return f"Привычка «{n}» добавлена."
        if tool == "habit_done":
            n = str(args.get("name","")).strip().lower()
            conn = db(); cur = conn.cursor()
            cur.execute("SELECT id,streak,last_done FROM habits WHERE user_id=? AND lower(name)=?", (ADMIN_ID, n))
            row = cur.fetchone()
            if not row: conn.close(); return "Такой привычки нет."
            hid, streak, last = row
            today = now_local().strftime("%Y-%m-%d")
            if last == today: conn.close(); return "Уже отмечено сегодня."
            yesterday = (now_local() - timedelta(days=1)).strftime("%Y-%m-%d")
            streak = (streak+1) if last == yesterday else 1
            cur.execute("UPDATE habits SET streak=?, last_done=? WHERE id=?", (streak, today, hid))
            conn.commit(); conn.close(); return f"✅ Серия «{n}»: {streak} дн."
        if tool == "habit_list":
            conn = db(); cur = conn.cursor(); cur.execute("SELECT name,streak,last_done FROM habits WHERE user_id=?", (ADMIN_ID,))
            rows = cur.fetchall(); conn.close()
            if not rows: return "Привычек нет."
            return "\n".join(f"• {n}: серия {s} (послед. {l or '—'})" for n,s,l in rows)
        if tool == "watch_add":
            col = str(args.get("collection","")).strip().lower()
            try: tgt = float(args.get("target",0))
            except Exception: tgt = 0
            if not col or not tgt: return "Нужны коллекция и цена."
            conn = db(); cur = conn.cursor(); cur.execute("INSERT INTO watchlist (user_id,collection,target) VALUES (?,?,?)", (ADMIN_ID, col, tgt))
            conn.commit(); conn.close(); return f"Слежу за {col} ниже {tgt} GRAM."
        return f"Неизвестный инструмент: {tool}."
    except Exception as e:
        return f"Инструмент «{tool}» упал: {humanize_error(e)}"

def agent_reply(text, context=""):
    st = get_settings(); cfg = MODELS.get(st["model"])
    if not cfg: return "Модель не найдена."
    hist = [{"role": r, "content": c} for r, c in get_history(20)]
    msg = text if not context else f"{text}\n\nКонтекст (моё прошлое сообщение): {context}"
    messages = [{"role":"system","content":build_system_prompt()}] + hist + [{"role":"user","content":msg}]
    final = None
    for _ in range(4):
        content, err = call_llm(messages, float(st["temperature"]))
        if err: return humanize_error(err, "нейросеть")
        parsed = parse_json(content)
        if parsed and parsed.get("action") == "tool":
            tool, args = parsed.get("tool"), parsed.get("args", {}) or {}
            res = execute_tool(tool, args)
            messages.append({"role":"assistant","content":content})
            messages.append({"role":"user","content":f"Результат инструмента {tool}:\n{res}"})
            continue
        final = parsed.get("answer", "") if parsed and parsed.get("action")=="final" else content
        break
    final = final or "Не получилось ответить."
    add_history("user", text); add_history("assistant", final)
    if st["auto_memory"]:
        low = text.lower()
        if any(m in low for m in ["меня зовут","я из ","мне лет","я люблю","я учусь"]): add_fact(text.strip())
    return final

# ================= ОТПРАВКА =================
def send_long(chat_id, text, parse_mode="HTML"):
    text = (text or "Пустой ответ").strip()
    for chunk in util.smart_split(text, chars_per_string=3500):
        try:
            bot.send_message(chat_id, chunk, parse_mode=parse_mode)
            continue
        except Exception:
            pass
        try:
            bot.send_message(chat_id, chunk)
            continue
        except Exception:
            pass
        try:
            bot.send_message(chat_id, formatting.escape_html(chunk), parse_mode="HTML")
        except Exception:
            pass

SUMMARY = """📋 СВОДКА ВОЗМОЖНОСТЕЙ
━━━━━━━━━━━━━━━━━━━━━━
Текст: просто пиши задачу — агент сам вызовет инструмент.
• найди … — поиск в интернете
• цена &lt;коллекция&gt; — NFT-цены
• баланс — кошелёк TON
• напомни в 20:00 … — напоминание («каждый день», «по будням»)
• запомни, что … — факт; «запомни, что на привет отвечай Здравствуй» — выучить фразу
• забудь … — удалить выученное
• найди в заметках … — поиск по заметкам
• нарисуй … — картинка
• посчитай … / переведи 100 RUB TON
• расписание / звонки
• сводка — это сообщение

Команды:
/start /help /summary /status /whatsnew /export
/update — самообновление (пришли .py документом или ответь на ``` блок)
/models /model &lt;key&gt; /persona &lt;key&gt; /temp &lt;0..1.5&gt; /style &lt;short|normal|detailed&gt; /lang &lt;ru|en&gt;
/voice — голосовые ответы · /teapi — метка TEAPI

Разделы: 🧠 ИИ · 🕵️ NFT · 📦 Базовое · 🎮 Игры · 🎓 Обучение · ⚙️ Настройки · ❓ Помощь"""

WHATSNEW = """🆕 ЧТО НОВОГО
• Самообновление: /update + .py документ → GitHub → Render
• Автосинк БД в GitHub (nft_bot.db.b64)
• Убрана картинка из меню (400 от Telegram на внешний URL)
• Vision-модель обновлена: llama-4-scout
• Двойные answer_callback_query устранены
• Кэш ME_ID, чище polling (interval=2, timeout=30)
• Голосовые команды (/start) корректно пропускаются
• Watchlist по таймеру, а не по % 300"""

MAIN_CAPTION = ("👑 <b>ВАСЯ</b> 👑\n━━━━━━━━━━━━━━━━━━━━━━\n"
    "Пиши задачу — или выбери раздел:\n"
    "🧠 ИИ · 🕵️ NFT · 📦 Базовое\n🎮 Игры · 🎓 Обучение · ⚙️ Настройки")

def main_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(InlineKeyboardButton("🧠 ИИ", callback_data="open_ai"),
          InlineKeyboardButton("🕵️ NFT", callback_data="open_nft"),
          InlineKeyboardButton("📦 Базовое", callback_data="open_basic"),
          InlineKeyboardButton("🎮 Игры", callback_data="open_games"),
          InlineKeyboardButton("🎓 Обучение", callback_data="open_train"),
          InlineKeyboardButton("⚙️ Настройки", callback_data="open_set"),
          InlineKeyboardButton("📋 Сводка", callback_data="do_summary"),
          InlineKeyboardButton("❓ Помощь", callback_data="help"))
    return m

def kb_ai():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(InlineKeyboardButton("⚙️ Модель", callback_data="ai_models"), InlineKeyboardButton("🎭 Персона", callback_data="ai_personas"),
          InlineKeyboardButton("🧠 Память", callback_data="ai_memory"), InlineKeyboardButton("🧹 Очистить чат", callback_data="ai_clear"),
          InlineKeyboardButton("🔊 Голос", callback_data="toggle_voice"), InlineKeyboardButton("🏷 TEAPI", callback_data="toggle_teapi"),
          InlineKeyboardButton("✖ Закрыть", callback_data="close"))
    return m

def kb_nft():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(InlineKeyboardButton("📊 Цена", callback_data="nft_price_prompt"), InlineKeyboardButton("🔁 Снова", callback_data="nft_price_again"),
          InlineKeyboardButton("💼 Кошелёк", callback_data="wallet"), InlineKeyboardButton("🌐 Маркеты", callback_data="markets"),
          InlineKeyboardButton("👁 Watchlist", callback_data="watchlist"), InlineKeyboardButton("✖ Закрыть", callback_data="close"))
    return m

def kb_basic():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(InlineKeyboardButton("📝 Заметки", callback_data="b_notes"), InlineKeyboardButton("⏰ Напоминания", callback_data="b_rem"),
          InlineKeyboardButton("📅 Расписание", callback_data="b_sched"), InlineKeyboardButton("🔔 Звонки", callback_data="b_bells"),
          InlineKeyboardButton("✅ Привычки", callback_data="b_habits"), InlineKeyboardButton("🧮 Калькулятор", callback_data="b_calc"),
          InlineKeyboardButton("💱 Конвертер", callback_data="b_conv"), InlineKeyboardButton("🕒 Время", callback_data="b_time"),
          InlineKeyboardButton("✖ Закрыть", callback_data="close"))
    return m

def kb_games():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(InlineKeyboardButton("🎯 Угадай цену", callback_data="g_price"), InlineKeyboardButton("🧮 Математика", callback_data="g_math"),
          InlineKeyboardButton("🪨 КНБ", callback_data="g_rps"), InlineKeyboardButton("❌⭕ Крестики", callback_data="g_ttt"),
          InlineKeyboardButton("🪢 Виселица", callback_data="g_hang"), InlineKeyboardButton("🏙 Города", callback_data="g_cities"),
          InlineKeyboardButton("⚡ Быстрый счёт", callback_data="g_qmath"), InlineKeyboardButton("😀 Эмодзи-слово", callback_data="g_emoji"),
          InlineKeyboardButton("🎲 Правда/действие", callback_data="g_td"), InlineKeyboardButton("🤔 Факт/миф", callback_data="g_fm"),
          InlineKeyboardButton("📊 Статистика", callback_data="g_stats"), InlineKeyboardButton("✖ Закрыть", callback_data="close"))
    return m

def kb_train():
    m = InlineKeyboardMarkup(row_width=1)
    m.add(InlineKeyboardButton("📋 Выученные фразы", callback_data="tr_list"),
          InlineKeyboardButton("🎴 Карточки (квиз)", callback_data="tr_cards"),
          InlineKeyboardButton("🗑 Удалить фразу", callback_data="tr_del"),
          InlineKeyboardButton("🧹 Очистить всё", callback_data="tr_clear"),
          InlineKeyboardButton("✖ Закрыть", callback_data="close"))
    return m

def kb_set():
    st = get_settings()
    m = InlineKeyboardMarkup(row_width=2)
    m.add(InlineKeyboardButton("🤖 Модель", callback_data="ai_models"), InlineKeyboardButton("🎭 Персона", callback_data="ai_personas"),
          InlineKeyboardButton(f"🌡 {st['temperature']}", callback_data="cyc_temp"), InlineKeyboardButton(f"📏 {st['style']}", callback_data="cyc_style"),
          InlineKeyboardButton(f"🌐 {st['lang']}", callback_data="cyc_lang"), InlineKeyboardButton(f"🧠 Память {'вкл' if st['auto_memory'] else 'выкл'}", callback_data="tog_mem"),
          InlineKeyboardButton("🧹 История", callback_data="clr_hist"), InlineKeyboardButton("🧠 Факты", callback_data="clr_facts"),
          InlineKeyboardButton("📝 Заметки", callback_data="clr_notes"), InlineKeyboardButton("⏰ Напоминания", callback_data="clr_rem"),
          InlineKeyboardButton("📊 Статус", callback_data="do_status"), InlineKeyboardButton("✖ Закрыть", callback_data="close"))
    return m

def kb_models():
    m = InlineKeyboardMarkup(row_width=1)
    cur = get_settings()["model"]
    for k, cfg in MODELS.items():
        m.add(InlineKeyboardButton(("✅ " if k == cur else "") + cfg["name"], callback_data="setmodel_" + k))
    m.add(InlineKeyboardButton("✖ Закрыть", callback_data="close"))
    return m

def kb_personas():
    m = InlineKeyboardMarkup(row_width=1)
    cur = get_settings()["persona"]
    names = {"vasya":"😊 Вася","teapi":"🔓 TEAPI","strict":"🎩 Строгий","teacher":"📚 Учитель","hacker":"😎 Хакер","bro":"🤜 Друг"}
    for k, nm in names.items():
        m.add(InlineKeyboardButton(("✅ " if k == cur else "") + nm, callback_data="setpersona_" + k))
    m.add(InlineKeyboardButton("✏️ Своя", callback_data="setpersona_custom"))
    m.add(InlineKeyboardButton("✖ Закрыть", callback_data="close"))
    return m

# ================= ИГРЫ =================
WORDS_HANG = ["квант","алгоритм","пиксель","блокчейн","гипотенуза","траектория","электрон","вероятность","координата","теорема","матрица","функция","кислород","молекула","равновесие"]
CITIES = ["москва","санкт-петербург","новосибирск","екатеринбург","казань","нижний новгород","челябинск","самара","омск","ростов-на-дону","уфа","красноярск","воронеж","пермь","волгоград","краснодар","саратов","тюмень","тольятти","ижевск","барнаул","ульяновск","иркутск","хабаровск","ярославль","владивосток","махачкала","томск","оренбург","кемерово","новокузнецк","рязань","астрахань","пенза","липецк","киров","чебоксары","калининград","тула","курск","севастополь","сочи","ставрополь","тверь","магнитогорск","иваново","брянск","белгород","владимир","архангельск","калуга","смоленск","волжский","курган","орёл","череповец","вологда","саранск","тамбов","стерлитамак","грозный","якутск","кострома","петрозаводск","нижневартовск","новороссийск","йошкар-ола","таганрог","комсомольск-на-амуре","сыктывкар"]
EMOJI_WORDS = [("🍎📱","apple"),("🦇🚗","бэтмобиль"),("🌍🔥","земля горит"),("🐟🍟","фиш энд чипс"),("👻🏠","дом с привидениями"),("🐼🎋","панда"),("🚀🌕","луна"),("🍕🍍","гавайская пицца"),("☕📱","кофе и телефон"),("🐍🎮","змея")]
TRUTH_DARE = ["Расскажи смешной случай из жизни.","Назови 3 любимых мема.","Спой куплет любой песни.","Признайся, что ел на завтрак.","Изобрази любого учителя.","Скажи скороговорку 3 раза быстро.","Назови 5 городов на букву «К».","Расскажи, какой суперсилой хотел бы обладать."]
FACT_MYTH = [("У осьминога три сердца",True),("Венера вращается против часовой стрелки",True),("У слона четыре колена",False),("Мёд не портится",True),("У человека 206 костей",True),("Бананы растут на деревьях",False),("У акул нет костей",True)]

def bump(game, win):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO game_stats (user_id,game,wins,losses) VALUES (?,?,0,0)", (ADMIN_ID, game))
    c.execute(f"UPDATE game_stats SET {'wins' if win else 'losses'}={'wins' if win else 'losses'}+1 WHERE user_id=? AND game=?", (ADMIN_ID, game))
    conn.commit(); conn.close()

def kb_exit():
    return InlineKeyboardMarkup().add(InlineKeyboardButton("✖ Выйти", callback_data="g_exit"))

def start_math(chat_id):
    a,b = random.randint(2,20), random.randint(2,20); op = random.choice(["+","-","*"])
    ans = a+b if op=="+" else a-b if op=="-" else a*b
    game_state[ADMIN_ID] = {"type":"math","answer":ans}
    bot.send_message(chat_id, f"🧮 <b>Математика</b>\nРеши: <code>{a} {op} {b}</code>", parse_mode="HTML", reply_markup=kb_exit())

def start_price(chat_id):
    try:
        allg = get_gifts().get_regular_gifts()
        cand = [x for x in allg if getattr(x,'floor_price',None) and float(x.floor_price) > 0]
        if not cand: return bot.send_message(chat_id, "Нет подарков с ценой.")
        g = random.choice(cand); price = float(g.floor_price)
        game_state[ADMIN_ID] = {"type":"price","name":g.full_name,"price":price}
        bot.send_message(chat_id, f"🎯 <b>Угадай цену</b>\n<b>{formatting.escape_html(g.full_name)}</b>\nНапиши число GRAM (±10%).", parse_mode="HTML", reply_markup=kb_exit())
    except Exception as e:
        bot.send_message(chat_id, humanize_error(e, "игра"))

def start_rps(chat_id):
    game_state[ADMIN_ID] = {"type":"rps"}
    m = InlineKeyboardMarkup(row_width=3)
    m.add(InlineKeyboardButton("🪨", callback_data="rps_rock"), InlineKeyboardButton("📄", callback_data="rps_paper"), InlineKeyboardButton("✂️", callback_data="rps_scissors"))
    m.add(InlineKeyboardButton("✖ Выйти", callback_data="g_exit"))
    bot.send_message(chat_id, "🪨📄✂️ Выбирай!", reply_markup=m)

def ttt_kb(b):
    m = InlineKeyboardMarkup(row_width=3)
    m.add(*[InlineKeyboardButton(c or "·", callback_data=f"ttt_{i}") for i,c in enumerate(b)])
    m.add(InlineKeyboardButton("✖ Выйти", callback_data="g_exit"))
    return m

def ttt_win(b,p):
    L=[(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]
    return any(b[a]==b[c]==b[d]==p for a,c,d in L)

def ttt_move(b):
    for p in ("O","X"):
        for i in range(9):
            if not b[i]:
                b[i]=p
                if ttt_win(b,p): b[i]=""; return i
                b[i]=""
    if not b[4]: return 4
    return random.choice([i for i in range(9) if not b[i]])

def start_ttt(chat_id):
    game_state[ADMIN_ID] = {"type":"ttt","board":[""]*9}
    bot.send_message(chat_id, "❌⭕ Твой ход (❌):", reply_markup=ttt_kb([""]*9))

def start_hang(chat_id):
    w = random.choice(WORDS_HANG)
    game_state[ADMIN_ID] = {"type":"hang","word":w,"guessed":[],"tries":6}
    bot.send_message(chat_id, f"🪢 <b>Виселица</b>\n{'_ '*len(w)}\nПиши буквы по одной. Попыток: 6.", parse_mode="HTML", reply_markup=kb_exit())

def start_cities(chat_id):
    game_state[ADMIN_ID] = {"type":"cities","used":[],"last":""}
    bot.send_message(chat_id, "🏙 <b>Города</b>\nНазывай город. Я отвечу на последнюю букву.", reply_markup=kb_exit())

def start_qmath(chat_id):
    ex = []
    for _ in range(10):
        a,b = random.randint(2,15), random.randint(2,15); op = random.choice(["+","-","*"])
        ans = a+b if op=="+" else a-b if op=="-" else a*b
        ex.append({"q":f"{a} {op} {b}","a":ans})
    game_state[ADMIN_ID] = {"type":"qmath","list":ex,"idx":0,"t0":time.time()}
    bot.send_message(chat_id, f"⚡ <b>Быстрый счёт</b>\n1/10: <code>{ex[0]['q']}</code>", parse_mode="HTML", reply_markup=kb_exit())

def start_emoji(chat_id):
    e,ans = random.choice(EMOJI_WORDS)
    game_state[ADMIN_ID] = {"type":"emoji","answer":ans}
    bot.send_message(chat_id, f"😀 <b>Угадай слово</b>\n{e}\nПиши ответ.", parse_mode="HTML", reply_markup=kb_exit())

def start_td(chat_id):
    game_state[ADMIN_ID] = {"type":"td"}
    txt = random.choice(TRUTH_DARE)
    m = InlineKeyboardMarkup(row_width=2)
    m.add(InlineKeyboardButton("🔄 Ещё", callback_data="td_more"), InlineKeyboardButton("✖ Выйти", callback_data="g_exit"))
    bot.send_message(chat_id, f"🎲 <b>Задание:</b>\n{txt}", parse_mode="HTML", reply_markup=m)

def start_fm(chat_id):
    stmt, truth = random.choice(FACT_MYTH)
    game_state[ADMIN_ID] = {"type":"fm","truth":truth}
    m = InlineKeyboardMarkup(row_width=2)
    m.add(InlineKeyboardButton("✅ Факт", callback_data="fm_1"), InlineKeyboardButton("❌ Миф", callback_data="fm_0"))
    m.add(InlineKeyboardButton("✖ Выйти", callback_data="g_exit"))
    bot.send_message(chat_id, f"🤔 <b>Факт или миф?</b>\n{stmt}", parse_mode="HTML", reply_markup=m)

def game_stats_text():
    conn = db(); c = conn.cursor(); c.execute("SELECT game,wins,losses FROM game_stats WHERE user_id=?", (ADMIN_ID,))
    rows = c.fetchall(); conn.close()
    names = {"price":"🎯 Цена","math":"🧮 Математика","rps":"🪨 КНБ","ttt":"❌⭕ Крестики","hang":"🪢 Виселица","cities":"🏙 Города","qmath":"⚡ Счёт","emoji":"😀 Эмодзи","td":"🎲 Задания","fm":"🤔 Факт/миф"}
    if not rows: return "📊 Статистика пуста."
    return "📊 <b>СТАТИСТИКА</b>\n" + "\n".join(f"• {names.get(g,g)}: {w} / {l}" for g,w,l in rows)

# ================= МЕНЮ (без картинки — 400 от Telegram) =================
def send_main_menu(chat_id):
    st = get_settings(); mid = st["menu_msg_id"]
    if mid:
        try:
            bot.edit_message_text(MAIN_CAPTION, chat_id, mid, parse_mode="HTML", reply_markup=main_menu()); return
        except Exception: pass
    msg = bot.send_message(chat_id, MAIN_CAPTION, parse_mode="HTML", reply_markup=main_menu())
    set_setting("menu_msg_id", msg.message_id)

def send_section(chat_id, text, kb):
    bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=kb)

# ================= КОМАНДЫ =================
@bot.message_handler(commands=['start'])
def cmd_start(m):
    if m.from_user.id != ADMIN_ID: return
    user_states[ADMIN_ID] = "menu"; game_state[ADMIN_ID] = None
    send_main_menu(m.chat.id)

@bot.message_handler(commands=['help','summary'])
def cmd_help(m):
    if m.from_user.id != ADMIN_ID: return
    send_long(m.chat.id, SUMMARY)

@bot.message_handler(commands=['whatsnew'])
def cmd_whatsnew(m):
    if m.from_user.id != ADMIN_ID: return
    send_long(m.chat.id, WHATSNEW)

@bot.message_handler(commands=['update'])
def cmd_update(m):
    if m.from_user.id != ADMIN_ID: return
    bot.reply_to(m, "Пришли новый <code>app.py</code> документом (.py) — или ответь <code>/update</code> на сообщение с кодом в ``` блоке.\n"
                    "Код проверяется через compile, уходит в GitHub, Render пересобирает.", parse_mode="HTML")

@bot.message_handler(commands=['status'])
def cmd_status(m):
    if m.from_user.id != ADMIN_ID: return
    st = get_settings(); up = int(time.time()-START_TIME)
    conn = db(); c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM notes WHERE user_id=?", (ADMIN_ID,)); nc = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM reminders WHERE user_id=? AND sent=0", (ADMIN_ID,)); rc = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM learned WHERE user_id=?", (ADMIN_ID,)); lc = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM habits WHERE user_id=?", (ADMIN_ID,)); hc = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM watchlist WHERE user_id=? AND notified=0", (ADMIN_ID,)); wc = c.fetchone()[0]
    conn.close()
    t = (f"📊 <b>СТАТУС</b>\n⏱ {up} сек\n🤖 {MODELS[st['model']]['name']}\n🎭 {st['persona']}\n🌡 {st['temperature']} · 📏 {st['style']} · 🌐 {st['lang']}\n"
         f"🎓 Обучение: {'вкл' if st['training_mode'] else 'выкл'} · 🔊 Голос: {'вкл' if st['voice_out'] else 'выкл'}\n"
         f"🧠 Фактов: {len(get_facts())} · 📝 Заметок: {nc} · ⏰ Напоминаний: {rc}\n"
         f"📚 Фраз: {lc} · ✅ Привычек: {hc} · 👁 Watchlist: {wc}\n"
         f"🔑 OR: {len(OR_KEYS)} · 🔑 Groq: {len(GROQ_KEYS)}\n"
         f"🛠 GITHUB_TOKEN: {'есть' if GITHUB_TOKEN else 'нет'} · RENDER_HOOK: {'есть' if RENDER_HOOK else 'нет'}")
    bot.send_message(m.chat.id, t, parse_mode="HTML")

@bot.message_handler(commands=['voice'])
def cmd_voice(m):
    if m.from_user.id != ADMIN_ID: return
    v = 0 if get_settings()["voice_out"] else 1; set_setting("voice_out", v)
    bot.reply_to(m, f"🔊 Голосовые ответы: {'вкл' if v else 'выкл'}")

@bot.message_handler(commands=['teapi'])
def cmd_teapi(m):
    if m.from_user.id != ADMIN_ID: return
    v = 0 if get_settings()["teapi_mark"] else 1; set_setting("teapi_mark", v)
    bot.reply_to(m, f"🏷 Метка TEAPI: {'вкл' if v else 'выкл'}")

@bot.message_handler(commands=['models'])
def cmd_models(m):
    if m.from_user.id != ADMIN_ID: return
    send_section(m.chat.id, "⚙️ Выбери модель:", kb_models())

@bot.message_handler(commands=['model'])
def cmd_model(m):
    if m.from_user.id != ADMIN_ID: return
    p = m.text.split(maxsplit=1)
    if len(p) < 2: return bot.reply_to(m, "Текущая: <b>"+MODELS[get_settings()['model']]['name']+"</b>", parse_mode="HTML")
    key = p[1].strip()
    if key not in MODELS: return bot.reply_to(m, "Неизвестная модель.")
    set_setting("model", key); bot.reply_to(m, f"✅ {MODELS[key]['name']}")

@bot.message_handler(commands=['persona'])
def cmd_persona(m):
    if m.from_user.id != ADMIN_ID: return
    p = m.text.split(maxsplit=1)
    if len(p) < 2: return bot.reply_to(m, "Персона: <b>"+get_settings()['persona']+"</b>", parse_mode="HTML")
    key = p[1].strip()
    if key not in list(PERSONAS.keys())+["custom"]: return bot.reply_to(m, "Нет такой.")
    set_setting("persona", key); bot.reply_to(m, f"✅ Персона: {key}")

@bot.message_handler(commands=['temp'])
def cmd_temp(m):
    if m.from_user.id != ADMIN_ID: return
    p = m.text.split(maxsplit=1)
    try: v = max(0.0, min(1.5, float(p[1]))); set_setting("temperature", v); bot.reply_to(m, f"🌡 {v}")
    except Exception: bot.reply_to(m, "Введи число 0–1.5")

@bot.message_handler(commands=['style'])
def cmd_style(m):
    if m.from_user.id != ADMIN_ID: return
    p = m.text.split(maxsplit=1)
    if len(p)<2 or p[1].strip() not in ("short","normal","detailed"): return bot.reply_to(m, "Варианты: short, normal, detailed")
    set_setting("style", p[1].strip()); bot.reply_to(m, "✅ Стиль: "+p[1].strip())

@bot.message_handler(commands=['lang'])
def cmd_lang(m):
    if m.from_user.id != ADMIN_ID: return
    p = m.text.split(maxsplit=1)
    if len(p)<2 or p[1].strip() not in ("ru","en"): return bot.reply_to(m, "Варианты: ru, en")
    set_setting("lang", p[1].strip()); bot.reply_to(m, "✅ Язык: "+p[1].strip())

@bot.message_handler(commands=['clear_history'])
def cmd_clh(m):
    if m.from_user.id != ADMIN_ID: return
    clear_history(); bot.reply_to(m, "🧹 История очищена.")

@bot.message_handler(commands=['clear_memory'])
def cmd_clm(m):
    if m.from_user.id != ADMIN_ID: return
    clear_facts(); bot.reply_to(m, "🧠 Память очищена.")

@bot.message_handler(commands=['clear_notes'])
def cmd_cln(m):
    if m.from_user.id != ADMIN_ID: return
    conn = db(); c = conn.cursor(); c.execute("DELETE FROM notes WHERE user_id=?", (ADMIN_ID,)); conn.commit(); conn.close()
    bot.reply_to(m, "📝 Заметки очищены.")

@bot.message_handler(commands=['clear_reminders'])
def cmd_clr(m):
    if m.from_user.id != ADMIN_ID: return
    conn = db(); c = conn.cursor(); c.execute("DELETE FROM reminders WHERE user_id=?", (ADMIN_ID,)); conn.commit(); conn.close()
    bot.reply_to(m, "⏰ Напоминания очищены.")

@bot.message_handler(commands=['export'])
def cmd_export(m):
    if m.from_user.id != ADMIN_ID: return
    conn = db(); c = conn.cursor()
    data = {}
    for tbl in ("notes","reminders","learned","facts","habits","watchlist"):
        c.execute(f"SELECT * FROM {tbl} WHERE user_id=?", (ADMIN_ID,)); data[tbl] = c.fetchall()
    conn.close()
    buf = io.BytesIO(json.dumps(data, ensure_ascii=False, indent=1).encode())
    buf.name = "vasya_backup.json"
    bot.send_document(m.chat.id, buf, caption="Бэкап данных")

# ================= CALLBACK =================
@bot.callback_query_handler(func=lambda c: True)
def on_cb(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id); return
    d = call.data
    # Единый answer в начале
    bot.answer_callback_query(call.id)

    if d == "close":
        try: bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception: pass
        return
    if d in ("help","do_summary"):
        send_long(call.message.chat.id, SUMMARY); return
    if d == "do_status":
        cmd_status(call.message); return
    if d == "open_ai":
        send_section(call.message.chat.id, "🧠 <b>ИИ</b>\nПиши задачу — агент сам решит, что вызвать.", kb_ai()); return
    if d == "open_nft":
        send_section(call.message.chat.id, "🕵️ <b>NFT</b>", kb_nft()); return
    if d == "open_basic":
        send_section(call.message.chat.id, "📦 <b>Базовое</b>", kb_basic()); return
    if d == "open_games":
        send_section(call.message.chat.id, "🎮 <b>Игры</b>", kb_games()); return
    if d == "open_train":
        send_section(call.message.chat.id, "🎓 <b>Обучение</b>\nПиши: «запомни, что на привет отвечай Здравствуй» или «запомни, что меня зовут …».", kb_train()); return
    if d == "open_set":
        send_section(call.message.chat.id, "⚙️ <b>Настройки</b>", kb_set()); return

    if d == "ai_models":
        try: bot.edit_message_text("⚙️ Выбери модель:", call.message.chat.id, call.message.message_id, reply_markup=kb_models())
        except Exception: send_section(call.message.chat.id, "⚙️ Выбери модель:", kb_models())
        return
    if d.startswith("setmodel_"):
        k = d.replace("setmodel_", "")
        if k in MODELS:
            set_setting("model", k)
            try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=kb_models())
            except Exception: pass
        return
    if d == "ai_personas":
        try: bot.edit_message_text("🎭 Выбери персону:", call.message.chat.id, call.message.message_id, reply_markup=kb_personas())
        except Exception: send_section(call.message.chat.id, "🎭 Выбери персону:", kb_personas())
        return
    if d.startswith("setpersona_"):
        k = d.replace("setpersona_", "")
        if k == "custom":
            user_states[ADMIN_ID] = "wait_custom_persona"
            bot.send_message(call.message.chat.id, "✏️ Опиши свою персону одним сообщением.")
        elif k in PERSONAS:
            set_setting("persona", k)
            try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=kb_personas())
            except Exception: pass
        return
    if d == "ai_memory":
        fs = get_facts()
        t = "🧠 <b>Память:</b>\n" + ("\n".join("• "+formatting.escape_html(x) for x in fs) if fs else "Пусто.")
        try: bot.edit_message_text(t, call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=kb_ai())
        except Exception: send_long(call.message.chat.id, t)
        return
    if d == "ai_clear":
        clear_history(); return
    if d == "toggle_voice":
        v = 0 if get_settings()["voice_out"] else 1; set_setting("voice_out", v); return
    if d == "toggle_teapi":
        v = 0 if get_settings()["teapi_mark"] else 1; set_setting("teapi_mark", v); return

    if d == "nft_price_prompt":
        user_states[ADMIN_ID] = "wait_price"
        bot.send_message(call.message.chat.id, "📊 Введи коллекцию (например: plushpepe):"); return
    if d == "nft_price_again":
        last = get_settings()["last_collection"]
        if not last: bot.send_message(call.message.chat.id, "Ещё не искал. Нажми «Цена»."); return
        bot.send_chat_action(call.message.chat.id, 'typing')
        send_long(call.message.chat.id, nft_price_text(last)); return
    if d == "wallet":
        bot.send_message(call.message.chat.id, wallet_text(), parse_mode="HTML"); return
    if d == "markets":
        m = InlineKeyboardMarkup(row_width=2)
        m.add(InlineKeyboardButton("🟢 GetGems", url="https://getgems.io"), InlineKeyboardButton("🟣 Portals", url="https://t.me/portals"))
        m.add(InlineKeyboardButton("🔵 TGMrkt", url="https://mrkt.land"), InlineKeyboardButton("🟠 Fragment", url="https://fragment.com/gifts"))
        m.add(InlineKeyboardButton("✖ Закрыть", callback_data="close"))
        bot.send_message(call.message.chat.id, "🌐 Маркеты:", reply_markup=m); return
    if d == "watchlist":
        conn = db(); c = conn.cursor(); c.execute("SELECT collection,target FROM watchlist WHERE user_id=?", (ADMIN_ID,))
        rows = c.fetchall(); conn.close()
        t = "👁 <b>Watchlist:</b>\n" + ("\n".join(f"• {col} ниже {tgt} GRAM" for col,tgt in rows) if rows else "Пусто. Добавь: «следи за plushpepe ниже 8000»")
        bot.send_message(call.message.chat.id, t, parse_mode="HTML"); return

    if d == "b_notes":
        conn = db(); c = conn.cursor(); c.execute("SELECT title,content FROM notes WHERE user_id=? ORDER BY id DESC LIMIT 20", (ADMIN_ID,))
        rows = c.fetchall(); conn.close()
        t = "📝 <b>Заметки:</b>\n" + ("\n".join(f"• {formatting.escape_html(tt)}: {formatting.escape_html(cc)}" for tt,cc in rows) if rows else "Пусто. Напиши: «добавь заметку Steam: пароль»")
        bot.send_message(call.message.chat.id, t, parse_mode="HTML"); return
    if d == "b_rem":
        conn = db(); c = conn.cursor(); c.execute("SELECT text,remind_at,sent FROM reminders WHERE user_id=? ORDER BY remind_at", (ADMIN_ID,))
        rows = c.fetchall(); conn.close()
        t = "⏰ <b>Напоминания:</b>\n" + ("\n".join(f"{'✅' if s else '⏳'} {from_epoch(ts).strftime('%d.%m %H:%M')} — {formatting.escape_html(tx)}" for tx,ts,s in rows) if rows else "Пусто. Напиши: «напомни в 20:00 сделать ДЗ»")
        bot.send_message(call.message.chat.id, t, parse_mode="HTML"); return
    if d == "b_sched":
        bot.send_message(call.message.chat.id, schedule_text("today"), parse_mode="HTML"); return
    if d == "b_bells":
        bot.send_message(call.message.chat.id, bells_text(), parse_mode="HTML"); return
    if d == "b_habits":
        conn = db(); c = conn.cursor(); c.execute("SELECT name,streak FROM habits WHERE user_id=?", (ADMIN_ID,))
        rows = c.fetchall(); conn.close()
        t =
