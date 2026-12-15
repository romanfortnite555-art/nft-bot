import os
import re
import json
import time
import random
import sqlite3
import threading
import requests
import telebot
from telebot import util, formatting
from datetime import datetime, timedelta
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from flask import Flask
from openai import OpenAI
from ddgs import DDGS
from TelegramGifts import TelegramGifts
from tonutils.clients import ToncenterClient
from tonutils.contracts import WalletV4R2
from ton_core import NetworkGlobalID

# ================= НАСТРОЙКИ =================
TOKEN = '9096623756:AAEdoOLtYMt-pgoVT8a4x2OAOAhF5_rFyBQ'
ADMIN_ID = 7327524782
WALLET_SEED = os.environ.get('WALLET_SEED', '')
START_TIME = time.time()
WELCOME_IMG = "https://i.ibb.co/3WqXG6Z/plush-pepe.png"

OR_KEYS = [k.strip() for k in os.environ.get('OPENROUTER_API_KEY', '').split(',') if k.strip()]
GROQ_KEYS = [k.strip() for k in os.environ.get('LLM_API_KEY', os.environ.get('GROQ_API_KEY', '')).split(',') if k.strip()]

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
    "vasya": "Ты — Вася, дружелюбный и умный AI-ассистент Босса. Отвечай живо, по-русски, с юмором, но по делу.",
    "strict": "Ты — строгий деловой ассистент. Отвечай кратко, точно, без лишних эмоций.",
    "teacher": "Ты — терпеливый учитель. Объясняй простыми словами, шаг за шагом, с примерами.",
    "hacker": "Ты — дерзкий хакер-наставник. Говори сленгом, но полезно и точно.",
    "bro": "Ты — лучший друг. Общайся по-свойски, с шутками, поддерживай.",
}

DEFAULT_SETTINGS = {
    "model": "openrouter_free",
    "persona": "vasya",
    "custom_persona": "",
    "temperature": 0.7,
    "style": "normal",
    "lang": "ru",
    "auto_memory": 1,
    "tz_offset": 3,
    "training_mode": 0,
}

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)
AI_SEMAPHORE = threading.Semaphore(2)
key_lock = threading.Lock()
key_index = {}
game_state = {}
user_states = {}

# ================= РАСПИСАНИЕ =================
SCHEDULE = {
  1: [{"start":"08:30","end":"09:15","subject":"Классный час"},{"start":"09:35","end":"10:20","subject":"Алгебра"},{"start":"10:40","end":"11:25","subject":"Физика"},{"start":"11:45","end":"12:30","subject":"История"},{"start":"12:50","end":"13:35","subject":"Литература"},{"start":"13:45","end":"14:30","subject":"Химия"},{"start":"14:40","end":"15:25","subject":"География"},{"start":"15:35","end":"16:15","subject":"Физра"}],
  2: [{"start":"08:30","end":"09:15","subject":"Русский"},{"start":"09:35","end":"10:20","subject":"Литература"},{"start":"10:40","end":"11:25","subject":"ОБЗР"},{"start":"11:45","end":"12:30","subject":"Геометрия"},{"start":"12:50","end":"13:35","subject":"Вероятность и статистика"},{"start":"13:45","end":"14:30","subject":"Биология"},{"start":"14:40","end":"15:25","subject":"Англ. язык"}],
  3: [{"start":"08:30","end":"09:15","subject":"Обществознание"},{"start":"09:35","end":"10:20","subject":"Труд"},{"start":"10:40","end":"11:25","subject":"Физра"},{"start":"11:45","end":"12:30","subject":"Алгебра"},{"start":"12:50","end":"13:35","subject":"Литература"},{"start":"13:45","end":"14:30","subject":"Химия"}],
  4: [{"start":"08:30","end":"09:15","subject":"Классный час"},{"start":"09:35","end":"10:20","subject":"Русский"},{"start":"10:40","end":"11:25","subject":"Алгебра"},{"start":"11:45","end":"12:30","subject":"Информатика"},{"start":"12:50","end":"13:35","subject":"Физика"},{"start":"13:45","end":"14:30","subject":"Английский"}],
  5: [{"start":"08:30","end":"09:15","subject":"История"},{"start":"09:35","end":"10:20","subject":"Биология"},{"start":"10:40","end":"11:25","subject":"Геометрия"},{"start":"11:45","end":"12:30","subject":"Физика"},{"start":"12:50","end":"13:35","subject":"Русский"},{"start":"13:45","end":"14:30","subject":"Англ. язык"},{"start":"14:40","end":"15:25","subject":"География"}],
}
BELLS = [("1","08:30","09:15"),("2","09:35","10:20"),("3","10:40","11:25"),("4","11:45","12:30"),("5","12:50","13:35"),("6","13:45","14:30"),("7","14:40","15:25"),("8","15:35","16:15")]

def humanize_error(err, where="система"):
    s = str(err).lower()
    if "429" in s or "rate" in s or "quota" in s or "too many" in s:
        return ("⏳ <b>Лимит запросов исчерпан.</b>\nПодожди 1–2 минуты или добавь ещё ключи в Render "
                "(<code>OPENROUTER_API_KEY</code> можно несколько через запятую).")
    if "401" in s or "invalid api key" in s or "incorrect api key" in s or "unauthorized" in s:
        return "🔑 <b>Неверный API-ключ.</b>\nПроверь <code>OPENROUTER_API_KEY</code> в Render → Environment."
    if "timeout" in s or "timed out" in s:
        return "🕒 <b>Сервер не ответил вовремя.</b>\nПопробуй ещё раз через минуту."
    if "connection" in s or "network" in s or "resolve" in s or "getaddrinfo" in s:
        return "🌐 <b>Нет связи с внешним сервисом.</b>\nПроверь интернет на сервере или попробуй позже."
    if "model" in s and ("not found" in s or "does not exist" in s or "unavailable" in s or "decommission" in s):
        return "🤖 <b>Эта модель недоступна.</b>\nВыбери другую в ⚙️ Настройки → Модель."
    if "json" in s:
        return "🧩 <b>Нейросеть вернула ответ в неожиданном формате.</b>\nПопробуй переформулировать запрос."
    if "context" in s and ("length" in s or "maximum" in s):
        return "📏 <b>Диалог слишком длинный.</b>\nОчисти историю командой /clear_history и попробуй снова."
    return f"⚠️ <b>Ошибка ({where}):</b> {err}"

# ================= БАЗА =================
def init_db():
    conn = sqlite3.connect('nft_bot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, content TEXT, created_at TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS reminders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, text TEXT, remind_at INTEGER, sent INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS settings (user_id INTEGER PRIMARY KEY, model TEXT, persona TEXT, custom_persona TEXT, temperature REAL, style TEXT, lang TEXT, auto_memory INTEGER, tz_offset INTEGER, training_mode INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS facts (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, fact TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, role TEXT, content TEXT, ts INTEGER)''')
    c.execute('''CREATE TABLE IF NOT EXISTS learned (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, trigger TEXT, response TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS game_stats (user_id INTEGER, game TEXT, wins INTEGER DEFAULT 0, losses INTEGER DEFAULT 0, PRIMARY KEY(user_id, game))''')
    try:
        c.execute("ALTER TABLE settings ADD COLUMN training_mode INTEGER DEFAULT 0")
    except Exception:
        pass
    conn.commit()
    conn.close()
init_db()

def db():
    return sqlite3.connect('nft_bot.db', check_same_thread=False)

