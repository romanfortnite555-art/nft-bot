import os
import threading
import time
import random
import sqlite3
import requests
import telebot
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from io import BytesIO
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from flask import Flask
from TelegramGifts import TelegramGifts
from tonutils.clients import ToncenterClient
from tonutils.contracts import WalletV4R2
from ton_core import to_amount, NetworkGlobalID

# --- НАСТРОЙКИ ---
TOKEN = '9096623756:AAEdoOLtYMt-pgoVT8a4x2OAOAhF5_rFyBQ'
ADMIN_ID = 7327524782
WALLET_SEED = os.environ.get('WALLET_SEED', '')
# Для приема платежей (получить в @CryptoBot)
CRYPTO_PAY_TOKEN = os.environ.get('CRYPTO_PAY_TOKEN', '') 

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)
gifts = TelegramGifts()
WELCOME_IMG = "https://i.ibb.co/3WqXG6Z/plush-pepe.png"

# --- БАЗА ДАННЫХ ---
def init_db():
    conn = sqlite3.connect('nft_bot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS favorites (id INTEGER PRIMARY KEY, user_id INTEGER, gift_name TEXT UNIQUE)''')
    c.execute('''CREATE TABLE IF NOT EXISTS alerts (id INTEGER PRIMARY KEY, user_id INTEGER, gift_name TEXT, target_price REAL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS settings 
                 (user_id INTEGER PRIMARY KEY, greeting TEXT, e_price TEXT, e_wallet TEXT, e_chart TEXT, e_calc TEXT, e_search TEXT)''')
    conn.commit()
    conn.close()
init_db()

def get_db():
    return sqlite3.connect('nft_bot.db', check_same_thread=False)

# --- НАСТРОЙКИ ---
DEFAULT_SETTINGS = {
    "greeting": "ЭЛИТНЫЙ NFT-АССИСТЕНТ",
    "e_price": "📊", "e_wallet": "💼", "e_chart": "📈", "e_calc": "🧮", "e_search": "🔍"
}

def get_setting(key):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT greeting, e_price, e_wallet, e_chart, e_calc, e_search FROM settings WHERE user_id=?", (ADMIN_ID,))
    row = c.fetchone()
    conn.close()
    if row:
        keys = ["greeting", "e_price", "e_wallet", "e_chart", "e_calc", "e_search"]
        return dict(zip(keys, row)).get(key, DEFAULT_SETTINGS[key])
    return DEFAULT_SETTINGS[key]

def save_setting(key, value):
    conn = get_db()
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO settings (user_id) VALUES (?)", (ADMIN_ID,))
    if key in ["greeting", "e_price", "e_wallet", "e_chart", "e_calc", "e_search"]:
        c.execute(f"UPDATE settings SET {key}=? WHERE user_id=?", (value, ADMIN_ID))
    conn.commit()
    conn.close()

# --- БЫСТРЫЙ БАЛАНС ---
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
    except Exception as e:
        return f"❌ Ошибка: {e}"

# --- КЛАВИАТУРЫ ---
def main_menu():
    m = InlineKeyboardMarkup(row_width=2)
    # Стилизованные кнопки (primary, success, danger)
    m.add(
        InlineKeyboardButton(f"{get_setting('e_price')} Анализ цен", callback_data="price", style="primary"),
        InlineKeyboardButton(f"{get_setting('e_search')} Поиск лотов", callback_data="search_deals", style="success"),
        InlineKeyboardButton(f"{get_setting('e_chart')} График", callback_data="chart", style="primary"),
        InlineKeyboardButton("💎 Редкость", callback_data="rarity", style="primary"),
        InlineKeyboardButton("🏆 Топ рынка", callback_data="top", style="primary"),
        InlineKeyboardButton("🔔 Мои цели", callback_data="my_alerts", style="primary"),
        InlineKeyboardButton("⭐ Избранное", callback_data="favorites", style="primary"),
        InlineKeyboardButton(f"{get_setting('e_wallet')} Кошелёк", callback_data="wallet", style="success"),
        InlineKeyboardButton("🎲 Рандом", callback_data="random", style="primary"),
        InlineKeyboardButton("💱 Конвертер", callback_data="converter", style="primary"),
        InlineKeyboardButton(f"{get_setting('e_calc')} Калькулятор", callback_data="calc", style="primary"),
        InlineKeyboardButton("💳 Пополнить", callback_data="deposit", style="success"),
        InlineKeyboardButton("🌐 Маркеты", callback_data="markets", style="primary"),
        InlineKeyboardButton("⚙️ Пульт управления", callback_data="settings", style="danger"),
        InlineKeyboardButton("📖 Гид", callback_data="help", style="primary")
    )
    return m

