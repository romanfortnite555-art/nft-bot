import os
import threading
import telebot
import sqlite3
import time
import random
import asyncio
import telegram_gifts_price as tgp
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, Message
from flask import Flask

# --- БИБЛИОТЕКИ ДЛЯ TON (НОВЫЕ ИМПОРТЫ) ---
from tonutils.clients import TonapiClient
from tonutils.contracts import WalletV4R2
from ton_core import to_amount, NetworkGlobalID

# --- НАСТРОЙКИ ---
TOKEN = '9096623756:AAEdoOLtYMt-pgoVT8a4x2OAOAhF5_rFyBQ'
ADMIN_ID = 7327524782
WALLET_SEED = os.environ.get('WALLET_SEED', '') 

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

# --- ФИЛЬТР ДОСТУПА (ТОЛЬКО ДЛЯ ТЕБЯ) ---
def admin_only(func):
    def wrapper(message: Message):
        if message.from_user.id != ADMIN_ID:
            bot.reply_to(message, "⛔ Доступ запрещен. Я служу только своему создателю!")
            return
        return func(message)
    return wrapper

# --- БАЗА ДАННЫХ ---
def init_db():
    conn = sqlite3.connect('nft_bot.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS purchases
                 (id INTEGER PRIMARY KEY, user_id INTEGER, gift_name TEXT, price REAL, buy_date TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS watchlist
                 (id INTEGER PRIMARY KEY, user_id INTEGER, gift_name TEXT, target_price REAL)''')
    conn.commit()
    conn.close()

init_db()

# --- АСИНХРОННАЯ ПРОВЕРКА БАЛАНСА TON ---
async def get_wallet_balance():
    if not WALLET_SEED:
        return "❌ Ошибка: Сид-фраза не найдена в настройках (WALLET_SEED)."
    try:
        client = TonapiClient(network=NetworkGlobalID.MAINNET)
        wallet, _, _, _ = WalletV4R2.from_mnemonic(client, WALLET_SEED)
        
        await wallet.refresh()
        balance_ton = to_amount(wallet.balance)
        
        return (f"💼 **Твой бот-кошелек:**\n`{wallet.address.to_str(is_bounceable=False)}`\n\n"
                f"💰 **Баланс:** {balance_ton} TON\n"
                f"*(Чтобы пополнить, просто переведи TON на этот адрес)*")
    except Exception as e:
        return f"❌ Ошибка при проверке баланса: {e}"

# --- КЛАВИАТУРЫ ---
def main_menu():
    markup = InlineKeyboardMarkup(row_width=2)
    btn1 = InlineKeyboardButton("📊 Узнать цену", callback_data="check_price")
    btn2 = InlineKeyboardButton("🔔 Уведомления", callback_data="my_alerts")
    btn3 = InlineKeyboardButton("💼 Мой кошелек", callback_data="wallet_info")
    btn4 = InlineKeyboardButton("🛒 История покупок", callback_data="my_purchases")
    btn5 = InlineKeyboardButton("🤖 Купить NFT", callback_data="buy_gift")
    btn6 = InlineKeyboardButton("💸 Продать NFT", callback_data="sell_gift")
    btn7 = InlineKeyboardButton("🎲 Рандомный подарок", callback_data="random_gift")
    btn8 = InlineKeyboardButton("⚙️ Настройки", callback_data="settings")
    btn9 = InlineKeyboardButton("❓ Инструкция", callback_data="help")
    markup.add(btn1, btn2, btn3, btn4)
    markup.add(btn5, btn6, btn7, btn8)
    markup.add(btn9)
    return markup

# --- КОМАНДЫ ---
@bot.message_handler(commands=['start', 'help'])
@admin_only
def start_message(message):
    text = (
        "Здарова, босс! 🤖 Я твой продвинутый NFT-ассистент.\n"
        "Я подключен к блокчейну, слежу за ценами и готов к сделкам.\n\n"
        "Выбирай действие ниже:"
    )
    bot.send_message(message.chat.id, text, reply_markup=main_menu())

# Обработка текстовых команд (например, "цена plushpepe")
@bot.message_handler(func=lambda message: message.text and 'цена' in message.text.lower())
@admin_only
def text_check_price(message):
    text = message.text.lower().replace('цена', '').strip()
    if not text:
        bot.reply_to(message, "Босс, напиши название подарка, например: 'цена plushpepe'")
        return
    
    msg = bot.reply_to(message, f"Секунду, сканирую рынок на {text}... ⏳")
    try:
        price = tgp.get_floor(text)
        # Ссылка на GetGems для проверки
        url = f"https://getgems.io/collection/{text}"
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("🛒 Открыть в GetGems", url=url))
        markup.add(InlineKeyboardButton("🔔 Следить за ценой", callback_data=f"watch_{text}"))
        bot.edit_message_text(f"📦 **{text}**\n💰 Актуальная цена: **{price} GRAM**", message.chat.id, msg.message_id, parse_mode="Markdown", reply_markup=markup)
    except Exception:
        bot.edit_message_text(f"Босс, я не нашел '{text}'. Возможно, название написано с ошибкой или этого подарка нет на маркете.", message.chat.id, msg.message_id)

# --- ОБРАБОТКА КНОПОК (CALLBACK) ---
@bot.callback_query_handler(func=lambda call: True)
def handle_query(call):
    bot.answer_callback_query(call.id)
    
    if call.data == "check_price":
        msg = bot.send_message(call.message.chat.id, "Скинь мне название подарка на английском (например: plushpepe):")
        bot.register_next_step_handler(msg, process_price_check)
        
    elif call.data == "my_alerts":
        show_alerts(call.message)
        
    elif call.data == "my_purchases":
        show_purchases(call.message)
        
    elif call.data == "wallet_info":
        msg = bot.send_message(call.message.chat.id, "Подключаюсь к блокчейну TON... ⏳")
        asyncio.run_coroutine_threadsafe(send_balance(msg, call.message.chat.id), loop)
        
    elif call.data == "buy_gift":
        msg = bot.send_message(call.message.chat.id, "🛒 Босс, скинь мне ссылку на лот в GetGems или адрес NFT, который хочешь купить:")
        bot.register_next_step_handler(msg, process_buy)
        
    elif call.data == "sell_gift":
        msg = bot.send_message(call.message.chat.id, "💸 Босс, скинь адрес твоего NFT, который хочешь выставить на продажу:")
        bot.register_next_step_handler(msg, process_sell)

    elif call.data == "random_gift":
        gifts = ["plushpepe", "durovscap", "lolpop", "heart", "bear", "rocket", "santa", "bouquet"]
        gift = random.choice(gifts)
        try:
            price = tgp.get_floor(gift)
            url = f"https://getgems.io/collection/{gift}"
            markup = InlineKeyboardMarkup()
            markup.add(InlineKeyboardButton("🛒 Посмотреть в GetGems", url=url))
            bot.send_message(call.message.chat.id, f"🎲 Рулетка нашептала: **{gift}**\n💰 Цена: **{price} GRAM**", parse_mode="Markdown", reply_markup=markup)
        except:
            bot.send_message(call.message.chat.id, f"🎲 Рулетка нашептала: {gift}.\nНо цену я найти не смог.", reply_markup=main_menu())
            
    elif call.data == "settings":
        bot.send_message(call.message.chat.id, "⚙️ Настройки в разработке. Скоро здесь можно будет настроить авто-покупку и интервалы проверки!", reply_markup=main_menu())

    elif call.data == "help":
        text = (
            "📖 **Шпаргалка для босса:**\n\n"
            "1. **Узнать цену** — смотрю floor price на маркете.\n"
            "2. **Уведомления** — если цена упадет ниже твоей, я пришлю сигнал.\n"
            "3. **Кошелек** — показываю баланс TON на привязанном кошельке.\n"
            "4. **Купить/Продать** — готовлюсь к сделкам на GetGems.\n\n"
            "Можешь просто писать мне: `цена plushpepe` и я сразу отвечу."
        )
        bot.send_message(call.message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ И СДЕЛКИ ---
async def send_balance(msg_obj, chat_id):
    text = await get_wallet_balance()
    bot.edit_message_text(text, chat_id, msg_obj.message_id, parse_mode="Markdown", reply_markup=main_menu())

def process_price_check(message):
    gift = message.text.strip().lower()
    msg = bot.reply_to(message, f"Проверяю {gift}... ⏳")
    try:
        price = tgp.get_floor(gift)
        url = f"https://getgems.io/collection/{gift}"
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("🛒 Открыть в GetGems", url=url))
        markup.add(InlineKeyboardButton("🔔 Следить за ценой", callback_data=f"watch_{gift}"))
        bot.edit_message_text(f"📦 {gift}\n💰 Цена: {price} GRAM", message.chat.id, msg.message_id, reply_markup=markup)
    except Exception:
        bot.edit_message_text(f"Не нашел {gift}. Проверь название.", message.chat.id, msg.message_id)

def process_buy(message):
    nft_link = message.text.strip()
    bot.send_message(message.chat.id, f"🤖 Принял адрес: `{nft_link}`\n\nБосс, чтобы я мог купить это автоматически, мне нужно подключить API маркетплейса и подписать транзакцию. Сейчас я сохраняю этот лот в базу, и мы настроим покупку в следующем обновлении!", parse_mode="Markdown", reply_markup=main_menu())

def process_sell(message):
    nft_link = message.text.strip()
    bot.send_message(message.chat.id, f"💸 Принял адрес твоего NFT: `{nft_link}`\n\nДля выставления на продажу мне нужно сформировать смарт-контракт и оплатить газ. Эта функция появится в следующем обновлении!", parse_mode="Markdown", reply_markup=main_menu())

@bot.callback_query_handler(func=lambda call: call.data.startswith('watch_'))
def ask_target_price(call):
    bot.answer_callback_query(call.id)
    gift = call.data.split('_')[1]
    msg = bot.send_message(call.message.chat.id, f"Босс, ниже какой цены в GRAM мне подать сигнал по {gift}?")
    bot.register_next_step_handler(msg, save_alert, gift)

def save_alert(message, gift):
    try:
        target = float(message.text.strip())
        conn = sqlite3.connect('nft_bot.db')
        c = conn.cursor()
        c.execute("INSERT INTO watchlist (user_id, gift_name, target_price) VALUES (?, ?, ?)", (message.chat.id, gift, target))
        conn.commit()
        conn.close()
        bot.reply_to(message, f"✅ Принял! Если {gift} упадет ниже {target} GRAM, я сразу напишу.", reply_markup=main_menu())
    except ValueError:
        bot.reply_to(message, "❌ Ошибка. Введи только число (например, 8500).", reply_markup=main_menu())

def show_alerts(message):
    conn = sqlite3.connect('nft_bot.db')
    c = conn.cursor()
    c.execute("SELECT gift_name, target_price FROM watchlist WHERE user_id=?", (message.chat.id,))
    items = c.fetchall()
    conn.close()
    
    if not items:
        bot.send_message(message.chat.id, "Список уведомлений пуст. Добавь что-нибудь через кнопку 'Узнать цену'!", reply_markup=main_menu())
        return
        
    text = "🔔 **Твои цели:**\n"
    for item in items:
        text += f"• {item[0]}: ниже {item[1]} GRAM\n"
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())

def show_purchases(message):
    conn = sqlite3.connect('nft_bot.db')
    c = conn.cursor()
    c.execute("SELECT gift_name, price, buy_date FROM purchases WHERE user_id=?", (message.chat.id,))
    items = c.fetchall()
    conn.close()
    
    if not items:
        bot.send_message(message.chat.id, "История покупок пуста. Мы еще ничего не покупали.", reply_markup=main_menu())
        return
        
    text = "🛒 **Твои покупки:**\n"
    for item in items:
        text += f"• {item[0]}: {item[1]} GRAM ({item[2]})\n"
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())

# --- ФОНОВЫЙ МОНИТОРИНГ ---
def background_monitor():
    while True:
        time.sleep(600)
        try:
            conn = sqlite3.connect('nft_bot.db')
            c = conn.cursor()
            c.execute("SELECT user_id, gift_name, target_price FROM watchlist")
            items = c.fetchall()
            conn.close()
            
            for user_id, gift, target in items:
                try:
                    current_price = tgp.get_floor(gift)
                    if current_price and current_price <= target:
                        bot.send_message(user_id, f"🚨 **БОСС, СИГНАЛ!**\n\nПодарок {gift} упал до {current_price} GRAM!\nТвоя цель была {target} GRAM.", parse_mode="Markdown")
                except:
                    pass
        except Exception as e:
            print(f"Monitor error: {e}")

# --- ЗАПУСК ---
def run_bot():
    bot.infinity_polling()

@app.route('/')
def health():
    return "Bot is running", 200

if __name__ == '__main__':
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    threading.Thread(target=run_bot, daemon=True).start()
    threading.Thread(target=background_monitor, daemon=True).start()
    
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
