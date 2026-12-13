import os
import threading
import time
import random
import sqlite3
import requests
import telebot
import json
from collections import defaultdict
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from flask import Flask

from openai import OpenAI
from ddgs import DDGS
from TelegramGifts import TelegramGifts
from tonutils.clients import ToncenterClient
from tonutils.contracts import WalletV4R2
from ton_core import to_amount, NetworkGlobalID

# ================= НАСТРОЙКИ =================
TOKEN = '9096623756:AAEdoOLtYMt-pgoVT8a4x2OAOAhF5_rFyBQ'
ADMIN_ID = 7327524782
WALLET_SEED = os.environ.get('WALLET_SEED', '')
START_TIME = time.time()

LLM_API_KEY = os.environ.get('LLM_API_KEY', os.environ.get('GROQ_API_KEY', ''))
LLM_BASE_URL = os.environ.get('LLM_BASE_URL', 'https://api.groq.com/openai/v1')
LLM_MODEL = os.environ.get('LLM_MODEL', 'qwen/qwen3.8-27b')

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)
WELCOME_IMG = "https://i.ibb.co/3WqXG6Z/plush-pepe.png"

# ЛЕНИВАЯ ЗАГРУЗКА NFT
gifts = None
def get_gifts():
    global gifts
    if gifts is None:
        gifts = TelegramGifts()
    return gifts

# ================= ПАМЯТЬ AI =================
DATA_FILE = "ai_memory.json"
MAX_HISTORY = 20
MAX_FACTS = 20

user_histories = defaultdict(list)
user_facts = defaultdict(list)
user_rules = defaultdict(str)
user_states = {} 

BASE_SYSTEM_PROMPT = """
Ты — Вася, личный AI-помощник Босса в Telegram.
Ты умеешь общаться и искать информацию в интернете.
К пользователю обращайся «Босс» или «Создатель».
Отвечай живым, современным русским языком. Сленг и смайлики можно, но ум важнее тона.
Если факт есть в памяти — считай его правдой.
"""

def load_ai_memory():
    global user_histories, user_facts, user_rules
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                user_histories.update({int(k): v for k, v in data.get('histories', {}).items()})
                user_facts.update({int(k): v for k, v in data.get('facts', {}).items()})
                user_rules.update({int(k): v for k, v in data.get('rules', {}).items()})
        except Exception as e:
            print(f"Ошибка загрузки памяти: {e}")

def save_ai_memory():
    data = {
        'histories': {str(k): v for k, v in user_histories.items()},
        'facts': {str(k): v for k, v in user_facts.items()},
        'rules': {str(k): v for k, v in user_rules.items()}
    }
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

load_ai_memory()

def build_system_prompt():
    facts = "\n".join([f"- {f}" for f in user_facts[ADMIN_ID]])
    rules = user_rules[ADMIN_ID]
    prompt = BASE_SYSTEM_PROMPT
    if facts: prompt += f"\n\nПамять о Боссе:\n{facts}"
    if rules: prompt += f"\n\nПравила от Босса:\n{rules}"
    return prompt

# ================= AI ЛОГИКА =================
def ask_ai(user_text):
    if not LLM_API_KEY:
        return "❌ Ошибка: Не добавлен LLM_API_KEY в Render."
    
    client = OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)
    history = user_histories[ADMIN_ID]
    history.append({"role": "user", "content": user_text})
    
    if len(history) > MAX_HISTORY: del history[:-MAX_HISTORY]

    messages = [{"role": "system", "content": build_system_prompt()}] + history
    
    try:
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=messages,
            temperature=0.75,
            max_tokens=1000
        )
        reply = response.choices[0].message.content
        history.append({"role": "assistant", "content": reply})
        save_ai_memory()
        return reply
    except Exception as e:
        return f"❌ Ошибка нейросети: {e}"

def search_web(query):
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=3, region="ru-ru"))
            if not results: return "Ничего не нашел."
            text = f"🔍 **Результаты поиска по «{query}»:**\n\n"
            for i, res in enumerate(results, 1):
                text += f"{i}. **{res.get('title')}**\n{res.get('body')}\n🔗 {res.get('href')}\n\n"
            return text
    except Exception as e:
        return f"Ошибка поиска: {e}"