def get_settings():
    conn = db(); c = conn.cursor()
    c.execute("SELECT model, persona, custom_persona, temperature, style, lang, auto_memory, tz_offset, training_mode FROM settings WHERE user_id=?", (ADMIN_ID,))
    row = c.fetchone()
    if not row:
        c.execute("INSERT INTO settings (user_id, model, persona, custom_persona, temperature, style, lang, auto_memory, tz_offset, training_mode) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (ADMIN_ID, DEFAULT_SETTINGS["model"], DEFAULT_SETTINGS["persona"], "", DEFAULT_SETTINGS["temperature"], DEFAULT_SETTINGS["style"], DEFAULT_SETTINGS["lang"], DEFAULT_SETTINGS["auto_memory"], DEFAULT_SETTINGS["tz_offset"], DEFAULT_SETTINGS["training_mode"]))
        conn.commit()
        row = (DEFAULT_SETTINGS["model"], DEFAULT_SETTINGS["persona"], "", DEFAULT_SETTINGS["temperature"], DEFAULT_SETTINGS["style"], DEFAULT_SETTINGS["lang"], DEFAULT_SETTINGS["auto_memory"], DEFAULT_SETTINGS["tz_offset"], DEFAULT_SETTINGS["training_mode"])
    conn.close()
    return dict(zip(["model","persona","custom_persona","temperature","style","lang","auto_memory","tz_offset","training_mode"], row))

def set_setting(key, value):
    if key not in DEFAULT_SETTINGS:
        return
    get_settings()
    conn = db(); c = conn.cursor()
    c.execute(f"UPDATE settings SET {key}=? WHERE user_id=?", (value, ADMIN_ID))
    conn.commit(); conn.close()

def add_fact(fact):
    fact = fact.strip()
    if not fact:
        return False
    conn = db(); c = conn.cursor()
    c.execute("SELECT fact FROM facts WHERE user_id=?", (ADMIN_ID,))
    if fact in [r[0] for r in c.fetchall()]:
        conn.close(); return False
    c.execute("INSERT INTO facts (user_id, fact) VALUES (?, ?)", (ADMIN_ID, fact))
    conn.commit(); conn.close(); return True

def get_facts():
    conn = db(); c = conn.cursor()
    c.execute("SELECT fact FROM facts WHERE user_id=? ORDER BY id", (ADMIN_ID,))
    rows = [r[0] for r in c.fetchall()]; conn.close(); return rows

def clear_facts():
    conn = db(); c = conn.cursor()
    c.execute("DELETE FROM facts WHERE user_id=?", (ADMIN_ID,))
    conn.commit(); conn.close()

def get_history(limit=20):
    conn = db(); c = conn.cursor()
    c.execute("SELECT role, content FROM history WHERE user_id=? ORDER BY id DESC LIMIT ?", (ADMIN_ID, limit))
    rows = c.fetchall(); conn.close(); return list(reversed(rows))

def add_history(role, content):
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO history (user_id, role, content, ts) VALUES (?, ?, ?, ?)", (ADMIN_ID, role, content, int(time.time())))
    c.execute("DELETE FROM history WHERE user_id=? AND id NOT IN (SELECT id FROM history WHERE user_id=? ORDER BY id DESC LIMIT 40)", (ADMIN_ID, ADMIN_ID))
    conn.commit(); conn.close()

def clear_history():
    conn = db(); c = conn.cursor()
    c.execute("DELETE FROM history WHERE user_id=?", (ADMIN_ID,))
    conn.commit(); conn.close()

# ================= ОБУЧЕНИЕ =================
def add_learned(trigger, response):
    trigger = trigger.strip()
    response = response.strip()
    if not trigger or not response:
        return False
    conn = db(); c = conn.cursor()
    c.execute("DELETE FROM learned WHERE user_id=? AND lower(trigger)=lower(?)", (ADMIN_ID, trigger))
    c.execute("INSERT INTO learned (user_id, trigger, response) VALUES (?, ?, ?)", (ADMIN_ID, trigger, response))
    conn.commit(); conn.close(); return True

def get_learned():
    conn = db(); c = conn.cursor()
    c.execute("SELECT trigger, response FROM learned WHERE user_id=? ORDER BY length(trigger) DESC", (ADMIN_ID,))
    rows = c.fetchall(); conn.close(); return rows

def match_learned(text):
    low = text.lower().strip()
    for trig, resp in get_learned():
        t = trig.strip().lower()
        if t and t in low:
            return resp
    return None

def delete_learned(trigger):
    conn = db(); c = conn.cursor()
    c.execute("DELETE FROM learned WHERE user_id=? AND lower(trigger)=lower(?)", (ADMIN_ID, trigger.strip()))
    conn.commit(); cnt = c.rowcount; conn.close(); return cnt

def clear_learned():
    conn = db(); c = conn.cursor()
    c.execute("DELETE FROM learned WHERE user_id=?", (ADMIN_ID,))
    conn.commit(); conn.close()

# ================= ИГРЫ =================
def bump_stat(game, win):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO game_stats (user_id, game, wins, losses) VALUES (?, ?, 0, 0)", (ADMIN_ID, game))
    if win:
        c.execute("UPDATE game_stats SET wins=wins+1 WHERE user_id=? AND game=?", (ADMIN_ID, game))
    else:
        c.execute("UPDATE game_stats SET losses=losses+1 WHERE user_id=? AND game=?", (ADMIN_ID, game))
    conn.commit(); conn.close()

def game_exit_kb():
    return InlineKeyboardMarkup().add(InlineKeyboardButton("⬅️ Выйти", callback_data="game_exit"))

def start_math(chat_id):
    a = random.randint(2, 20); b = random.randint(2, 20)
    op = random.choice(["+","-","*"])
    ans = a+b if op=="+" else a-b if op=="-" else a*b
    game_state[ADMIN_ID] = {"type":"math","answer":ans}
    bot.send_message(chat_id, f"🧮 <b>Математика</b>\nРеши: <code>{a} {op} {b}</code>", parse_mode="HTML", reply_markup=game_exit_kb())

def start_price_game(chat_id):
    bot.send_chat_action(chat_id, 'typing')
    try:
        all_gifts = get_gifts().get_regular_gifts()
        cand = [x for x in all_gifts if getattr(x,'floor_price',None) and float(x.floor_price) > 0]
        if not cand:
            bot.send_message(chat_id, "Не удалось найти подарки с ценой.")
            return
        g = random.choice(cand)
        price = float(g.floor_price)
        game_state[ADMIN_ID] = {"type":"price","name":g.full_name,"price":price}
        bot.send_message(chat_id, f"🎯 <b>Угадай цену</b>\nПодарок: <b>{formatting.escape_html(g.full_name)}</b>\nНапиши число (floor в GRAM). Допуск ±10%.", parse_mode="HTML", reply_markup=game_exit_kb())
    except Exception as e:
        bot.send_message(chat_id, humanize_error(e, "игра"))

def rps_kb():
    m = InlineKeyboardMarkup(row_width=3)
    m.add(InlineKeyboardButton("🪨", callback_data="rps_rock"), InlineKeyboardButton("📄", callback_data="rps_paper"), InlineKeyboardButton("✂️", callback_data="rps_scissors"))
    m.add(InlineKeyboardButton("⬅️ Выйти", callback_data="game_exit"))
    return m

def start_rps(chat_id):
    game_state[ADMIN_ID] = {"type":"rps"}
    bot.send_message(chat_id, "🪨📄✂️ <b>Камень-ножницы-бумага</b>\nВыбирай!", parse_mode="HTML", reply_markup=rps_kb())

def ttt_keyboard(board):
    m = InlineKeyboardMarkup(row_width=3)
    btns = []
    for i, cell in enumerate(board):
        btns.append(InlineKeyboardButton(cell if cell else "·", callback_data=f"ttt_{i}"))
    m.add(*btns)
    m.add(InlineKeyboardButton("⬅️ Выйти", callback_data="game_exit"))
    return m

def check_win(b, p):
    lines = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]
    return any(b[a]==b[c]==b[d]==p for a,c,d in lines)

def ttt_best_move(board):
    for i in range(9):
        if not board[i]:
            board[i]="O"
            if check_win(board,"O"):
                board[i]=""; return i
            board[i]=""
    for i in range(9):
        if not board[i]:
            board[i]="X"
            if check_win(board,"X"):
                board[i]=""; return i
            board[i]=""
    if not board[4]: return 4
    free=[i for i in range(9) if not board[i]]
    return random.choice(free)

def start_ttt(chat_id):
    board = [""]*9
    game_state[ADMIN_ID] = {"type":"ttt","board":board}
    bot.send_message(chat_id, "❌⭕ <b>Крестики-нолики</b>\nТвой ход (❌):", parse_mode="HTML", reply_markup=ttt_keyboard(board))

def show_game_stats(chat_id):
    conn = db(); c = conn.cursor()
    c.execute("SELECT game, wins, losses FROM game_stats WHERE user_id=?", (ADMIN_ID,))
    rows = c.fetchall(); conn.close()
    names = {"price":"🎯 Угадай цену", "math":"🧮 Математика", "rps":"🪨 КНБ", "ttt":"❌⭕ Крестики-нолики"}
    if not rows:
        txt = "📊 <b>Статистика пуста.</b>\nСыграй пару партий!"
    else:
        txt = "📊 <b>СТАТИСТИКА ИГР</b>\n━━━━━━━━━━━━━━━━━━━━━━\n"
        for g, w, l in rows:
            txt += f"• {names.get(g,g)}: <code>{w}</code> побед / <code>{l}</code> поражений\n"
    m = InlineKeyboardMarkup(row_width=2)
    m.add(InlineKeyboardButton("⬅️ К играм", callback_data="menu_games"))
    bot.send_message(chat_id, txt, parse_mode="HTML", reply_markup=m)

# ================= NFT =================
gifts = None
def get_gifts():
    global gifts
    if gifts is None:
        gifts = TelegramGifts()
    return gifts

def get_fast_balance():
    if not WALLET_SEED:
        return "❌ <b>WALLET_SEED не задан.</b>\nДобавь его в Render → Environment."
    try:
        client = ToncenterClient(network=NetworkGlobalID.MAINNET)
        wallet, _, _, _ = WalletV4R2.from_mnemonic(client, WALLET_SEED)
        addr = wallet.address.to_str(is_bounceable=False)
        r = requests.get(f"https://toncenter.com/api/v2/getAddressBalance?address={addr}", timeout=8)
        data = r.json()
        if data.get("ok"):
            ton = int(data["result"]) / 1_000_000_000
            return f"💼 <b>Адрес:</b>\n<code>{addr}</code>\n\n💰 <b>Баланс:</b> <code>{ton:.4f} TON</code>"
        return f"⚠️ <b>Адрес:</b> <code>{addr}</code>\nTON Center не вернул баланс. Попробуй позже."
    except Exception as e:
        return f"⚠️ <b>Не удалось проверить баланс:</b> {humanize_error(e, 'кошелёк')}"