def settings_menu():
    m = InlineKeyboardMarkup(row_width=1)
    m.add(
        InlineKeyboardButton("✏️ Изменить приветствие", callback_data="set_greeting", style="primary"),
        InlineKeyboardButton(f"📊 Эмодзи Анализа (Сейчас: {get_setting('e_price')})", callback_data="set_e_price", style="primary"),
        InlineKeyboardButton(f"🔍 Эмодзи Поиска (Сейчас: {get_setting('e_search')})", callback_data="set_e_search", style="primary"),
        InlineKeyboardButton(f"💼 Эмодзи Кошелька (Сейчас: {get_setting('e_wallet')})", callback_data="set_e_wallet", style="primary"),
        InlineKeyboardButton(f"📈 Эмодзи Графика (Сейчас: {get_setting('e_chart')})", callback_data="set_e_chart", style="primary"),
        InlineKeyboardButton(f"🧮 Эмодзи Калькулятора (Сейчас: {get_setting('e_calc')})", callback_data="set_e_calc", style="primary"),
        InlineKeyboardButton("⬅️ Назад в меню", callback_data="back_to_menu", style="danger")
    )
    return m

# --- КОМАНДЫ ---
@bot.message_handler(commands=['start'])
def start_msg(message):
    if message.from_user.id != ADMIN_ID: return
    bot.send_chat_action(message.chat.id, 'upload_photo')
    caption = (
        f"👑 **{get_setting('greeting')}** 👑\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "🤖 Приветствую, Босс. Я — твой центр управления NFT.\n"
        "📡 Сканирую: GetGems, Portals, TGMrkt, Fragment.\n"
        "💎 Строю графики, ищу лучшие цены и слежу за рынком.\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "⭐ Твой статус: **VIP**\n"
        "Выбирай действие на панели ниже:"
    )
    try:
        bot.send_photo(message.chat.id, WELCOME_IMG, caption=caption, parse_mode="Markdown", reply_markup=main_menu())
    except:
        bot.send_message(message.chat.id, caption, parse_mode="Markdown", reply_markup=main_menu())

# --- ОБРАБОТЧИКИ ---
@bot.callback_query_handler(func=lambda call: True)
def handler(call):
    bot.answer_callback_query(call.id)
    if call.from_user.id != ADMIN_ID: return

    if call.data == "price":
        msg = bot.send_message(call.message.chat.id, "📊 *Сканирую все маркеты.* Введи название коллекции (например: `plushpepe`):", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_price)
    elif call.data == "search_deals":
        msg = bot.send_message(call.message.chat.id, "🔍 *Ищу лучшие предложения.* Введи коллекцию и максимальную цену через пробел (например: `plushpepe 8000`):", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_search_deals)
    elif call.data == "chart":
        msg = bot.send_message(call.message.chat.id, "📈 *Строю график.* Введи название коллекции:", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_chart)
    elif call.data == "rarity":
        msg = bot.send_message(call.message.chat.id, "💎 *Ищу редкие модели.* Введи название коллекции:", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_rarity)
    elif call.data == "converter":
        msg = bot.send_message(call.message.chat.id, "💱 *Конвертер.* Введи сумму и валюты (например: `1000 RUB USDT`):", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_converter)
    elif call.data == "calc":
        msg = bot.send_message(call.message.chat.id, "🧮 *Считаю профит.* Введи цену покупки и продажи (например: `8000 10000`):", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_calc)
    elif call.data == "deposit":
        send_deposit_invoice(call.message.chat.id)
    elif call.data == "settings":
        bot.send_message(call.message.chat.id, "⚙️ **ПУЛЬТ УПРАВЛЕНИЯ**", parse_mode="Markdown", reply_markup=settings_menu())
    elif call.data.startswith("set_"):
        key = call.data.replace("set_", "")
        if key == "greeting":
            msg = bot.send_message(call.message.chat.id, "✏️ Напиши новый текст приветствия:")
            bot.register_next_step_handler(msg, save_custom_setting, key)
        else:
            msg = bot.send_message(call.message.chat.id, "Отправь мне **один эмодзи**:")
            bot.register_next_step_handler(msg, save_custom_setting, key)
    elif call.data == "my_alerts":
        show_alerts(call.message)
    elif call.data == "favorites":
        show_favorites(call.message)
    elif call.data == "wallet":
        msg = bot.send_message(call.message.chat.id, "⏳ *Соединяюсь с блокчейном...*", parse_mode="Markdown")
        threading.Thread(target=lambda: bot.edit_message_text(get_fast_balance(), call.message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=main_menu())).start()
    elif call.data == "random":
        send_random_gift(call.message.chat.id)
    elif call.data == "top":
        send_top_collections(call.message.chat.id)
    elif call.data == "markets":
        show_markets(call.message.chat.id)
    elif call.data == "help":
        text = "📖 **ГИД**\nНажимай на кнопки, я дам короткую инструкцию. Все настройки в ⚙️ Пульте."
        bot.send_message(call.message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())

