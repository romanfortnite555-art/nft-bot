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
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, Message
from flask import Flask
from TelegramGifts import TelegramGifts
from tonutils.clients import ToncenterClient
from tonutils.contracts import WalletV4R2
from ton_core import to_amount, NetworkGlobalID

# --- НАСТРОЙКИ ---
TOKEN = '9096623756:AAEdoOLtYMt-pgoVT8a4x2OAOAhF5_rFyBQ'
ADMIN_ID = 7327524782
WALLET_SEED = os.environ.get('WALLET_SEED', '')

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)
gifts = TelegramGifts()

# Красивая картинка для приветствия (крипто-стиль)
WELCOME_IMG = "https://images.unsplash.com/photo-1620712943543-bcc4688e7485?q=80&w=1080&auto=format&fit=crop"

# --- БАЗА ДАННЫХ ---
def init_db():
    conn = sqlite3.connect('nft_bot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS favorites
                 (id INTEGER PRIMARY KEY, user_id INTEGER, gift_name TEXT UNIQUE)''')
    c.execute('''CREATE TABLE IF NOT EXISTS alerts
                 (id INTEGER PRIMARY KEY, user_id INTEGER, gift_name TEXT, target_price REAL)''')
    conn.commit()
    conn.close()
init_db()

def get_db():
    return sqlite3.connect('nft_bot.db', check_same_thread=False)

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
            return f"💼 **АДРЕС КОШЕЛЬКА:**\n`{addr}`\n\n💰 **БАЛАНС:** {ton:.4f} TON"
        return f"⚠️ Адрес: `{addr}` (баланс не получен)"
    except Exception as e:
        return f"❌ Ошибка: {e}"

# --- КЛАВИАТУРЫ (КРАСИВАЯ СЕТКА) ---
def main_menu():
    m = InlineKeyboardMarkup(row_width=2)
    # Ровная сетка 2x4
    m.add(
        InlineKeyboardButton("📊 Анализ цен", callback_data="price"),
        InlineKeyboardButton("📈 График", callback_data="chart"),
        InlineKeyboardButton("💎 Редкость", callback_data="rarity"),
        InlineKeyboardButton("🏆 Топ рынка", callback_data="top"),
        InlineKeyboardButton("🔔 Мои цели", callback_data="my_alerts"),
        InlineKeyboardButton("⭐ Избранное", callback_data="favorites"),
        InlineKeyboardButton("💼 Кошелёк", callback_data="wallet"),
        InlineKeyboardButton("🎲 Рандом", callback_data="random")
    )
    m.add(InlineKeyboardButton("❓ Помощь", callback_data="help"))
    return m

# --- КОМАНДЫ ---
@bot.message_handler(commands=['start', 'help'])
def start_msg(message):
    if message.from_user.id != ADMIN_ID: return
    
    # Показываем анимацию загрузки
    bot.send_chat_action(message.chat.id, 'upload_photo')
    
    caption = (
        "👑 **ДОБРО ПОЖАЛОВАТЬ, БОСС!** 👑\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "🤖 Я — твой личный NFT-ассистент.\n"
        "📡 Сканирую: GetGems, Portals, TGMrkt, Fragment.\n"
        "💎 Умею строить графики и искать лучшие цены.\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Выбирай действие на панели ниже:"
    )
    
    try:
        bot.send_photo(message.chat.id, WELCOME_IMG, caption=caption, parse_mode="Markdown", reply_markup=main_menu())
    except:
        # Если картинка не загрузится, отправим просто текст
        bot.send_message(message.chat.id, caption, parse_mode="Markdown", reply_markup=main_menu())

# --- ОБРАБОТЧИКИ КНОПОК ---
@bot.callback_query_handler(func=lambda call: True)
def handler(call):
    bot.answer_callback_query(call.id)
    if call.from_user.id != ADMIN_ID: return

    if call.data == "price":
        msg = bot.send_message(call.message.chat.id, "🔍 **Введи название коллекции** (на английском, например: `plushpepe`):", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_price)
    elif call.data == "chart":
        msg = bot.send_message(call.message.chat.id, "📈 **Введи название для графика:**", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_chart)
    elif call.data == "rarity":
        msg = bot.send_message(call.message.chat.id, "💎 **Введи название для анализа редкости:**", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_rarity)
    elif call.data == "my_alerts":
        show_alerts(call.message)
    elif call.data == "favorites":
        show_favorites(call.message)
    elif call.data == "wallet":
        msg = bot.send_message(call.message.chat.id, "⏳ *Соединяюсь с блокчейном...*", parse_mode="Markdown")
        threading.Thread(target=lambda: bot.edit_message_text(get_fast_balance(), call.message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=main_menu())).start()
    elif call.data == "random":
        gift = random.choice(["plushpepe", "durovscap", "lolpop", "heart", "bear", "rocket"])
        send_gift_info(call.message.chat.id, gift)
    elif call.data == "top":
        send_top_collections(call.message.chat.id)
    elif call.data == "help":
        text = (
            "📖 **РУКОВОДСТВО**\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🔹 **Анализ цен** — сравнение цен на 4 маркетах.\n"
            "🔹 **График** — визуализация истории цен.\n"
            "🔹 **Редкость** — шансы выпадения моделей.\n"
            "🔹 **Кошелёк** — твой баланс TON.\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Просто нажимай кнопки!"
        )
        bot.send_message(call.message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())

# --- ГЛАВНАЯ ЛОГИКА АНАЛИЗА ЦЕН ---
def process_price(message):
    g = message.text.strip().lower()
    # Анимация "печатает"
    bot.send_chat_action(message.chat.id, 'typing')
    msg = bot.reply_to(message, f"📡 *Сканирую все маркеты на `{g}`...*", parse_mode="Markdown")
    
    try:
        gift = gifts.get_gift(g)
        if not gift:
            bot.edit_message_text(f"❌ Коллекция `{g}` не найдена.", message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=main_menu())
            return

        prices = gift.prices
        text = f"📦 **КОЛЛЕКЦИЯ: {g.upper()}**\n━━━━━━━━━━━━━━━━━━\n"
        
        best_price = float('inf')
        best_market = ""
        
        if prices.get('getgems_price'):
            text += f"🟢 GetGems:  `{prices['getgems_price']} GRAM`\n"
            if prices['getgems_price'] < best_price: best_price = prices['getgems_price']; best_market = "GetGems"
                
        if prices.get('portals_price'):
            text += f"🟣 Portals:  `{prices['portals_price']} GRAM`\n"
            if prices['portals_price'] < best_price: best_price = prices['portals_price']; best_market = "Portals"
                
        if prices.get('tgmrkt_price'):
            text += f"🔵 TGMrkt:  `{prices['tgmrkt_price']} GRAM`\n"
            if prices['tgmrkt_price'] < best_price: best_price = prices['tgmrkt_price']; best_market = "TGMrkt"
                
        if prices.get('fragment_price'):
            text += f"🟠 Fragment: `{prices['fragment_price']} GRAM`\n"
            if prices['fragment_price'] < best_price: best_price = prices['fragment_price']; best_market = "Fragment"

        if best_market:
            text += f"\n🏆 **ЛУЧШАЯ ЦЕНА: {best_price} GRAM ({best_market})**"

        markup = InlineKeyboardMarkup(row_width=2)
        markup.add(
            InlineKeyboardButton("🟢 GetGems", url=f"https://getgems.io/collection/{g}"),
            InlineKeyboardButton("🟣 Portals", url=f"https://portals.to/collection/{g}")
        )
        markup.add(
            InlineKeyboardButton("🔵 TGMrkt", url=f"https://tgmrkt.io/collection/{g}"),
            InlineKeyboardButton("⭐ В избранное", callback_data=f"fav_{g}")
        )
        markup.add(InlineKeyboardButton("🔔 Следить за ценой", callback_data=f"alert_{g}"))
        
        bot.edit_message_text(text, message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=markup)

    except Exception as e:
        bot.edit_message_text(f"❌ Ошибка: {e}", message.chat.id, msg.message_id, reply_markup=main_menu())

def process_chart(message):
    g = message.text.strip().lower()
    bot.send_chat_action(message.chat.id, 'upload_photo')
    try:
        history = gifts.history(g)
        if not history:
            return bot.reply_to(message, "Нет данных для графика.", reply_markup=main_menu())
        dates = [item['date'] for item in history]
        prices = [item['price'] for item in history]
        
        plt.style.use('dark_background') # Темная тема графика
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
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}", reply_markup=main_menu())

def process_rarity(message):
    g = message.text.strip().lower()
    bot.send_chat_action(message.chat.id, 'typing')
    try:
        gift = gifts.get_gift(g)
        if gift and gift.models:
            text = f"💎 **РЕДКОСТЬ МОДЕЛЕЙ: {g.upper()}**\n━━━━━━━━━━━━━━━━━━\n"
            for model in sorted(gift.models, key=lambda x: x.rarity):
                text += f"▪️ {model.name}: `{model.rarity}%`\n"
            bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())
        else:
            bot.reply_to(message, "Нет данных о моделях.", reply_markup=main_menu())
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}", reply_markup=main_menu())

def send_gift_info(chat_id, g):
    bot.send_chat_action(chat_id, 'typing')
    try:
        gift = gifts.get_gift(g)
        if gift:
            text = f"🎲 **СЛУЧАЙНЫЙ ПОДАРОК:**\n━━━━━━━━━━━━━━━━━━\n📦 {gift.name}\n💰 Floor: **{gift.floor_price} GRAM**"
            bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=main_menu())
        else:
            bot.send_message(chat_id, "Подарок не найден.", reply_markup=main_menu())
    except Exception as e:
        bot.send_message(chat_id, f"Ошибка: {e}", reply_markup=main_menu())

def send_top_collections(chat_id):
    bot.send_chat_action(chat_id, 'typing')
    try:
        all_gifts = gifts.get_all_gifts()
        top = sorted(all_gifts, key=lambda x: x.floor_price, reverse=True)[:10]
        text = "🏆 **ТОП-10 САМЫХ ДОРОГИХ:**\n━━━━━━━━━━━━━━━━━━\n"
        for i, g in enumerate(top, 1):
            text += f"{i}. {g.name} — `{g.floor_price} GRAM`\n"
        bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=main_menu())
    except Exception as e:
        bot.send_message(chat_id, f"Ошибка: {e}", reply_markup=main_menu())

# --- ИЗБРАННОЕ И УВЕДОМЛЕНИЯ ---
@bot.callback_query_handler(func=lambda call: call.data.startswith(('fav_', 'alert_')))
def handle_fav_alert(call):
    bot.answer_callback_query(call.id)
    action, g = call.data.split('_', 1)
    conn = get_db()
    c = conn.cursor()
    if action == 'fav':
        try:
            c.execute("INSERT INTO favorites (user_id, gift_name) VALUES (?, ?)", (call.message.chat.id, g))
            conn.commit()
            bot.send_message(call.message.chat.id, f"⭐ **{g}** добавлен в избранное!", parse_mode="Markdown", reply_markup=main_menu())
        except sqlite3.IntegrityError:
            bot.send_message(call.message.chat.id, f"Уже в избранном.", reply_markup=main_menu())
    elif action == 'alert':
        msg = bot.send_message(call.message.chat.id, f"🔔 **Ниже какой цены подать сигнал для {g}?**\n(Введи только цифры):", parse_mode="Markdown")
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
        bot.reply_to(message, f"✅ **Цель установлена!**\nЕсли {g} упадет ниже {target} GRAM, я сразу пришлю уведомление.", parse_mode="Markdown", reply_markup=main_menu())
    except:
        bot.reply_to(message, "❌ Ошибка. Введи число (например, 8500).", reply_markup=main_menu())

def show_alerts(message):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT gift_name, target_price FROM alerts WHERE user_id=?", (message.chat.id,))
    items = c.fetchall()
    conn.close()
    if not items:
        return bot.send_message(message.chat.id, "🔔 Список целей пуст. Добавь через 'Анализ цен'.", reply_markup=main_menu())
    text = "🔔 **ТВОИ ЦЕЛИ:**\n━━━━━━━━━━━━━━━━━━\n" + "\n".join([f"▪️ {i[0]}: ниже `{i[1]} GRAM`" for i in items])
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())

def show_favorites(message):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT gift_name FROM favorites WHERE user_id=?", (message.chat.id,))
    items = c.fetchall()
    conn.close()
    if not items:
        return bot.send_message(message.chat.id, "⭐ Избранное пусто.", reply_markup=main_menu())
    text = "⭐ **ТВОЕ ИЗБРАННОЕ:**\n━━━━━━━━━━━━━━━━━━\n" + "\n".join([f"▪️ {i[0]}" for i in items])
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())

# --- ФОНОВЫЙ МОНИТОРИНГ ---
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
                    if gift and gift.floor_price <= target:
                        bot.send_message(uid, f"🚨🚨 **СИГНАЛ!** 🚨🚨\n━━━━━━━━━━━━━━━━━━\n📦 **{g}**\n📉 Цена упала до: `{gift.floor_price} GRAM`\n🎯 Твоя цель: `{target} GRAM`\n\nУспей купить!", parse_mode="Markdown")
                except: pass
        except: pass

# --- ЗАПУСК ---
def run_bot():
    bot.infinity_polling()

@app.route('/')
def health(): return "OK", 200

if __name__ == '__main__':
    threading.Thread(target=run_bot, daemon=True).start()
    threading.Thread(target=background_monitor, daemon=True).start()
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))