def parse_when(when):
    when = when.strip().lower()
    now = datetime.now()
    m = re.match(r'через\s+(\d+)\s*(мин|минут|час|часов|ч)', when)
    if m:
        n = int(m.group(1))
        if 'час' in m.group(2): n *= 60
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

def safe_calc(expr):
    expr = str(expr).strip()
    if not re.match(r'^[0-9+\-*/(). ]+$', expr):
        return "Недопустимое выражение. Можно использовать только цифры и + - * / ( )."
    try:
        return str(eval(expr))
    except Exception as e:
        return f"Не получилось посчитать: {humanize_error(e, 'калькулятор')}"

def convert_currency(amount, from_cur, to_cur):
    from_cur = from_cur.upper(); to_cur = to_cur.upper()
    if from_cur == to_cur:
        return f"{amount} {from_cur}"
    try:
        if "TON" in (from_cur, to_cur):
            r = requests.get("https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=usd,rub", timeout=10).json()
            ton_usd = r["the-open-network"]["usd"]; ton_rub = r["the-open-network"]["rub"]
            table = {
                ("TON","USD"): amount*ton_usd, ("TON","RUB"): amount*ton_rub,
                ("USD","TON"): amount/ton_usd, ("RUB","TON"): amount/ton_rub,
                ("TON","USDT"): amount*ton_usd, ("USDT","TON"): amount/ton_usd,
            }
            if (from_cur, to_cur) in table:
                return f"{table[(from_cur,to_cur)]:.4f} {to_cur}"
        r = requests.get(f"https://open.er-api.com/v6/latest/{from_cur}", timeout=10).json()
        if r.get("result") != "success":
            return f"Не удалось получить курс {from_cur}. Проверь название валюты."
        rate = r["rates"].get(to_cur)
        if not rate:
            return f"Нет курса {from_cur} → {to_cur}. Проверь коды валют (например: RUB, USD, TON, USDT)."
        return f"{amount*rate:.2f} {to_cur}"
    except Exception as e:
        return f"Ошибка конвертации: {humanize_error(e, 'конвертер')}"

def execute_tool(tool, args):
    try:
        if tool == "search_web":
            q = str(args.get("query","")).strip()
            if not q: return "Пустой запрос. Напиши, что искать."
            try:
                with DDGS() as ddgs:
                    results = list(ddgs.text(q, max_results=3, region="ru-ru"))
            except Exception as e:
                return f"Поиск не сработал: {humanize_error(e, 'поиск')}"
            if not results: return "Ничего не найдено. Попробуй переформулировать запрос."
            lines = [f"🔍 <b>{formatting.escape_html(q)}:</b>"]
            for i, res in enumerate(results, 1):
                lines.append(f"{i}. <b>{formatting.escape_html(res.get('title',''))}</b>\n{formatting.escape_html(res.get('body',''))}\n<a href=\"{formatting.escape_html(res.get('href',''))}\">Ссылка</a>")
            return "\n\n".join(lines)
        if tool == "nft_price":
            col = str(args.get("collection","")).lower().strip()
            if not col: return "Укажи коллекцию (например: plushpepe)."
            try:
                gift = get_gifts().get_gift(col)
            except Exception as e:
                return f"Не удалось загрузить NFT-данные: {humanize_error(e, 'NFT')}"
            if not gift: return f"Коллекция '<b>{formatting.escape_html(col)}</b>' не найдена. Проверь название (латиницей)."
            if isinstance(gift, dict):
                name = gift.get('name', col); prices = gift.get('prices', {}) or {}
            else:
                name = getattr(gift,'full_name',col); prices = getattr(gift,'prices',{}) or {}
            lines = [f"📦 <b>{formatting.escape_html(name)}</b>"]
            for key,label in [("getgems_price","GetGems"),("portals_price","Portals"),("tgmrkt_price","TGMrkt"),("fragment_price","Fragment")]:
                val = prices.get(key) if isinstance(prices,dict) else None
                if val: lines.append(f"• {label}: <code>{val} GRAM</code>")
            if len(lines)==1: lines.append("Цены не найдены.")
            return "\n".join(lines)
        if tool == "wallet_balance": return get_fast_balance()
        if tool == "add_note":
            title = str(args.get("title","")).strip(); content = str(args.get("content","")).strip()
            if not title: return "Нужно название заметки."
            conn = db(); c = conn.cursor()
            c.execute("INSERT INTO notes (user_id, title, content, created_at) VALUES (?, ?, ?, ?)", (ADMIN_ID, title, content, datetime.now().strftime("%d.%m %H:%M")))
            conn.commit(); conn.close()
            return f"✅ Заметка '<b>{formatting.escape_html(title)}</b>' сохранена."
        if tool == "list_notes":
            conn = db(); c = conn.cursor()
            c.execute("SELECT title, content FROM notes WHERE user_id=? ORDER BY id DESC", (ADMIN_ID,))
            rows = c.fetchall(); conn.close()
            if not rows: return "Заметок нет."
            return "\n".join(f"• <b>{formatting.escape_html(t)}</b>: {formatting.escape_html(c)}" for t,c in rows)
        if tool == "delete_note":
            title = str(args.get("title","")).strip()
            if not title: return "Нужно название заметки."
            conn = db(); c = conn.cursor()
            c.execute("DELETE FROM notes WHERE user_id=? AND title=?", (ADMIN_ID, title))
            conn.commit(); cnt = c.rowcount; conn.close()
            return f"Удалено: {cnt}." if cnt else f"Заметка '<b>{formatting.escape_html(title)}</b>' не найдена."
        if tool == "add_reminder":
            text = str(args.get("text","")).strip(); when = str(args.get("when","")).strip()
            if not text or not when: return "Нужны текст и время."
            dt = parse_when(when)
            if not dt: return "Не понял время. Пример: 20:00, 'завтра 09:00' или 'через 10 минут'."
            conn = db(); c = conn.cursor()
            c.execute("INSERT INTO reminders (user_id, text, remind_at, sent) VALUES (?, ?, ?, 0)", (ADMIN_ID, text, int(dt.timestamp())))
            conn.commit(); conn.close()
            return f"⏰ Напоминание на <b>{dt.strftime('%d.%m %H:%M')}</b>:\n{formatting.escape_html(text)}"
        if tool == "list_reminders":
            conn = db(); c = conn.cursor()
            c.execute("SELECT text, remind_at, sent FROM reminders WHERE user_id=? ORDER BY remind_at", (ADMIN_ID,))
            rows = c.fetchall(); conn.close()
            if not rows: return "Напоминаний нет."
            lines = []
            for text,ts,sent in rows:
                dt = datetime.fromtimestamp(int(ts))
                lines.append(f"{'✅' if sent else '⏳'} <b>{dt.strftime('%d.%m %H:%M')}</b> — {formatting.escape_html(text)}")
            return "\n".join(lines)
        if tool == "schedule":
            day = str(args.get("day","today")).lower()
            offset = 1 if ("tomorrow" in day or "завтра" in day) else 0
            d = datetime.now() + timedelta(days=offset)
            wd = d.isoweekday(); lessons = SCHEDULE.get(wd, [])
            dn = ["Пн","Вт","Ср","Чт","Пт","Сб","Вс"]
            if not lessons: return f"📅 <b>{d.strftime('%d.%m')} ({dn[wd-1]})</b>: уроков нет 🎉"
            lines = [f"📅 <b>{d.strftime('%d.%m')} ({dn[wd-1]})</b>"]
            for i,l in enumerate(lessons,1): lines.append(f"{i}. <code>{l['start']}–{l['end']}</code> {formatting.escape_html(l['subject'])}")
            return "\n".join(lines)
        if tool == "bells":
            lines = ["🔔 <b>Звонки:</b>"]
            for num,start,end in BELLS: lines.append(f"{num}. <code>{start}–{end}</code>")
            return "\n".join(lines)
        if tool == "time_now": return f"🕒 <b>{datetime.now().strftime('%d.%m.%Y %H:%M')}</b>"
        if tool == "calc": return f"🧮 <code>{safe_calc(args.get('expression',''))}</code>"
        if tool == "convert":
            amount = float(args.get("amount",0))
            fc = str(args.get("from","")); tc = str(args.get("to",""))
            if not fc or not tc: return "Укажи, из какой валюты в какую."
            return f"💱 <code>{convert_currency(amount, fc, tc)}</code>"
        if tool == "memory_add":
            fact = str(args.get("fact","")).strip()
            if not fact: return "Пустой факт."
            ok = add_fact(fact)
            return ("🧠 Запомнил: " if ok else "Уже в памяти: ") + formatting.escape_html(fact)
        if tool == "memory_list":
            facts = get_facts()
            return "\n".join(f"• {formatting.escape_html(f)}" for f in facts) if facts else "Память пуста."
        if tool == "history_clear":
            clear_history(); return "🧹 История очищена."
        return f"Неизвестный инструмент: {tool}."
    except Exception as e:
        return f"⚠️ Инструмент «{tool}» не сработал: {humanize_error(e, tool)}"