def extract_facts(user_text, reply):
    if any(word in user_text.lower() for word in ["меня зовут", "я из", "мне лет"]):
        fact = f"Босс сказал: {user_text}"
        if fact not in user_facts[ADMIN_ID]:
            user_facts[ADMIN_ID].append(fact)
            if len(user_facts[ADMIN_ID]) > MAX_FACTS: user_facts[ADMIN_ID].pop(0)
            save_ai_memory()

# ================= БАЗА ДАННЫХ NFT =================
def init_db():
    conn = sqlite3.connect('nft_bot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, content TEXT, created_at TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS favorites (id INTEGER PRIMARY KEY, user_id INTEGER, gift_name TEXT UNIQUE)''')
    c.execute('''CREATE TABLE IF NOT EXISTS alerts (id INTEGER PRIMARY KEY, user_id INTEGER, gift_name TEXT, target_price REAL)''')
    conn.commit()
    conn.close()
init_db()

def get_db(): return sqlite3.connect('nft_bot.db', check_same_thread=False)

def get_fast_balance():
    if not WALLET_SEED: return "❌ WALLET_SEED не задан"
    try:
        client = ToncenterClient(network=NetworkGlobalID.MAINNET)
        wallet, _, _, _ = WalletV4R2.from_mnemonic(client, WALLET_SEED)
        addr = wallet.address.to_str(is_bounceable=False)
        r = requests.get(f"https://toncenter.com/api/v2/getAddressBalance?address={addr}", timeout=8)
        data = r.json()
        if data.get("ok"):
            ton = int(data["result"]) / 1_000_000_000
            return f"💼 **АДРЕС:**\n`{addr}`\n\n💰 **БАЛАНС:** `{ton:.4f} TON`"
        return f"⚠️ Адрес: `{addr}` (баланс не получен)"
    except Exception as e: return f"❌ Ошибка: {e}"

# ================= МЕНЮ =================
def main_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("🧠 AI-Помощник", callback_data="menu_ai"),
        InlineKeyboardButton("🕵️‍♂️ NFT & Крипта", callback_data="menu_nft"),
        InlineKeyboardButton("📝 Мои Заметки", callback_data="menu_notes"),
        InlineKeyboardButton("🛠️ Утилиты", callback_data="menu_tools")
    )
    return m

def ai_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("🧹 Очистить чат", callback_data="ai_clear_hist"),
        InlineKeyboardButton("🧠 Моя память", callback_data="ai_show_facts"),
        InlineKeyboardButton("⬅️ Выйти в меню", callback_data="back_to_main")
    )
    return m

def nft_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("📊 Анализ", callback_data="price"),
        InlineKeyboardButton("🔍 Поиск", callback_data="search_deals"),
        InlineKeyboardButton("💸 Арбитраж", callback_data="arbitrage"),
        InlineKeyboardButton("🎮 Мини-игра", callback_data="game"),
        InlineKeyboardButton("💎 Редкость", callback_data="rarity"),
        InlineKeyboardButton("🏆 Топ", callback_data="top"),
        InlineKeyboardButton("🔔 Цели", callback_data="my_alerts"),
        InlineKeyboardButton("⭐ Избранное", callback_data="favorites"),
        InlineKeyboardButton("💼 Кошелёк", callback_data="wallet"),
        InlineKeyboardButton("🌐 Маркеты", callback_data="markets"),
        InlineKeyboardButton("⬅️ Назад", callback_data="back_to_main")
    )
    return m

def notes_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("➕ Добавить", callback_data="add_note"),
        InlineKeyboardButton("📖 Записи", callback_data="view_notes"),
        InlineKeyboardButton("⬅️ Назад", callback_data="back_to_main")
    )
    return m

def tools_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("🕵️‍♂️ Отладка", callback_data="debug_mode"),
        InlineKeyboardButton("⬅️ Назад", callback_data="back_to_main")
    )
    return m

