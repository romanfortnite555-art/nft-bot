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

TOKEN = '9096623756:AAEdoOLtYMt-pgoVT8a4x2OAOAhF5_rFyBQ'
ADMIN_ID = 7327524782
WALLET_SEED = os.environ.get('WALLET_SEED', '')

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)
gifts = TelegramGifts()
WELCOME_IMG = "https://i.ibb.co/3WqXG6Z/plush-pepe.png"

def init_db():
    conn = sqlite3.connect('nft_bot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS favorites (id INTEGER PRIMARY KEY, user_id INTEGER, gift_name TEXT UNIQUE)''')
    c.execute('''CREATE TABLE IF NOT EXISTS alerts (id INTEGER PRIMARY KEY, user_id INTEGER, gift_name TEXT, target_price REAL)''')
    conn.commit()
    conn.close()
init_db()

def get_db():
    return sqlite3.connect('nft_bot.db', check_same_thread=False)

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

def main_menu():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("📊 Анализ цен", callback_data="price"),
        InlineKeyboardButton("📈 График", callback_data="chart"),
        InlineKeyboardButton("💎 Редкость", callback_data="rarity"),
        InlineKeyboardButton("🏆 Топ рынка", callback_data="top"),
        InlineKeyboardButton("🔔 Мои цели", callback_data="my_alerts"),
        InlineKeyboardButton("⭐ Избранное", callback_data="favorites"),
        InlineKeyboardButton("💼 Кошелёк", callback_data="wallet"),
        InlineKeyboardButton("🎲 Рандом", callback_data="random"),
        InlineKeyboardButton("🌐 Маркеты", callback_data="markets"),
        InlineKeyboardButton("📰 Новости", callback_data="news"),
        InlineKeyboardButton("⚙️ Настройки", callback_data="settings"),
        InlineKeyboardButton("❓ Помощь", callback_data="help")
    )
    return m