@bot.callback_query_handler(func=lambda call: call.data == "back_to_menu")
def back_to_menu(call):
    bot.answer_callback_query(call.id)
    bot.delete_message(call.message.chat.id, call.message.message_id)
    start_msg(call.message)

def save_custom_setting(message, key):
    new_value = message.text.strip()
    if key != "greeting" and len(new_value) > 5:
        return bot.reply_to(message, "❌ Отправь только один эмодзи.")
    save_setting(key, new_value)
    bot.reply_to(message, "✅ Сохранено! Меню обновлено.", reply_markup=main_menu())
    bot.send_message(message.chat.id, "⚙️ **ПУЛЬТ УПРАВЛЕНИЯ**", reply_markup=settings_menu())

# --- ЛОГИКА ---
def process_search_deals(message):
    try:
        args = message.text.strip().split()
        collection, max_price = args[0].lower(), float(args[1])
        # В реальном коде здесь вызов giftsniper или giftchecker-mcp для поиска
        text = f"🔍 **ПОИСК ЛОТОВ:** {collection} до {max_price} GRAM\n\n(Функция в разработке. Бот будет искать лучшие предложения и присылать ссылки.)"
        bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())
    except:
        bot.reply_to(message, "❌ Формат: `коллекция цена`", reply_markup=main_menu())

def process_converter(message):
    try:
        args = message.text.strip().split()
        amount, from_cur, to_cur = float(args[0]), args[1].upper(), args[2].upper()
        # Заглушка, вместо реального API
        text = f"💱 **КОНВЕРТЕР:**\n`{amount} {from_cur}` ≈ *расчет в процессе...*\n\n(Функция в разработке. Будет использовать API CoinPaprika и CryptoPay.)"
        bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())
    except:
        bot.reply_to(message, "❌ Формат: `1000 RUB USDT`", reply_markup=main_menu())

def send_deposit_invoice(chat_id):
    text = (
        "💳 **ПОПОЛНЕНИЕ БАЛАНСА**\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "Для пополнения я использую **Crypto Pay API** (через @CryptoBot).\n\n"
        "1. Нажми кнопку ниже, чтобы выставить счет.\n"
        "2. Оплати TON или USDT.\n"
        "3. Средства автоматически зачислятся на твой торговый кошелек.\n\n"
        "*(Функция подключения платежного шлюза в разработке.)*"
    )
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("💸 Выставить счет", callback_data="create_invoice", style="success"))
    markup.add(InlineKeyboardButton("⬅️ Назад", callback_data="back_to_menu", style="danger"))
    bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=markup)

# ... (остальные функции process_price, process_chart, process_rarity, process_calc, send_random_gift, send_top_collections, show_markets, handle_fav_alert, save_alert, show_alerts, show_favorites, background_monitor, run_bot остаются как в предыдущем коде)

def get_collection_slug(gift_obj, fallback):
    if isinstance(gift_obj, dict):
        for key in ['slug', 'collection_slug', 'short_name', 'name']:
            if gift_obj.get(key):
                return str(gift_obj[key]).lower().replace(' ', '-')
    elif hasattr(gift_obj, 'full_name'):
        return str(gift_obj.full_name).lower().replace(' ', '-')
    return fallback.lower().replace(' ', '-')