# ================= КОМАНДЫ =================
@bot.message_handler(commands=['start'])
def start_msg(message):
    if message.from_user.id != ADMIN_ID: return
    user_states[ADMIN_ID] = "menu"
    caption = (
        "👑 **МУЛЬТИ-АССИСТЕНТ** 👑\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "🤖 Приветствую, Босс. Выбери раздел:\n"
        "🧠 **AI** — поболтать с Васей\n"
        "🕵️‍♂️ **NFT** — торговля и аналитика\n"
        "📝 **Заметки** — пароли и тексты"
    )
    try: bot.send_photo(message.chat.id, WELCOME_IMG, caption=caption, parse_mode="Markdown", reply_markup=main_menu())
    except: bot.send_message(message.chat.id, caption, parse_mode="Markdown", reply_markup=main_menu())

# ================= ОБРАБОТЧИК ТЕКСТА =================
@bot.message_handler(func=lambda message: True)
def handle_text(message):
    if message.from_user.id != ADMIN_ID: return
    
    if user_states.get(ADMIN_ID) == "ai_chat":
        text = message.text.strip()
        
        if text.lower().startswith(("найди ", "поиск ", "погугли ")):
            query = text.split(" ", 1)[1]
            msg = bot.reply_to(message, "🔍 *Ищу в интернете...*", parse_mode="Markdown")
            res = search_web(query)
            bot.edit_message_text(res, message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=ai_menu())
            return

        msg = bot.reply_to(message, "🧠 *Думаю...*", parse_mode="Markdown")
        def process_ai():
            reply = ask_ai(text)
            extract_facts(text, reply)
            bot.edit_message_text(reply, message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=ai_menu())
        threading.Thread(target=process_ai).start()
        
    elif user_states.get(ADMIN_ID) == "waiting_note":
        user_states[ADMIN_ID] = "menu"
        try:
            parts = message.text.split(":", 1)
            title, content = parts[0].strip(), parts[1].strip()
            conn = get_db()
            c = conn.cursor()
            c.execute("INSERT INTO notes (user_id, title, content, created_at) VALUES (?, ?, ?, ?)", (ADMIN_ID, title, content, time.strftime("%d.%m %H:%M")))
            conn.commit()
            conn.close()
            bot.reply_to(message, f"✅ Заметка **{title}** сохранена!", parse_mode="Markdown", reply_markup=notes_menu())
        except: bot.reply_to(message, "❌ Ошибка формата. Пиши так: `Название: текст`", reply_markup=notes_menu())
        
    elif user_states.get(ADMIN_ID) == "waiting_price":
        user_states[ADMIN_ID] = "menu"
        process_price(message)
        
    elif user_states.get(ADMIN_ID) == "waiting_alert":
        # Сохранение цели
        pass

    else:
        bot.reply_to(message, "🤖 Я не понял. Нажми /start, чтобы открыть меню.")