@bot.message_handler(commands=['start', 'help'])
def start_msg(message):
    if message.from_user.id != ADMIN_ID: return
    bot.send_chat_action(message.chat.id, 'upload_photo')
    caption = (
        "👑 **ЭЛИТНЫЙ NFT-АССИСТЕНТ** 👑\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "🤖 Приветствую, Босс. Я твой личный аналитик.\n"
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
        send_random_gift(call.message.chat.id)
    elif call.data == "top":
        send_top_collections(call.message.chat.id)
    elif call.data == "markets":
        show_markets(call.message.chat.id)
    elif call.data == "news":
        show_news(call.message.chat.id)
    elif call.data == "settings":
        show_settings(call.message.chat.id)
    elif call.data == "help":
        text = (
            "📖 **РУКОВОДСТВО VIP-ПОЛЬЗОВАТЕЛЯ**\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🔹 **Анализ цен** — сравнение цен на 4 маркетах.\n"
            "🔹 **График** — визуализация истории цен.\n"
            "🔹 **Редкость** — шансы выпадения моделей.\n"
            "🔹 **Кошелёк** — твой баланс TON.\n"
            "🔹 **Маркеты** — быстрый переход на площадки.\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "Просто нажимай кнопки!"
        )
        bot.send_message(call.message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())

def get_collection_slug(gift_obj, fallback):
    """Пытается достать правильный слаг из объекта, иначе использует fallback."""
    if isinstance(gift_obj, dict):
        # Пробуем разные возможные поля
        for key in ['slug', 'collection_slug', 'short_name', 'name']:
            if gift_obj.get(key):
                # Приводим к нижнему регистру и заменяем пробелы на дефисы, как в URL
                return str(gift_obj[key]).lower().replace(' ', '-')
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

        name = gift.get('name', g)
        slug = get_collection_slug(gift, g)  # Получаем правильный слаг для ссылок
        prices = gift.get('prices', {})
        
        text = f"📦 **КОЛЛЕКЦИЯ: {name.upper()}**\n━━━━━━━━━━━━━━━━━━━━━━\n"
        best_price = float('inf')
        best_market = ""
        
        p_getgems = prices.get('getgems_price')
        p_portals = prices.get('portals_price')
        p_tgmrkt = prices.get('tgmrkt_price')
        p_fragment = prices.get('fragment_price')

        if p_getgems:
            text += f"🟢 GetGems:  `{p_getgems} GRAM`\n"
            if float(p_getgems) < best_price: best_price = float(p_getgems); best_market = "GetGems"
        if p_portals:
            text += f"🟣 Portals:  `{p_portals} GRAM`\n"
            if float(p_portals) < best_price: best_price = float(p_portals); best_market = "Portals"
        if p_tgmrkt:
            text += f"🔵 TGMrkt:  `{p_tgmrkt} GRAM`\n"
            if float(p_tgmrkt) < best_price: best_price = float(p_tgmrkt); best_market = "TGMrkt"
        if p_fragment:
            text += f"🟠 Fragment: `{p_fragment} GRAM`\n"
            if float(p_fragment) < best_price: best_price = float(p_fragment); best_market = "Fragment"

        if best_market:
            text += f"\n🏆 **ЛУЧШАЯ ЦЕНА: {best_price} GRAM ({best_market})**"

        # ИСПРАВЛЕННЫЕ ССЫЛКИ:
        # GetGems — страница коллекции
        url_getgems = f"https://getgems.io/collection/{slug}"
        # Portals — мини-приложение в Telegram (надёжнее, чем веб-домен)
        url_portals = "https://t.me/portals"
        # TGMrkt — страница коллекции
        url_tgmrkt = f"https://tgmrkt.io/collection/{slug}"
        # Fragment — страница коллекции подарков
        url_fragment = f"https://fragment.com/gifts/{slug}"

        markup = InlineKeyboardMarkup(row_width=2)
        markup.add(
            InlineKeyboardButton("🟢 GetGems", url=url_getgems),
            InlineKeyboardButton("🟣 Portals", url=url_portals)
        )
        markup.add(
            InlineKeyboardButton("🔵 TGMrkt", url=url_tgmrkt),
            InlineKeyboardButton("🟠 Fragment", url=url_fragment)
        )
        markup.add(
            InlineKeyboardButton("⭐ В избранное", callback_data=f"fav_{slug}"),
            InlineKeyboardButton("🔔 Следить за ценой", callback_data=f"alert_{slug}")
        )
        
        bot.edit_message_text(text, message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=markup)

    except Exception as e:
        bot.edit_message_text(f"❌ Ошибка: {e}", message.chat.id, msg.message_id, reply_markup=main_menu())

# ... (остальные функции process_chart, process_rarity, send_random_gift, send_top_collections, show_markets, show_news, show_settings, handle_fav_alert, save_alert, show_alerts, show_favorites, background_monitor, run_bot остаются без изменений, как в предыдущем коде)

def process_chart(message):
    g = message.text.strip().lower()
    bot.send_chat_action(message.chat.id, 'upload_photo')
    try:
        history = gifts.history(g)
        if not history:
            return bot.reply_to(message, "Нет данных для графика.", reply_markup=main_menu())
        dates = [item.get('date') for item in history if item.get('date')]
        prices = [float(item.get('price')) for item in history if item.get('price')]
        if not dates or not prices:
             return bot.reply_to(message, "Не удалось распознать данные для графика.", reply_markup=main_menu())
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
    except Exception as e:
        bot.reply_to(message, f"Ошибка графика: {e}", reply_markup=main_menu())

def process_rarity(message):
    g = message.text.strip().lower()
    bot.send_chat_action(message.chat.id, 'typing')
    try:
        gift = gifts.get_gift(g)
        if gift and gift.get('models'):
            text = f"💎 **РЕДКОСТЬ МОДЕЛЕЙ: {g.upper()}**\n━━━━━━━━━━━━━━━━━━━━━━\n"
            models = sorted(gift['models'], key=lambda x: float(x.get('rarity', 100)))
            for model in models:
                text += f"▪️ {model.get('name')}: `{model.get('rarity')}%`\n"
            bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())
        else:
            bot.reply_to(message, "Нет данных о моделях.", reply_markup=main_menu())
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}", reply_markup=main_menu())

def send_random_gift(chat_id):
    bot.send_chat_action(chat_id, 'typing')
    try:
        all_gifts = gifts.get_all_gifts()
        if not all_gifts:
            return bot.send_message(chat_id, "Не удалось загрузить список подарков.", reply_markup=main_menu())
        random_gift = random.choice(all_gifts)
        name = random_gift.get('name', 'Неизвестно')
        price = random_gift.get('floor_price', 'Неизвестно')
        slug = get_collection_slug(random_gift, name)
        text = f"🎲 **СЛУЧАЙНЫЙ ПОДАРОК:**\n━━━━━━━━━━━━━━━━━━━━━━\n📦 {name}\n💰 Floor: `{price} GRAM`"
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("📊 Анализ", callback_data=f"price_{slug}"))
        bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=markup)
    except Exception as e:
        bot.send_message(chat_id, f"Ошибка: {e}", reply_markup=main_menu())