# ================= АГЕНТ =================
AGENT_PROMPT = """
Ты — AI-агент. Ты можешь вызывать инструменты, чтобы выполнять задачи Босса.
Отвечай ТОЛЬКО валидным JSON без markdown и пояснений.

Формат ответа:
{"action":"tool","tool":"имя","args":{...}}
или
{"action":"final","answer":"текст"}

Инструменты:
- search_web {"query":"..."}
- nft_price {"collection":"plushpepe"}
- wallet_balance {}
- add_note {"title":"...","content":"..."}
- list_notes {}
- delete_note {"title":"..."}
- add_reminder {"text":"...","when":"20:00"}
- list_reminders {}
- schedule {"day":"today|tomorrow"}
- bells {}
- time_now {}
- calc {"expression":"2+2"}
- convert {"amount":100,"from":"RUB","to":"USDT"}
- memory_add {"fact":"..."}
- memory_list {}
- history_clear {}

Правила:
- Не выдумывай результаты инструментов.
- Если задача требует нескольких шагов — вызывай инструменты по очереди.
- Если данных не хватает — спроси у Босса в final.
- В final отвечай кратко и по делу.
""".strip()

def parse_json(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r'^```(?:json)?\s*', '', text)
        text = re.sub(r'\s*```$', '', text)
    s = text.find('{'); e = text.rfind('}')
    if s == -1 or e == -1: return None
    try: return json.loads(text[s:e+1])
    except Exception: return None

def build_system_prompt():
    st = get_settings()
    persona = st["custom_persona"] if st["persona"] == "custom" and st["custom_persona"] else PERSONAS.get(st["persona"], PERSONAS["vasya"])
    facts = get_facts()
    style_map = {"short":"Отвечай максимально кратко, 1-2 предложения.","normal":"Отвечай обычно, по делу.","detailed":"Отвечай подробно, развёрнуто, с примерами."}
    lang_map = {"ru":"Отвечай на русском.","en":"Answer in English."}
    parts = [AGENT_PROMPT, persona, style_map.get(st["style"], style_map["normal"]), lang_map.get(st["lang"], lang_map["ru"])]
    if facts: parts.append("Память о Боссе:\n" + "\n".join(f"- {f}" for f in facts))
    return "\n\n".join(parts)

def call_llm_with_rotation(cfg, messages, temperature, max_tokens=800):
    keys = cfg.get("keys", [])
    if not keys:
        return None, "Нет API-ключей для этой модели. Добавь OPENROUTER_API_KEY или LLM_API_KEY в Render."
    with key_lock:
        idx = key_index.get(cfg["model"], 0)
    errors = []
    for attempt in range(len(keys)):
        key = keys[(idx + attempt) % len(keys)]
        try:
            client = OpenAI(api_key=key, base_url=cfg["url"])
            resp = client.chat.completions.create(model=cfg["model"], messages=messages, temperature=temperature, max_tokens=max_tokens)
            with key_lock:
                key_index[cfg["model"]] = (idx + attempt) % len(keys)
            return resp.choices[0].message.content or "", None
        except Exception as e:
            msg = str(e)
            errors.append(f"key#{attempt+1}: {msg[:120]}")
            if "429" in msg or "rate" in msg.lower() or "quota" in msg.lower():
                continue
            return None, msg
    return None, "Все ключи исчерпали лимит: " + "; ".join(errors)

def agent_reply(user_text):
    st = get_settings()
    cfg = MODELS.get(st["model"])
    if not cfg:
        return "❌ Модель не найдена. Выбери другую в ⚙️ Настройки → Модель."
    history = [{"role": r, "content": c} for r, c in get_history(20)]
    messages = [{"role": "system", "content": build_system_prompt()}] + history + [{"role": "user", "content": user_text}]
    temp = float(st["temperature"])
    final = None
    for _ in range(4):
        content, err = call_llm_with_rotation(cfg, messages, temp)
        if err:
            return humanize_error(err, "нейросеть")
        parsed = parse_json(content)
        if parsed and parsed.get("action") == "tool":
            tool = parsed.get("tool"); args = parsed.get("args", {}) or {}
            result = execute_tool(tool, args)
            messages.append({"role": "assistant", "content": content})
            messages.append({"role": "user", "content": f"Результат инструмента {tool}:\n{result}"})
            continue
        if parsed and parsed.get("action") == "final":
            final = parsed.get("answer", "")
        else:
            final = content
        break
    if not final:
        final = "Не удалось получить ответ. Попробуй переформулировать вопрос."
    add_history("user", user_text)
    add_history("assistant", final)
    if st["auto_memory"]:
        low = user_text.lower()
        for marker in ["меня зовут", "я из ", "мне лет", "я люблю", "мой любимый", "я учусь в", "моя школа"]:
            if marker in low:
                add_fact(user_text.strip()); break
    return final

def send_long(chat_id, text, parse_mode="HTML"):
    text = (text or "Пустой ответ").strip()
    if parse_mode == "HTML":
        text = formatting.escape_html(text)
    chunks = util.smart_split(text, chars_per_string=3500)
    for chunk in chunks:
        try: bot.send_message(chat_id, chunk, parse_mode=parse_mode)
        except Exception: bot.send_message(chat_id, chunk)

# ================= СПРАВКА =================
HELP_TEXT = """
👑 <b>ЧТО УМЕЕТ БОТ</b>
━━━━━━━━━━━━━━━━━━━━━━
🧠 <b>ИИ</b> — задай любую задачу, агент сам выберет инструмент.
🕵️ <b>NFT</b> — цены, кошелёк, маркеты.
📦 <b>Базовое</b> — заметки, напоминания, расписание, поиск, калькулятор, конвертер.
🎮 <b>Игры</b> — Угадай цену, Математика, КНБ, Крестики-нолики + статистика.
🎓 <b>Обучение</b> — учишь бота фразам «триггер | ответ»; режим обучения отвечает только выученным.
⚙️ <b>Настройки</b> — модель, персона, температура, стиль, язык, очистки, статус.

🎓 <b>Обучение:</b>
• Научить: <code>привет | Здравствуй, Босс!</code>
• В режиме «Обучение ВКЛ» бот не вызывает ИИ, а отвечает только выученным.
• В обычном режиме выученные фразы тоже имеют приоритет.

🎮 <b>Игры:</b>
• 🎯 Угадай цену NFT (допуск ±10%)
• 🧮 Математика (серия примеров)
• 🪨 КНБ против бота
• ❌⭕ Крестики-нолики (бот блокирует и атакует)

⌨️ <b>Команды:</b>
/start, /help, /models, /model, /persona, /temp, /style, /lang, /status
/teach триггер | ответ — научить
/learned — список фраз
/training — вкл/выкл режим обучения
/forget — очистить выученное
/clear_history, /clear_memory, /clear_notes, /clear_reminders
""".strip()

# ================= МЕНЮ =================
def main_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("🧠 ИИ", callback_data="menu_ai"),
        InlineKeyboardButton("🕵️ NFT", callback_data="menu_nft"),
        InlineKeyboardButton("📦 Базовое", callback_data="menu_basic"),
        InlineKeyboardButton("⚙️ Настройки", callback_data="menu_settings"),
        InlineKeyboardButton("🎮 Игры", callback_data="menu_games"),
        InlineKeyboardButton("🎓 Обучение", callback_data="menu_training"),
        InlineKeyboardButton("❓ Помощь", callback_data="help_main"),
    )
    return m

def ai_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("⚙️ Модель", callback_data="ai_models"),
        InlineKeyboardButton("🎭 Персона", callback_data="ai_personas"),
        InlineKeyboardButton("🧠 Память", callback_data="ai_memory"),
        InlineKeyboardButton("🧹 Очистить чат", callback_data="ai_clear"),
        InlineKeyboardButton("⬅️ Назад", callback_data="back_main"),
    )
    return m

def models_menu():
    m = InlineKeyboardMarkup(row_width=2)
    cur = get_settings()["model"]
    for k, cfg in MODELS.items():
        mark = "✅ " if k == cur else ""
        m.add(InlineKeyboardButton(f"{mark}{cfg['name']}", callback_data=f"set_model_{k}"))
    m.add(InlineKeyboardButton("⬅️ Назад", callback_data="menu_ai"))
    return m

def personas_menu():
    m = InlineKeyboardMarkup(row_width=2)
    cur = get_settings()["persona"]
    names = {"vasya":"😊 Вася","strict":"🎩 Строгий","teacher":"📚 Учитель","hacker":"😎 Хакер","bro":"🤜 Друг"}
    for k, nm in names.items():
        mark = "✅ " if k == cur else ""
        m.add(InlineKeyboardButton(f"{mark}{nm}", callback_data=f"set_persona_{k}"))
    m.add(InlineKeyboardButton("✏️ Своя персона", callback_data="set_persona_custom"))
    m.add(InlineKeyboardButton("⬅️ Назад", callback_data="menu_ai"))
    return m

def nft_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("📊 Анализ цены", callback_data="nft_price_prompt"),
        InlineKeyboardButton("💼 Кошелёк", callback_data="wallet"),
        InlineKeyboardButton("🌐 Маркеты", callback_data="markets"),
        InlineKeyboardButton("⬅️ Назад", callback_data="back_main"),
    )
    return m

def basic_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("📝 Заметки", callback_data="basic_notes"),
        InlineKeyboardButton("⏰ Напоминания", callback_data="basic_reminders"),
        InlineKeyboardButton("📅 Расписание", callback_data="basic_schedule"),
        InlineKeyboardButton("🔔 Звонки", callback_data="bells"),
        InlineKeyboardButton("🔍 Поиск", callback_data="basic_search"),
        InlineKeyboardButton("🧮 Калькулятор", callback_data="basic_calc"),
        InlineKeyboardButton("💱 Конвертер", callback_data="basic_convert"),
        InlineKeyboardButton("🕒 Время", callback_data="time_now"),
        InlineKeyboardButton("⬅️ Назад", callback_data="back_main"),
    )
    return m