# ================= ОБРАБОТЧИК КНОПОК =================
@bot.callback_query_handler(func=lambda call: True)
def handler(call):
    bot.answer_callback_query(call.id)
    if call.from_user.id != ADMIN_ID: return

    if call.data == "back_to_main":
        user_states[ADMIN_ID] = "menu"
        bot.delete_message(call.message.chat.id, call.message.message_id)
        start_msg(call.message)
        
    elif call.data == "menu_ai":
        user_states[ADMIN_ID] = "ai_chat"
        bot.edit_message_text("🧠 **РЕЖИМ AI АКТИВЕН (Вася)**\n\nПросто пиши мне. Я помню наш диалог и факты о тебе.\n\n🔹 *Пример:* «найди курсы биткоина»", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=ai_menu())
    elif call.data == "ai_clear_hist":
        user_histories[ADMIN_ID] = []
        save_ai_memory()
        bot.answer_callback_query(call.id, "История диалога очищена!")
    elif call.data == "ai_show_facts":
        facts = "\n".join([f"- {f}" for f in user_facts[ADMIN_ID]]) or "Память пуста."
        bot.send_message(call.message.chat.id, f"🧠 **Что я помню о тебе:**\n\n{facts}", parse_mode="Markdown", reply_markup=ai_menu())

    elif call.data == "menu_nft":
        user_states[ADMIN_ID] = "menu"
        bot.edit_message_text("🕵️‍♂️ **NFT & КРИПТА**\nВыбирай инструмент:", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=nft_menu())
    elif call.data == "menu_notes":
        user_states[ADMIN_ID] = "menu"
        bot.edit_message_text("📝 **ЗАМЕТКИ**", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=notes_menu())
    elif call.data == "menu_tools":
        user_states[ADMIN_ID] = "menu"
        bot.edit_message_text("🛠️ **УТИЛИТЫ**", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=tools_menu())

    # --- NFT ОБРАБОТЧИКИ ---
    elif call.data == "price":
        user_states[ADMIN_ID] = "waiting_price"
        bot.edit_message_text("📊 *Сканирую маркеты.* Введи название коллекции (например: `plushpepe`):", call.message.chat.id, call.message.message_id, parse_mode="Markdown")
    
    elif call.data == "wallet":
        msg = bot.send_message(call.message.chat.id, "⏳ *Соединяюсь с блокчейном...*", parse_mode="Markdown")
        threading.Thread(target=lambda: bot.edit_message_text(get_fast_balance(), call.message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=nft_menu())).start()

    elif call.data == "search_deals":
        bot.edit_message_text("🔍 *Ищу лучшие предложения.* Введи коллекцию и макс. цену (например: `plushpepe 8000`):", call.message.chat.id, call.message.message_id, parse_mode="Markdown")
    
    elif call.data == "arbitrage":
        bot.edit_message_text("💸 *Функция арбитража в разработке.* Скоро здесь можно будет видеть разницу цен между маркетами.", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=nft_menu())
        
    elif call.data == "game":
        bot.edit_message_text("🎮 *Мини-игра в разработке.* Скоро будем угадывать цены!", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=nft_menu())
        
    elif call.data == "rarity":
        bot.edit_message_text("💎 *Анализ редкости в разработке.*", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=nft_menu())
        
    elif call.data == "top":
        bot.edit_message_text("🏆 *Топ коллекций в разработке.*", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=nft_menu())
        
    elif call.data == "my_alerts":
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT gift_name, target_price FROM alerts WHERE user_id=?", (ADMIN_ID,))
        items = c.fetchall()
        conn.close()
        if not items: text = "🔔 Список целей пуст."
        else: text = "🔔 **ТВОИ ЦЕЛИ:**\n" + "\n".join([f"▪️ {i[0]}: ниже `{i[1]} GRAM`" for i in items])
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=nft_menu())
        
    elif call.data == "favorites":
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT gift_name FROM favorites WHERE user_id=?", (ADMIN_ID,))
        items = c.fetchall()
        conn.close()
        if not items: text = "⭐ Избранное пусто."
        else: text = "⭐ **ИЗБРАННОЕ:**\n" + "\n".join([f"▪️ {i[0]}" for i in items])
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=nft_menu())
        
    elif call.data == "markets":
        m = InlineKeyboardMarkup(row_width=2)
        m.add(InlineKeyboardButton("🟢 GetGems", url="https://getgems.io"), InlineKeyboardButton("🟣 Portals", url="https://t.me/portals"))
        m.add(InlineKeyboardButton("🔵 TGMrkt", url="https://mrkt.land"), InlineKeyboardButton("🟠 Fragment", url="https://fragment.com/gifts"))
        m.add(InlineKeyboardButton("⬅️ Назад", callback_data="menu_nft"))
        bot.edit_message_text("🌐 **ВСЕ МАРКЕТПЛЕЙСЫ**\nВыбирай площадку:", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=m)

    # --- ЗАМЕТКИ ---
    elif call.data == "add_note":
        user_states[ADMIN_ID] = "waiting_note"
        msg = bot.send_message(call.message.chat.id, "✍️ **Введи название и текст через двоеточие.**\nНапример: `Пароль от Steam: 12345`")
    elif call.data == "view_notes":
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT title, content, created_at FROM notes WHERE user_id=?", (ADMIN_ID,))
        notes = c.fetchall()
        conn.close()
        if not notes: return bot.send_message(call.message.chat.id, "📭 Заметок нет.", reply_markup=notes_menu())
        text = "📝 **ТВОИ ЗАПИСИ:**\n━━━━━━━━━━━━━━━━━━━━━━\n"
        for n in notes: text += f"🔹 **{n[0]}** ({n[2]})\n`{n[1]}`\n\n"
        bot.send_message(call.message.chat.id, text, parse_mode="Markdown", reply_markup=notes_menu())

    elif call.data == "debug_mode":
        uptime = int(time.time() - START_TIME)
        text = f"🕵️‍♂️ **ОТЛАДКА**\n⏱ Аптайм: `{uptime} сек`\n🐍 Python: `{os.sys.version.split()[0]}`\n🧠 AI: `{'Вкл' if LLM_API_KEY else 'Выкл'}`"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=tools_menu())