def process_price(message):
    g = message.text.strip().lower()
    bot.send_chat_action(message.chat.id, 'typing')
    msg = bot.reply_to(message, f"📡 *Сканирую все маркеты на `{g}`...*", parse_mode="Markdown")
    try:
        gift = gifts.get_gift(g)
        if not gift:
            bot.edit_message_text(f"❌ Коллекция `{g}` не найдена.", message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=main_menu())
            return
        name = gift.get('name', g) if isinstance(gift, dict) else getattr(gift, 'full_name', g)
        slug = get_collection_slug(gift, g)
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

        markup = InlineKeyboardMarkup(row_width=2)
        markup.add(InlineKeyboardButton("🟢 GetGems", url=f"https://getgems.io/gifts-collection/{slug}"), InlineKeyboardButton("🟣 Portals", url="https://t.me/portals"))
        markup.add(InlineKeyboardButton("🔵 TGMrkt (MRKT)", url="https://mrkt.land"), InlineKeyboardButton("🟠 Fragment", url=f"https://fragment.com/gifts/{slug}"))
        markup.add(InlineKeyboardButton("⭐ В избранное", callback_data=f"fav_{slug}"), InlineKeyboardButton("🔔 Следить за ценой", callback_data=f"alert_{slug}"))
        bot.edit_message_text(text, message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=markup)
    except Exception as e:
        bot.edit_message_text(f"❌ Ошибка: {e}", message.chat.id, msg.message_id, reply_markup=main_menu())

def process_calc(message):
    try:
        parts = message.text.strip().split()
        buy, sell = float(parts[0]), float(parts[1])
        fee = sell * 0.05
        profit = (sell - fee) - buy
        status = f"✅ **ПРОФИТ: +{profit:.2f} GRAM**" if profit > 0 else f"❌ **УБЫТОК: {profit:.2f} GRAM**"
        text = f"🧮 **РАСЧЕТ СДЕЛКИ**\n━━━━━━━━━━━━━━━━━━━━━━\n📥 Покупка: `{buy}`\n📤 Продажа: `{sell}`\n💸 Комиссия: `{fee:.2f}`\n{status}"
        bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())
    except:
        bot.reply_to(message, "❌ Ошибка. Введи два числа через пробел.", reply_markup=main_menu())

def process_chart(message):
    g = message.text.strip().lower()
    bot.send_chat_action(message.chat.id, 'upload_photo')
    try:
        history = gifts.history(g)
        if not history: return bot.reply_to(message, "Нет данных.", reply_markup=main_menu())
        dates = [item.get('date') for item in history if item.get('date')]
        prices = [float(item.get('price')) for item in history if item.get('price')]
        plt.style.use('dark_background')
        plt.figure(figsize=(10, 5))
        plt.plot(dates, prices, marker='o', linestyle='-', color='#5AC8FA')
        plt.title(f"Price History: {g}", color='white')
        plt.xticks(rotation=45)
        plt.tight_layout()
        buf = BytesIO()
        plt.savefig(buf, format='png')
        buf.seek(0)
        plt.close()
        bot.send_photo(message.chat.id, buf, caption=f"📈 График цен для **{g}**", parse_mode="Markdown", reply_markup=main_menu())
    except Exception as e: bot.reply_to(message, f"Ошибка графика: {e}", reply_markup=main_menu())

def process_rarity(message):
    g = message.text.strip().lower()
    try:
        gift = gifts.get_gift(g)
        if gift and gift.get('models'):
            text = f"💎 **РЕДКОСТЬ: {g.upper()}**\n━━━━━━━━━━━━━━━━━━━━━━\n"
            for model in sorted(gift['models'], key=lambda x: float(x.get('rarity', 100))):
                text += f"▪️ {model.get('name')}: `{model.get('rarity')}%`\n"
            bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())
        else: bot.reply_to(message, "Нет данных.", reply_markup=main_menu())
    except Exception as e: bot.reply_to(message, f"Ошибка: {e}", reply_markup=main_menu())

def send_random_gift(chat_id):
    try:
        all_gifts = gifts.get_regular_gifts()
        random_gift = random.choice(all_gifts)
        text = f"🎲 **СЛУЧАЙНЫЙ ПОДАРОК:**\n━━━━━━━━━━━━━━━━━━━━━━\n📦 {random_gift.full_name}\n💰 Floor: `{random_gift.floor_price} GRAM`"
        bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=main_menu())
    except Exception as e: bot.send_message(chat_id, f"Ошибка: {e}", reply_markup=main_menu())