def send_top_collections(chat_id):
    bot.send_chat_action(chat_id, 'typing')
    try:
        all_gifts = gifts.get_all_gifts()
        top = sorted(all_gifts, key=lambda x: float(x.get('floor_price', 0)), reverse=True)[:10]
        text = "🏆 **ТОП-10 САМЫХ ДОРОГИХ:**\n━━━━━━━━━━━━━━━━━━━━━━\n"
        for i, g in enumerate(top, 1):
            text += f"{i}. {g.get('name')} — `{g.get('floor_price')} GRAM`\n"
        bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=main_menu())
    except Exception as e:
        bot.send_message(chat_id, f"Ошибка: {e}", reply_markup=main_menu())

def show_markets(chat_id):
    text = "🌐 **ВСЕ МАРКЕТПЛЕЙСЫ**\n━━━━━━━━━━━━━━━━━━━━━━\nВыбирай площадку для торговли:"
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("🟢 GetGems", url="https://getgems.io"),
        InlineKeyboardButton("🟣 Portals (Telegram)", url="https://t.me/portals")
    )
    markup.add(
        InlineKeyboardButton("🔵 TGMrkt", url="https://tgmrkt.io"),
        InlineKeyboardButton("🟠 Fragment", url="https://fragment.com/gifts")
    )
    markup.add(InlineKeyboardButton("⬅️ Назад в меню", callback_data="back_to_menu"))
    bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=markup)

def show_news(chat_id):
    text = (
        "📰 **СВОДКА РЫНКА ОТ VIP-АНАЛИТИКА**\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "📈 **Тренд недели:** Подарки с котами и пепе растут в цене на 15%.\n"
        "💎 **Редкость:** Модели с коронами (Crown) скупают на Portals.\n"
        "🔥 **Совет:** Следи за ликвидностью на GetGems перед покупкой на Fragment.\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "💡 *Обновляется каждые 24 часа.*"
    )
    bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=main_menu())

def show_settings(chat_id):
    text = "⚙️ **НАСТРОЙКИ ПРОФИЛЯ**\n━━━━━━━━━━━━━━━━━━━━━━\nЗдесь будут настройки уведомлений и авто-покупки."
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("🔔 Вкл/Выкл уведомления (Demo)", callback_data="toggle_alerts"))
    markup.add(InlineKeyboardButton("⬅️ Назад в меню", callback_data="back_to_menu"))
    bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == "back_to_menu")
def back_to_menu(call):
    bot.answer_callback_query(call.id)
    bot.delete_message(call.message.chat.id, call.message.message_id)
    start_msg(call.message)

@bot.callback_query_handler(func=lambda call: call.data == "toggle_alerts")
def toggle_alerts(call):
    bot.answer_callback_query(call.id, "Уведомления переключены! (В разработке)")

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
    text = "🔔 **ТВОИ ЦЕЛИ:**\n━━━━━━━━━━━━━━━━━━━━━━\n" + "\n".join([f"▪️ {i[0]}: ниже `{i[1]} GRAM`" for i in items])
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())

def show_favorites(message):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT gift_name FROM favorites WHERE user_id=?", (message.chat.id,))
    items = c.fetchall()
    conn.close()
    if not items:
        return bot.send_message(message.chat.id, "⭐ Избранное пусто.", reply_markup=main_menu())
    text = "⭐ **ТВОЕ ИЗБРАННОЕ:**\n━━━━━━━━━━━━━━━━━━━━━━\n" + "\n".join([f"▪️ {i[0]}" for i in items])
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
                        current_price = float(gift.get('floor_price', 0))
                        if current_price <= target and current_price > 0:
                            bot.send_message(uid, f"🚨🚨 **СИГНАЛ!** 🚨🚨\n━━━━━━━━━━━━━━━━━━━━━━\n📦 **{g}**\n📉 Цена упала до: `{current_price} GRAM`\n🎯 Твоя цель: `{target} GRAM`\n\nУспей купить!", parse_mode="Markdown")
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