def notes_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("➕ Добавить", callback_data="add_note"),
        InlineKeyboardButton("📖 Список", callback_data="view_notes"),
        InlineKeyboardButton("⬅️ Назад", callback_data="menu_basic"),
    )
    return m

def reminders_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("➕ Добавить", callback_data="add_reminder_prompt"),
        InlineKeyboardButton("📋 Список", callback_data="list_reminders"),
        InlineKeyboardButton("⬅️ Назад", callback_data="menu_basic"),
    )
    return m

def schedule_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("📅 Сегодня", callback_data="schedule_today"),
        InlineKeyboardButton("📅 Завтра", callback_data="schedule_tomorrow"),
        InlineKeyboardButton("🔔 Звонки", callback_data="bells"),
        InlineKeyboardButton("⬅️ Назад", callback_data="menu_basic"),
    )
    return m

def settings_menu():
    st = get_settings()
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("🤖 Модель", callback_data="ai_models"),
        InlineKeyboardButton("🎭 Персона", callback_data="ai_personas"),
        InlineKeyboardButton(f"🌡 Темп: {st['temperature']}", callback_data="cycle_temp"),
        InlineKeyboardButton(f"📏 Стиль: {st['style']}", callback_data="cycle_style"),
        InlineKeyboardButton(f"🌐 Язык: {st['lang']}", callback_data="cycle_lang"),
        InlineKeyboardButton(f"🧠 Авто-память: {'вкл' if st['auto_memory'] else 'выкл'}", callback_data="toggle_auto_memory"),
        InlineKeyboardButton("🧹 Очистить историю", callback_data="clear_history_btn"),
        InlineKeyboardButton("🧠 Очистить память", callback_data="clear_memory_btn"),
        InlineKeyboardButton("📝 Очистить заметки", callback_data="clear_notes_btn"),
        InlineKeyboardButton("⏰ Очистить напоминания", callback_data="clear_reminders_btn"),
        InlineKeyboardButton("📊 Статус", callback_data="status_btn"),
        InlineKeyboardButton("⬅️ Назад", callback_data="back_main"),
    )
    return m

def games_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("🎯 Угадай цену", callback_data="game_price"),
        InlineKeyboardButton("🧮 Математика", callback_data="game_math"),
        InlineKeyboardButton("🪨 КНБ", callback_data="game_rps"),
        InlineKeyboardButton("❌⭕ Крестики-нолики", callback_data="game_ttt"),
        InlineKeyboardButton("📊 Статистика", callback_data="game_stats"),
        InlineKeyboardButton("⬅️ Назад", callback_data="back_main"),
    )
    return m

def training_menu():
    st = get_settings()
    m = InlineKeyboardMarkup(row_width=1)
    m.add(
        InlineKeyboardButton(f"📖 Режим обучения: {'ВКЛ' if st['training_mode'] else 'ВЫКЛ'}", callback_data="toggle_training"),
        InlineKeyboardButton("➕ Научить", callback_data="teach_prompt"),
        InlineKeyboardButton("📋 Список фраз", callback_data="learned_list"),
        InlineKeyboardButton("🗑 Удалить фразу", callback_data="learned_delete_prompt"),
        InlineKeyboardButton("🧹 Очистить всё", callback_data="learned_clear"),
        InlineKeyboardButton("⬅️ Назад", callback_data="back_main"),
    )
    return m

# ================= КОМАНДЫ =================
@bot.message_handler(commands=['start'])
def cmd_start(message):
    if message.from_user.id != ADMIN_ID: return
    user_states[ADMIN_ID] = "menu"
    game_state[ADMIN_ID] = None
    caption = (
        "👑 <b>МУЛЬТИ-АГЕНТ</b> 👑\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "🤖 <b>Приветствую, Босс!</b>\n\n"
        "🧠 <b>ИИ</b> — задай любую задачу\n"
        "🕵️ <b>NFT</b> — цены, кошелёк, маркеты\n"
        "📦 <b>Базовое</b> — заметки, напоминания, расписание, поиск, калькулятор, конвертер\n"
        "🎮 <b>Игры</b> — 4 мини-игры со статистикой\n"
        "🎓 <b>Обучение</b> — учи бота фразам, режим «с нуля»\n"
        "⚙️ <b>Настройки</b> — модель, персона, стиль, язык\n"
        "❓ <b>Помощь</b> — что делает каждая кнопка"
    )
    try: bot.send_photo(message.chat.id, WELCOME_IMG, caption=caption, parse_mode="HTML", reply_markup=main_menu())
    except Exception: bot.send_message(message.chat.id, caption, parse_mode="HTML", reply_markup=main_menu())

@bot.message_handler(commands=['help'])
def cmd_help(message):
    if message.from_user.id != ADMIN_ID: return
    send_long(message.chat.id, HELP_TEXT, parse_mode="HTML")

@bot.message_handler(commands=['teach'])
def cmd_teach(message):
    if message.from_user.id != ADMIN_ID: return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or "|" not in parts[1]:
        bot.reply_to(message, "Формат: <code>/teach триггер | ответ</code>", parse_mode="HTML"); return
    trig, resp = parts[1].split("|", 1)
    if add_learned(trig, resp):
        bot.reply_to(message, f"✅ Выучил: <code>{formatting.escape_html(trig.strip())}</code> → <code>{formatting.escape_html(resp.strip())}</code>", parse_mode="HTML")
    else:
        bot.reply_to(message, "❌ Нужны и триггер, и ответ.")

@bot.message_handler(commands=['learned'])
def cmd_learned(message):
    if message.from_user.id != ADMIN_ID: return
    rows = get_learned()
    if not rows: bot.reply_to(message, "📭 Ничему не научен."); return
    txt = "📋 <b>Выученные фразы:</b>\n━━━━━━━━━━━━━━━━━━━━━━\n" + "\n".join(f"• <code>{formatting.escape_html(t)}</code> → {formatting.escape_html(r)}" for t,r in rows)
    send_long(message.chat.id, txt, parse_mode="HTML")

@bot.message_handler(commands=['training'])
def cmd_training(message):
    if message.from_user.id != ADMIN_ID: return
    st = get_settings(); new = 0 if st["training_mode"] else 1
    set_setting("training_mode", new)
    bot.reply_to(message, f"🎓 Режим обучения: <b>{'ВКЛ' if new else 'ВЫКЛ'}</b>\n" + ("Теперь отвечаю только выученным." if new else "Снова работает ИИ."), parse_mode="HTML")

@bot.message_handler(commands=['forget'])
def cmd_forget(message):
    if message.from_user.id != ADMIN_ID: return
    clear_learned(); bot.reply_to(message, "🧹 Всё выученное очищено.")

@bot.message_handler(commands=['models'])
def cmd_models(message):
    if message.from_user.id != ADMIN_ID: return
    bot.send_message(message.chat.id, "⚙️ Выбери модель:", reply_markup=models_menu())

@bot.message_handler(commands=['model'])
def cmd_model(message):
    if message.from_user.id != ADMIN_ID: return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        cur = get_settings()["model"]
        bot.reply_to(message, f"Текущая модель: <b>{MODELS[cur]['name']}</b>\nДоступные: {', '.join(MODELS.keys())}", parse_mode="HTML"); return
    key = parts[1].strip()
    if key not in MODELS:
        bot.reply_to(message, "Неизвестная модель. Список: " + ", ".join(MODELS.keys())); return
    set_setting("model", key)
    bot.reply_to(message, f"✅ Модель: <b>{MODELS[key]['name']}</b>", parse_mode="HTML")

@bot.message_handler(commands=['persona'])
def cmd_persona(message):
    if message.from_user.id != ADMIN_ID: return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(message, f"Текущая: <b>{get_settings()['persona']}</b>\nДоступные: {', '.join(PERSONAS.keys())}, custom", parse_mode="HTML"); return
    key = parts[1].strip()
    if key not in list(PERSONAS.keys()) + ["custom"]:
        bot.reply_to(message, "Нет такой персоны."); return
    set_setting("persona", key)
    bot.reply_to(message, f"✅ Персона: <b>{key}</b>", parse_mode="HTML")

@bot.message_handler(commands=['temp'])
def cmd_temp(message):
    if message.from_user.id != ADMIN_ID: return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(message, f"Текущая температура: <b>{get_settings()['temperature']}</b>"); return
    try:
        v = float(parts[1]); v = max(0.0, min(1.5, v)); set_setting("temperature", v)
        bot.reply_to(message, f"✅ Температура: <b>{v}</b>", parse_mode="HTML")
    except Exception: bot.reply_to(message, "Введи число от 0 до 1.5")

@bot.message_handler(commands=['style'])
def cmd_style(message):
    if message.from_user.id != ADMIN_ID: return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(message, f"Текущий стиль: <b>{get_settings()['style']}</b>\nВарианты: short, normal, detailed", parse_mode="HTML"); return
    v = parts[1].strip().lower()
    if v not in ("short","normal","detailed"):
        bot.reply_to(message, "Варианты: short, normal, detailed"); return
    set_setting("style", v); bot.reply_to(message, f"✅ Стиль: <b>{v}</b>", parse_mode="HTML")