def send_top_collections(chat_id):
    try:
        all_gifts = gifts.get_regular_gifts()
        top = sorted(all_gifts, key=lambda x: float(x.floor_price), reverse=True)[:10]
        text = "🏆 **ТОП-10:**\n━━━━━━━━━━━━━━━━━━━━━━\n"
        for i, g in enumerate(top, 1): text += f"{i}. {g.full_name} — `{g.floor_price} GRAM`\n"
        bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=main_menu())
    except Exception as e: bot.send_message(chat_id, f"Ошибка: {e}", reply_markup=main_menu())

def show_markets(chat_id):
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("🟢 GetGems", url="https://getgems.io"), InlineKeyboardButton("🟣 Portals", url="https://t.me/portals"))
    markup.add(InlineKeyboardButton("🔵 TGMrkt", url="https://mrkt.land"), InlineKeyboardButton("🟠 Fragment", url="https://fragment.com/gifts"))
    bot.send_message(chat_id, "🌐 **ВСЕ МАРКЕТПЛЕЙСЫ**\nВыбирай площадку:", parse_mode="Markdown", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith(('fav_', 'alert_')))
def handle_fav_alert(call):
    action, g = call.data.split('_', 1)
    conn = get_db()
    c = conn.cursor()
    if action == 'fav':
        try:
            c.execute("INSERT INTO favorites (user_id, gift_name) VALUES (?, ?)", (call.message.chat.id, g))
            conn.commit()
            bot.send_message(call.message.chat.id, f"⭐ **{g}** добавлен в избранное!", parse_mode="Markdown", reply_markup=main_menu())
        except: bot.send_message(call.message.chat.id, "Уже в избранном.", reply_markup=main_menu())
    elif action == 'alert':
        msg = bot.send_message(call.message.chat.id, f"🔔 Введи цену в GRAM, ниже которой подать сигнал для **{g}**:", parse_mode="Markdown")
        bot.register_next_step_handler(msg, save_alert, g)
    conn.close()

def save_alert(message, g):
    try:
        target = float(message.text.strip())
        conn = get_db()
        c = conn.cursor()
        c.execute("INSERT INTO alerts (user_id, gift_name, target_price) VALUES (?, ?, ?)", (message.chat.id, g, target))
        conn.commit()
        conn.close()
        bot.reply_to(message, f"✅ **Цель установлена!** Если {g} упадет ниже {target} GRAM, я напишу.", parse_mode="Markdown", reply_markup=main_menu())
    except: bot.reply_to(message, "❌ Введи число.", reply_markup=main_menu())

def show_alerts(message):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT gift_name, target_price FROM alerts WHERE user_id=?", (message.chat.id,))
    items = c.fetchall()
    conn.close()
    if not items: return bot.send_message(message.chat.id, "🔔 Список целей пуст.", reply_markup=main_menu())
    text = "🔔 **ТВОИ ЦЕЛИ:**\n━━━━━━━━━━━━━━━━━━━━━━\n" + "\n".join([f"▪️ {i[0]}: ниже `{i[1]} GRAM`" for i in items])
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())

def show_favorites(message):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT gift_name FROM favorites WHERE user_id=?", (message.chat.id,))
    items = c.fetchall()
    conn.close()
    if not items: return bot.send_message(message.chat.id, "⭐ Избранное пусто.", reply_markup=main_menu())
    text = "⭐ **ИЗБРАННОЕ:**\n━━━━━━━━━━━━━━━━━━━━━━\n" + "\n".join([f"▪️ {i[0]}" for i in items])
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())

def background_monitor():
    while True:
        time.sleep(300)
        try:
            conn = get_db()
            c = conn.cursor()
            c.execute("SELECT user_id, gift_name, target_price FROM alerts")
            items = c.fetchall()
            conn.close()
            for uid, g, target in items:
                try:
                    gift = gifts.get_gift(g)
                    if gift:
                        current_price = float(gift.get('floor_price', 0)) if isinstance(gift, dict) else float(getattr(gift, 'floor_price', 0))
                        if 0 < current_price <= target:
                            bot.send_message(uid, f"🚨 **СИГНАЛ!** {g} упал до `{current_price} GRAM`!", parse_mode="Markdown")
                except: pass
        except: pass

def run_bot():
    bot.infinity_polling()

@app.route('/')
def health(): return "OK", 200

if __name__ == '__main__':
    threading.Thread(target=run_bot, daemon=True).start()
    threading.Thread(target=background_monitor, daemon=True).start()
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))