# ================= NFT ЛОГИКА =================
def process_price(message):
    g = message.text.strip().lower()
    bot.send_chat_action(message.chat.id, 'typing')
    msg = bot.reply_to(message, f"📡 *Сканирую все маркеты на `{g}`...*", parse_mode="Markdown")
    try:
        gift = get_gifts().get_gift(g)
        if not gift:
            bot.edit_message_text(f"❌ Коллекция `{g}` не найдена.", message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=nft_menu())
            return

        name = gift.get('name', g) if isinstance(gift, dict) else getattr(gift, 'full_name', g)
        prices = gift.get('prices', {}) if isinstance(gift, dict) else {}
        
        text = f"📦 **КОЛЛЕКЦИЯ: {name.upper()}**\n━━━━━━━━━━━━━━━━━━━━━━\n"
        best_price = float('inf')
        best_market = ""
        
        p_getgems, p_portals, p_tgmrkt, p_fragment = prices.get('getgems_price'), prices.get('portals_price'), prices.get('tgmrkt_price'), prices.get('fragment_price')
        if p_getgems: text += f"🟢 GetGems:  `{p_getgems} GRAM`\n"; best_price, best_market = (float(p_getgems), "GetGems") if float(p_getgems) < best_price else (best_price, best_market)
        if p_portals: text += f"🟣 Portals:  `{p_portals} GRAM`\n"; best_price, best_market = (float(p_portals), "Portals") if float(p_portals) < best_price else (best_price, best_market)
        if p_tgmrkt: text += f"🔵 TGMrkt:  `{p_tgmrkt} GRAM`\n"; best_price, best_market = (float(p_tgmrkt), "TGMrkt") if float(p_tgmrkt) < best_price else (best_price, best_market)
        if p_fragment: text += f"🟠 Fragment: `{p_fragment} GRAM`\n"; best_price, best_market = (float(p_fragment), "Fragment") if float(p_fragment) < best_price else (best_price, best_market)

        if best_market: text += f"\n🏆 **ЛУЧШАЯ ЦЕНА: {best_price} GRAM ({best_market})**"

        slug = g.lower().replace(' ', '-')
        markup = InlineKeyboardMarkup(row_width=2)
        markup.add(InlineKeyboardButton("🟢 GetGems", url=f"https://getgems.io/gifts-collection/{slug}"), InlineKeyboardButton("🟣 Portals", url="https://t.me/portals"))
        markup.add(InlineKeyboardButton("🔵 TGMrkt (MRKT)", url="https://mrkt.land"), InlineKeyboardButton("🟠 Fragment", url=f"https://fragment.com/gifts/{slug}"))
        
        markup.add(InlineKeyboardButton("⭐ В избранное", callback_data=f"fav_{slug}"), InlineKeyboardButton("🔔 Следить", callback_data=f"alert_{slug}"))
        markup.add(InlineKeyboardButton("⬅️ Назад", callback_data="menu_nft"))
        bot.edit_message_text(text, message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=markup)
    except Exception as e:
        bot.edit_message_text(f"❌ Ошибка: {e}", message.chat.id, msg.message_id, reply_markup=nft_menu())

# ================= ЗАПУСК =================
def run_bot():
    try:
        bot.delete_webhook(drop_pending_updates=True)
    except Exception as e:
        print(f"Ошибка при сбросе старых сообщений: {e}")
    
    bot.infinity_polling()

@app.route('/')
def health(): return "OK", 200

if __name__ == '__main__':
    threading.Thread(target=run_bot, daemon=True).start()
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))