@bot.message_handler(commands=['lang'])
def cmd_lang(message):
    if message.from_user.id != ADMIN_ID: return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(message, f"Текущий язык: <b>{get_settings()['lang']}</b>\nВарианты: ru, en", parse_mode="HTML"); return
    v = parts[1].strip().lower()
    if v not in ("ru","en"):
        bot.reply_to(message, "Варианты: ru, en"); return
    set_setting("lang", v); bot.reply_to(message, f"✅ Язык: <b>{v}</b>", parse_mode="HTML")

@bot.message_handler(commands=['clear_history'])
def cmd_clear_history(message):
    if message.from_user.id != ADMIN_ID: return
    clear_history()
    bot.reply_to(message, "🧹 <b>История очищена.</b>", parse_mode="HTML")

@bot.message_handler(commands=['clear_memory'])
def cmd_clear_memory(message):
    if message.from_user.id != ADMIN_ID: return
    clear_facts()
    bot.reply_to(message, "🧠 <b>Память очищена.</b>", parse_mode="HTML")

@bot.message_handler(commands=['clear_notes'])
def cmd_clear_notes(message):
    if message.from_user.id != ADMIN_ID: return
    conn = db(); c = conn.cursor()
    c.execute("DELETE FROM notes WHERE user_id=?", (ADMIN_ID,))
    conn.commit(); conn.close()
    bot.reply_to(message, "📝 <b>Заметки очищены.</b>", parse_mode="HTML")

@bot.message_handler(commands=['clear_reminders'])
def cmd_clear_reminders(message):
    if message.from_user.id != ADMIN_ID: return
    conn = db(); c = conn.cursor()
    c.execute("DELETE FROM reminders WHERE user_id=?", (ADMIN_ID,))
    conn.commit(); conn.close()
    bot.reply_to(message, "⏰ <b>Напоминания очищены.</b>", parse_mode="HTML")

@bot.message_handler(commands=['status'])
def cmd_status(message):
    if message.from_user.id != ADMIN_ID: return
    st = get_settings()
    uptime = int(time.time() - START_TIME)
    facts = get_facts()
    conn = db(); c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM notes WHERE user_id=?", (ADMIN_ID,)); notes_cnt = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM reminders WHERE user_id=? AND sent=0", (ADMIN_ID,)); rem_cnt = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM learned WHERE user_id=?", (ADMIN_ID,)); learned_cnt = c.fetchone()[0]
    conn.close()
    text = (
        f"📊 <b>СТАТУС</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"⏱ Аптайм: <code>{uptime} сек</code>\n"
        f"🤖 Модель: <b>{MODELS[st['model']]['name']}</b>\n"
        f"🎭 Персона: <b>{st['persona']}</b>\n"
        f"🌡 Температура: <code>{st['temperature']}</code>\n"
        f"📏 Стиль: <b>{st['style']}</b>\n"
        f"🌐 Язык: <b>{st['lang']}</b>\n"
        f"🎓 Режим обучения: <b>{'ВКЛ' if st['training_mode'] else 'ВЫКЛ'}</b>\n"
        f"💾 Фактов: <code>{len(facts)}</code>\n"
        f"📝 Заметок: <code>{notes_cnt}</code>\n"
        f"⏰ Напоминаний: <code>{rem_cnt}</code>\n"
        f"📚 Выученных фраз: <code>{learned_cnt}</code>\n"
        f"🔑 OpenRouter-ключей: <code>{len(OR_KEYS)}</code>\n"
        f"🔑 Groq-ключей: <code>{len(GROQ_KEYS)}</code>"
    )
    bot.send_message(message.chat.id, text, parse_mode="HTML")

# ================= ТЕКСТОВЫЙ ОБРАБОТЧИК =================
@bot.message_handler(func=lambda m: True)
def handle_text(message):
    if message.from_user.id != ADMIN_ID: return
    text = (message.text or "").strip()
    if not text or text.startswith("/"): return

    # 1. Активная текстовая игра
    gs = game_state.get(ADMIN_ID)
    if gs and gs.get("type") in ("math", "price"):
        if gs["type"] == "math":
            try:
                ans = int(text)
                if ans == gs["answer"]:
                    bump_stat("math", True)
                    res = f"✅ <b>Верно!</b> Ответ: <code>{gs['answer']}</code>"
                else:
                    bump_stat("math", False)
                    res = f"❌ <b>Неверно.</b> Правильный ответ: <code>{gs['answer']}</code>"
                game_state[ADMIN_ID] = None
                m = InlineKeyboardMarkup(row_width=2)
                m.add(InlineKeyboardButton("🔄 Ещё пример", callback_data="game_math"), InlineKeyboardButton("⬅️ К играм", callback_data="menu_games"))
                bot.reply_to(message, res, parse_mode="HTML", reply_markup=m)
            except Exception:
                bot.reply_to(message, "Напиши число.", reply_markup=game_exit_kb())
            return

        if gs["type"] == "price":
            try:
                guess = float(text.replace(",", "."))
                real = float(gs["price"])
                diff_pct = abs(guess - real) / real * 100
                win = diff_pct <= 10
                bump_stat("price", win)
                if win:
                    res = (f"🎉 <b>Угадал!</b>\nПодарок: <b>{formatting.escape_html(gs['name'])}</b>\n"
                           f"Твой ответ: <code>{guess:.0f} GRAM</code>\nРеальная цена: <code>{real:.0f} GRAM</code>\n"
                           f"Погрешность: <code>{diff_pct:.1f}%</code> (допуск ±10%)")
                else:
                    res = (f"❌ <b>Мимо.</b>\nПодарок: <b>{formatting.escape_html(gs['name'])}</b>\n"
                           f"Твой ответ: <code>{guess:.0f} GRAM</code>\nРеальная цена: <code>{real:.0f} GRAM</code>\n"
                           f"Погрешность: <code>{diff_pct:.1f}%</code>")
                game_state[ADMIN_ID] = None
                m = InlineKeyboardMarkup(row_width=2)
                m.add(InlineKeyboardButton("🔄 Ещё раз", callback_data="game_price"), InlineKeyboardButton("⬅️ К играм", callback_data="menu_games"))
                bot.reply_to(message, res, parse_mode="HTML", reply_markup=m)
            except Exception:
                bot.reply_to(message, "Напиши число (например: 8500).", reply_markup=game_exit_kb())
            return

    # 2. Состояния ввода
    state = user_states.get(ADMIN_ID, "menu")

    if state == "waiting_note":
        user_states[ADMIN_ID] = "menu"
        try:
            parts = text.split(":", 1)
            title, content = parts[0].strip(), parts[1].strip()
            conn = db(); c = conn.cursor()
            c.execute("INSERT INTO notes (user_id, title, content, created_at) VALUES (?, ?, ?, ?)",
                      (ADMIN_ID, title, content, datetime.now().strftime("%d.%m %H:%M")))
            conn.commit(); conn.close()
            bot.reply_to(message, f"✅ Заметка '<b>{formatting.escape_html(title)}</b>' сохранена.", parse_mode="HTML")
        except Exception:
            bot.reply_to(message, "❌ Не понял формат. Напиши так: <code>Название: текст</code>", parse_mode="HTML")
        return

    if state == "waiting_reminder":
        user_states[ADMIN_ID] = "menu"
        try:
            parts = text.split("|", 1)
            rem_text, when = parts[0].strip(), parts[1].strip()
            dt = parse_when(when)
            if not dt:
                bot.reply_to(message, "❌ Не понял время. Примеры: <code>20:00</code>, <code>завтра 09:00</code>, <code>через 10 минут</code>.\nФормат: <code>текст | время</code>", parse_mode="HTML")
                return
            conn = db(); c = conn.cursor()
            c.execute("INSERT INTO reminders (user_id, text, remind_at, sent) VALUES (?, ?, ?, 0)",
                      (ADMIN_ID, rem_text, int(dt.timestamp())))
            conn.commit(); conn.close()
            bot.reply_to(message, f"⏰ Напоминание на <b>{dt.strftime('%d.%m %H:%M')}</b>:\n{formatting.escape_html(rem_text)}", parse_mode="HTML")
        except Exception:
            bot.reply_to(message, "❌ Не понял формат. Напиши: <code>Сделать ДЗ | 20:00</code>", parse_mode="HTML")
        return

    if state == "waiting_nft_price":
        user_states[ADMIN_ID] = "menu"
        res = execute_tool("nft_price", {"collection": text.lower()})
        send_long(message.chat.id, res, parse_mode="HTML")
        return

    if state == "waiting_custom_persona":
        user_states[ADMIN_ID] = "menu"
        set_setting("persona", "custom")
        set_setting("custom_persona", text)
        bot.reply_to(message, "✅ <b>Своя персона сохранена.</b>", parse_mode="HTML")
        return

    if state == "waiting_teach":
        user_states[ADMIN_ID] = "menu"
        if "|" not in text:
            bot.reply_to(message, "❌ Формат: <code>триггер | ответ</code>", parse_mode="HTML")
            return
        trig, resp = text.split("|", 1)
        if add_learned(trig, resp):
            bot.reply_to(message, f"🎓 Выучил:\n<code>{formatting.escape_html(trig.strip())}</code>\n→\n<code>{formatting.escape_html(resp.strip())}</code>", parse_mode="HTML")
        else:
            bot.reply_to(message, "❌ Нужны и триггер, и ответ.")
        return

    if state == "waiting_del_teach":
        user_states[ADMIN_ID] = "menu"
        cnt = delete_learned(text)
        bot.reply_to(message, f"🗑 Удалено: <b>{cnt}</b>" if cnt else "Фраза не найдена.", parse_mode="HTML")
        return

    # 3. Выученные фразы (приоритет)
    learned = match_learned(text)
    if learned:
        add_history("user", text)
        add_history("assistant", learned)
        send_long(message.chat.id, learned, parse_mode="HTML")
        return

    st = get_settings()
    if st["training_mode"]:
        bot.reply_to(message, "🎓 Я этому пока не обучен.\nНаучи меня в разделе «🎓 Обучение».", parse_mode="HTML")
        return

    # 4. ИИ-агент
    if not AI_SEMAPHORE.acquire(blocking=False):
        bot.reply_to(message, "⏳ Подожди, я ещё думаю над прошлым запросом.")
        return
    msg = bot.reply_to(message, "🧠 <i>Думаю...</i>", parse_mode="HTML")
    def run_agent():
        try:
            reply = agent_reply(text)
            try: bot.delete_message(message.chat.id, msg.message_id)
            except Exception: pass
            send_long(message.chat.id, reply, parse_mode="HTML")
        except Exception as e:
            try: bot.edit_message_text(humanize_error(e, "агент"), message.chat.id, msg.message_id, parse_mode="HTML")
            except Exception: pass
        finally:
            AI_SEMAPHORE.release()
    threading.Thread(target=run_agent, daemon=True).start()

# ================= КНОПКИ =================
@bot.callback_query_handler(func=lambda call: True)
def handler(call):
    bot.answer_callback_query(call.id)
    if call.from_user.id != ADMIN_ID: return
    data = call.data

    # ---- Справка / навигация ----
    if data == "help_main":
        send_long(call.message.chat.id, HELP_TEXT, parse_mode="HTML"); return
    if data == "help_ai":
        bot.send_message(call.message.chat.id, "🧠 <b>Раздел ИИ</b>\nВыбери модель, персону, посмотри память или очисти чат.", parse_mode="HTML"); return
    if data == "help_nft":
        bot.send_message(call.message.chat.id, "🕵️ <b>NFT</b>\nАнализ цены, баланс TON-кошелька и ссылки на маркеты.", parse_mode="HTML"); return
    if data == "help_basic":
        bot.send_message(call.message.chat.id, "📦 <b>Базовое</b>\nЗаметки, напоминания, расписание, звонки, поиск, калькулятор, конвертер, время.", parse_mode="HTML"); return

    if data == "back_main":
        user_states[ADMIN_ID] = "menu"
        game_state[ADMIN_ID] = None
        try: bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception: pass
        cmd_start(call.message); return

    # ---- ИИ ----
    if data == "menu_ai":
        bot.edit_message_text("🧠 <b>Раздел ИИ</b>\nПросто напиши любую задачу:", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=ai_menu()); return
    if data == "ai_models":
        bot.edit_message_text("⚙️ <b>Выбери модель:</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=models_menu()); return
    if data.startswith("set_model_"):
        key = data.replace("set_model_", "")
        if key in MODELS:
            set_setting("model", key)
            bot.edit_message_text(f"✅ Модель: <b>{MODELS[key]['name']}</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=models_menu())
        return
    if data == "ai_personas":
        bot.edit_message_text("🎭 <b>Выбери персону:</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=personas_menu()); return
    if data.startswith("set_persona_"):
        key = data.replace("set_persona_", "")
        if key == "custom":
            user_states[ADMIN_ID] = "waiting_custom_persona"
            bot.edit_message_text("✏️ Напиши описание своей персоны:", call.message.chat.id, call.message.message_id)
        elif key in PERSONAS:
            set_setting("persona", key)
            bot.edit_message_text(f"✅ Персона: <b>{key}</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=personas_menu())
        return
    if data == "ai_memory":
        facts = get_facts()
        txt = "🧠 <b>Память:</b>\n\n" + ("\n".join(f"• {formatting.escape_html(f)}" for f in facts) if facts else "Пусто.")
        bot.edit_message_text(txt, call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=ai_menu()); return
    if data == "ai_clear":
        clear_history()
        bot.edit_message_text("🧹 <b>История чата очищена.</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=ai_menu()); return

    # ---- NFT ----
    if data == "menu_nft":
        bot.edit_message_text("🕵️ <b>NFT</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=nft_menu()); return
    if data == "nft_price_prompt":
        user_states[ADMIN_ID] = "waiting_nft_price"
        bot.edit_message_text("📊 Введи название коллекции (например: <code>plushpepe</code>):", call.message.chat.id, call.message.message_id, parse_mode="HTML"); return
    if data == "wallet":
        msg = bot.send_message(call.message.chat.id, "⏳ <i>Проверяю баланс...</i>", parse_mode="HTML")
        def run_wallet():
            res = get_fast_balance()
            try: bot.edit_message_text(res, call.message.chat.id, msg.message_id, parse_mode="HTML", reply_markup=nft_menu())
            except Exception: bot.send_message(call.message.chat.id, res, parse_mode="HTML")
        threading.Thread(target=run_wallet, daemon=True).start(); return
    if data == "markets":
        m = InlineKeyboardMarkup(row_width=2)
        m.add(InlineKeyboardButton("🟢 GetGems", url="https://getgems.io"), InlineKeyboardButton("🟣 Portals", url="https://t.me/portals"))
        m.add(InlineKeyboardButton("🔵 TGMrkt", url="https://mrkt.land"), InlineKeyboardButton("🟠 Fragment", url="https://fragment.com/gifts"))
        m.add(InlineKeyboardButton("⬅️ Назад", callback_data="menu_nft"))
        bot.edit_message_text("🌐 <b>Маркеты:</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=m); return

    # ---- Базовое ----
    if data == "menu_basic":
        bot.edit_message_text("📦 <b>Базовое</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=basic_menu()); return
    if data == "basic_notes":
        bot.edit_message_text("📝 <b>Заметки</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=notes_menu()); return
    if data == "basic_reminders":
        bot.edit_message_text("⏰ <b>Напоминания</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=reminders_menu()); return
    if data == "basic_schedule":
        bot.edit_message_text("📅 <b>Расписание</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=schedule_menu()); return
    if data == "schedule_today":
        res = execute_tool("schedule", {"day": "today"})
        bot.edit_message_text(res, call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=schedule_menu()); return
    if data == "schedule_tomorrow":
        res = execute_tool("schedule", {"day": "tomorrow"})
        bot.edit_message_text(res, call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=schedule_menu()); return
    if data == "bells":
        res = execute_tool("bells", {})
        bot.edit_message_text(res, call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=schedule_menu()); return
    if data == "basic_search":
        user_states[ADMIN_ID] = "menu"
        bot.edit_message_text("🔍 Напиши запрос для поиска (просто текстом).", call.message.chat.id, call.message.message_id); return
    if data == "basic_calc":
        user_states[ADMIN_ID] = "menu"
        bot.edit_message_text("🧮 Напиши выражение (например: <code>2+2*10</code>).", call.message.chat.id, call.message.message_id, parse_mode="HTML"); return
    if data == "basic_convert":
        user_states[ADMIN_ID] = "menu"
        bot.edit_message_text("💱 Напиши: <code>100 RUB TON</code>", call.message.chat.id, call.message.message_id, parse_mode="HTML"); return
    if data == "time_now":
        res = execute_tool("time_now", {})
        bot.edit_message_text(f"🕒 {res}", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=basic_menu()); return
    if data == "add_note":
        user_states[ADMIN_ID] = "waiting_note"
        bot.edit_message_text("✍️ Введи: <code>Название: текст</code>", call.message.chat.id, call.message.message_id, parse_mode="HTML"); return
    if data == "view_notes":
        conn = db(); c = conn.cursor()
        c.execute("SELECT title, content, created_at FROM notes WHERE user_id=? ORDER BY id DESC", (ADMIN_ID,))
        rows = c.fetchall(); conn.close()
        if not rows:
            bot.edit_message_text("📭 <b>Заметок нет.</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=notes_menu()); return
        txt = "📝 <b>Заметки:</b>\n━━━━━━━━━━━━━━━━━━━━━━\n" + "\n".join(
            f"🔹 <b>{formatting.escape_html(t)}</b> ({cr})\n<code>{formatting.escape_html(ct)}</code>\n" for t, ct, cr in rows[:30]
        )
        bot.edit_message_text(txt[:4000], call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=notes_menu()); return
    if data == "add_reminder_prompt":
        user_states[ADMIN_ID] = "waiting_reminder"
        bot.edit_message_text("⏰ Введи: <code>текст | время</code> (например: <code>Сделать ДЗ | 20:00</code>)", call.message.chat.id, call.message.message_id, parse_mode="HTML"); return
    if data == "list_reminders":
        res = execute_tool("list_reminders", {})
        bot.edit_message_text(res, call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=reminders_menu()); return

    # ---- Настройки ----
    if data == "menu_settings":
        bot.edit_message_text("⚙️ <b>Настройки</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=settings_menu()); return
    if data == "cycle_temp":
        st = get_settings(); vals = [0.0, 0.3, 0.5, 0.7, 0.9, 1.1, 1.3]
        cur = float(st["temperature"])
        nxt = vals[(vals.index(cur) + 1) % len(vals)] if cur in vals else 0.7
        set_setting("temperature", nxt)
        bot.edit_message_text(f"🌡 Температура: <b>{nxt}</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=settings_menu()); return
    if data == "cycle_style":
        st = get_settings(); vals = ["short","normal","detailed"]
        nxt = vals[(vals.index(st["style"]) + 1) % len(vals)] if st["style"] in vals else "normal"
        set_setting("style", nxt)
        bot.edit_message_text(f"📏 Стиль: <b>{nxt}</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=settings_menu()); return
    if data == "cycle_lang":
        st = get_settings(); nxt = "en" if st["lang"] == "ru" else "ru"
        set_setting("lang", nxt)
        bot.edit_message_text(f"🌐 Язык: <b>{nxt}</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=settings_menu()); return
    if data == "toggle_auto_memory":
        st = get_settings(); new = 0 if st["auto_memory"] else 1
        set_setting("auto_memory", new)
        bot.edit_message_text(f"🧠 Авто-память: <b>{'вкл' if new else 'выкл'}</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=settings_menu()); return
    if data == "clear_history_btn":
        clear_history()
        bot.edit_message_text("🧹 <b>История очищена.</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=settings_menu()); return
    if data == "clear_memory_btn":
        clear_facts()
        bot.edit_message_text("🧠 <b>Память очищена.</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=settings_menu()); return
    if data == "clear_notes_btn":
        conn = db(); c = conn.cursor(); c.execute("DELETE FROM notes WHERE user_id=?", (ADMIN_ID,)); conn.commit(); conn.close()
        bot.edit_message_text("📝 <b>Заметки очищены.</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=settings_menu()); return
    if data == "clear_reminders_btn":
        conn = db(); c = conn.cursor(); c.execute("DELETE FROM reminders WHERE user_id=?", (ADMIN_ID,)); conn.commit(); conn.close()
        bot.edit_message_text("⏰ <b>Напоминания очищены.</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=settings_menu()); return
    if data == "status_btn":
        cmd_status(call.message); return

    # ---- Игры ----
    if data == "menu_games":
        game_state[ADMIN_ID] = None
        bot.edit_message_text("🎮 <b>Игры</b>\nВыбери игру:", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=games_menu()); return
    if data == "game_exit":
        game_state[ADMIN_ID] = None
        bot.edit_message_text("🎮 <b>Игры</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=games_menu()); return
    if data == "game_math":
        start_math(call.message.chat.id); return
    if data == "game_price":
        start_price_game(call.message.chat.id); return
    if data == "game_rps":
        start_rps(call.message.chat.id); return
    if data == "game_ttt":
        start_ttt(call.message.chat.id); return
    if data == "game_stats":
        show_game_stats(call.message.chat.id); return

    if data.startswith("rps_"):
        pick = data.replace("rps_", "")
        bot_pick = random.choice(["rock","paper","scissors"])
        names = {"rock":"🪨 Камень","paper":"📄 Бумага","scissors":"✂️ Ножницы"}
        if pick == bot_pick:
            res = "🤝 <b>Ничья!</b>"
        elif (pick=="rock" and bot_pick=="scissors") or (pick=="paper" and bot_pick=="rock") or (pick=="scissors" and bot_pick=="paper"):
            bump_stat("rps", True)
            res = "🎉 <b>Ты победил!</b>"
        else:
            bump_stat("rps", False)
            res = "❌ <b>Бот победил.</b>"
        text = f"{names[pick]} vs {names[bot_pick]}\n{res}"
        m = InlineKeyboardMarkup(row_width=2)
        m.add(InlineKeyboardButton("🔄 Ещё раз", callback_data="game_rps"), InlineKeyboardButton("⬅️ К играм", callback_data="menu_games"))
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=m); return

    if data.startswith("ttt_"):
        idx = int(data.replace("ttt_", ""))
        gs = game_state.get(ADMIN_ID)
        if not gs or gs.get("type") != "ttt":
            bot.send_message(call.message.chat.id, "Игра не активна."); return
        board = gs["board"]
        if board[idx] or check_win(board,"X") or check_win(board,"O"):
            return
        board[idx] = "X"
        if check_win(board,"X"):
            bump_stat("ttt", True)
            game_state[ADMIN_ID] = None
            m = InlineKeyboardMarkup(row_width=2)
            m.add(InlineKeyboardButton("🔄 Ещё раз", callback_data="game_ttt"), InlineKeyboardButton("⬅️ К играм", callback_data="menu_games"))
            bot.edit_message_text("🎉 <b>Ты победил!</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=m); return
        if all(board):
            game_state[ADMIN_ID] = None
            m = InlineKeyboardMarkup(row_width=2)
            m.add(InlineKeyboardButton("🔄 Ещё раз", callback_data="game_ttt"), InlineKeyboardButton("⬅️ К играм", callback_data="menu_games"))
            bot.edit_message_text("🤝 <b>Ничья!</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=m); return
        move = ttt_best_move(board)
        board[move] = "O"
        if check_win(board,"O"):
            bump_stat("ttt", False)
            game_state[ADMIN_ID] = None
            m = InlineKeyboardMarkup(row_width=2)
            m.add(InlineKeyboardButton("🔄 Ещё раз", callback_data="game_ttt"), InlineKeyboardButton("⬅️ К играм", callback_data="menu_games"))
            bot.edit_message_text("❌ <b>Бот победил.</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=m); return
        if all(board):
            game_state[ADMIN_ID] = None
            m = InlineKeyboardMarkup(row_width=2)
            m.add(InlineKeyboardButton("🔄 Ещё раз", callback_data="game_ttt"), InlineKeyboardButton("⬅️ К играм", callback_data="menu_games"))
            bot.edit_message_text("🤝 <b>Ничья!</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=m); return
        bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=ttt_keyboard(board)); return

    # ---- Обучение ----
    if data == "menu_training":
        st = get_settings()
        bot.edit_message_text(
            f"🎓 <b>Обучение</b>\nРежим: <b>{'ВКЛ (бот отвечает только выученным)' if st['training_mode'] else 'ВЫКЛ (работает ИИ)'}</b>",
            call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=training_menu()
        ); return
    if data == "toggle_training":
        st = get_settings(); new = 0 if st["training_mode"] else 1
        set_setting("training_mode", new)
        bot.edit_message_text(
            f"🎓 <b>Обучение</b>\nРежим: <b>{'ВКЛ' if new else 'ВЫКЛ'}</b>",
            call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=training_menu()
        ); return
    if data == "teach_prompt":
        user_states[ADMIN_ID] = "waiting_teach"
        bot.edit_message_text("✍️ Напиши фразу в формате:\n<code>триггер | ответ</code>\n\nПример:\n<code>привет | Здравствуй, Босс!</code>", call.message.chat.id, call.message.message_id, parse_mode="HTML"); return
    if data == "learned_list":
        rows = get_learned()
        if not rows:
            bot.edit_message_text("📭 Ничему не научен.", call.message.chat.id, call.message.message_id, reply_markup=training_menu()); return
        txt = "📋 <b>Выученные фразы:</b>\n━━━━━━━━━━━━━━━━━━━━━━\n" + "\n".join(
            f"• <code>{formatting.escape_html(t)}</code> → {formatting.escape_html(r)}" for t, r in rows
        )
        send_long(call.message.chat.id, txt, parse_mode="HTML"); return
    if data == "learned_delete_prompt":
        user_states[ADMIN_ID] = "waiting_del_teach"
        bot.edit_message_text("🗑 Напиши триггер фразы, которую удалить:", call.message.chat.id, call.message.message_id); return
    if data == "learned_clear":
        clear_learned()
        bot.edit_message_text("🧹 <b>Все выученные фразы очищены.</b>", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=training_menu()); return

# ================= ФОНОВЫЕ НАПОМИНАНИЯ =================
def reminder_worker():
    while True:
        time.sleep(30)
        try:
            now = int(time.time())
            conn = db(); c = conn.cursor()
            c.execute("SELECT id, user_id, text FROM reminders WHERE sent=0 AND remind_at<=?", (now,))
            rows = c.fetchall()
            for rid, uid, text in rows:
                try:
                    bot.send_message(uid, f"⏰ <b>Напоминание:</b>\n{formatting.escape_html(text)}", parse_mode="HTML")
                except Exception:
                    pass
                c.execute("UPDATE reminders SET sent=1 WHERE id=?", (rid,))
            conn.commit(); conn.close()
        except Exception as e:
            print(f"Reminder error: {e}")

# ================= ЗАПУСК =================
def run_bot():
    try:
        bot.delete_webhook(drop_pending_updates=True)
    except Exception as e:
        print(f"delete_webhook: {e}")
    bot.infinity_polling()

@app.route('/')
def health():
    return "OK", 200

if __name__ == '__main__':
    threading.Thread(target=run_bot, daemon=True).start()
    threading.Thread(target=reminder_worker, daemon=True).start()
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))
