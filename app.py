import os
import threading
import telebot
import sqlite3
import time
import random
import telegram_gifts_price as tgp
import asyncio
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, Message
from flask import Flask

# --- БИБЛИОТЕКИ ДЛЯ TON ---
from tonutils.client import TonapiClient
from tonutils.wallet import WalletV4R2

# --- НАСТРОЙКИ ---
TOKEN = '9096623756:AAEdoOLtYMt-pgoVT8a4x2OAOAhF5_rFyBQ'
ADMIN_ID = 7327524782
WALLET_SEED = os.environ.get('WALLET_SEED', '') 

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

def admin_only(func):
    def wrapper(message: Message):
        if message.from_user.id != ADMIN_ID:
            bot.reply_to(message, "⛔ Доступ запрещен.")
            return
        return func(message)
    return wrapper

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

async def get_wallet_balance():
    if not WALLET_SEED:
        return "❌ Ошибка: Сид-фраза не найдена в настройках. Добавь WALLET_SEED в Render."
    try:
        client = TonapiClient(api_key="", is_testnet=False) 
        wallet, _, _, _ = WalletV4R2.from_mnemonic(client, WALLET_SEED)
        balance_nano = await wallet.get_balance()
        balance_ton = balance_nano / 1_000_000_000
        return f"💼 Твой бот-кошелек: `{wallet.address.to_str()}`\n\n💰 Баланс: **{balance_ton:.2f} TON**"
    except Exception as e:
        return f"❌ Ошибка при проверке баланса: {e}"

def main_menu():
    markup = InlineKeyboardMarkup(row_width=2)
    btn1 = InlineKeyboardButton("📊 Узнать цену", callback_data="check_price")
    btn2 = InlineKeyboardButton("🔔 Уведомления", callback_data="my_alerts")
    btn3 = InlineKeyboardButton("🛒 История покупок", callback_data="my_purchases")
    btn4 = InlineKeyboardButton("🎲 Рандомный подарок", callback_data="random_gift")
    btn5 = InlineKeyboardButton("💼 Мой кошелек", callback_data="wallet_info")
    btn6 = InlineKeyboardButton("🤖 Купить подарок", callback_data="buy_gift")
    btn7 = InlineKeyboardButton("💸 Продать подарок", callback_data="sell_gift")
    btn8 = InlineKeyboardButton("❓ Инструкция", callback_data="help")
    markup.add(btn1, btn2, btn3, btn4)
    markup.add(btn5, btn6, btn7)
    markup.add(btn8)
    return markup

@bot.message_handler(commands=['start', 'help'])
@admin_only
def start_message(message):
    text = (
        "Здарова, босс! 🤖 Я твой личный NFT-ассистент.\n"
        "Кошелек подключен. Готов к работе."
    )
    bot.send_message(message.chat.id, text, reply_markup=main_menu())

@bot.callback_query_handler(func=lambda call: True)
def handle_query(call):
    bot.answer_callback_query(call.id)
    
    if call.data == "check_price":
        msg = bot.send_message(call.message.chat.id, "Скинь название подарка на английском:")
        bot.register_next_step_handler(msg, process_price_check)
        
    elif call.data == "my_alerts":
        show_alerts(call.message)
        
    elif call.data == "my_purchases":
        show_purchases(call.message)
        
    elif call.data == "random_gift":
        gift = random.choice(["plushpepe", "durovscap", "lolpop", "heart"])
        try:
            price = tgp.get_floor(gift)
            bot.send_message(call.message.chat.id, f"🎲 Рулетка: {gift}\n💰 Цена: {price} GRAM", reply_markup=main_menu())
        except:
            bot.send_message(call.message.chat.id, f"🎲 Рулетка: {gift}. Цену найти не смог.", reply_markup=main_menu())
            
    elif call.data == "wallet_info":
        msg = bot.send_message(call.message.chat.id, "Смотрю баланс в блокчейне... ⏳")
        asyncio.run_coroutine_threadsafe(send_balance(msg, call.message.chat.id), loop)
        
    elif call.data == "buy_gift":
        bot.send_message(call.message.chat.id, "🛒 Бот готов покупать. Но для этого мне нужен адрес NFT и цена. В следующем шаге мы настроим парсинг.", reply_markup=main_menu())
        
    elif call.data == "sell_gift":
        bot.send_message(call.message.chat.id, "💸 Для продажи мне нужен адрес твоего NFT. Выставление лотов на GetGems — следующий шаг.", reply_markup=main_menu())

    elif call.data == "help":
        bot.send_message(call.message.chat.id, "Бот умеет проверять цены и знает твой кошелек.", reply_markup=main_menu())

async def send_balance(msg_obj, chat_id):
    text = await get_wallet_balance()
    bot.edit_message_text(text, chat_id, msg_obj.message_id, parse_mode="Markdown", reply_markup=main_menu())

def process_price_check(message):
    gift = message.text.strip().lower()
    msg = bot.reply_to(message, f"Проверяю {gift}...")
    try:
        price = tgp.get_floor(gift)
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("🔔 Следить за ценой", callback_data=f"watch_{gift}"))
        bot.edit_message_text(f"📦 {gift}\n💰 Цена: {price} GRAM", message.chat.id, msg.message_id, reply_markup=markup)
    except Exception:
        bot.edit_message_text(f"Не нашел {gift}.", message.chat.id, msg.message_id)

@bot.callback_query_handler(func=lambda call: call.data.startswith('watch_'))
def ask_target_price(call):
    bot.answer_callback_query(call.id)
    gift = call.data.split('_')[1]
    msg = bot.send_message(call.message.chat.id, f"Ниже какой цены подать сигнал?")
    bot.register_next_step_handler(msg, save_alert, gift)

def save_alert(message, gift):
    try:
        target = float(message.text.strip())
        conn = sqlite3.connect('nft_bot.db')
        c = conn.cursor()
        c.execute("INSERT INTO watchlist (user_id, gift_name, target_price) VALUES (?, ?, ?)", (message.chat.id, gift, target))
        conn.commit()
        conn.close()
        bot.reply_to(message, f"✅ Сообщу, если {gift} упадет ниже {target} GRAM.", reply_markup=main_menu())
    except:
        bot.reply_to(message, "❌ Ошибка. Введи число.", reply_markup=main_menu())

def show_alerts(message):
    conn = sqlite3.connect('nft_bot.db')
    c = conn.cursor()
    c.execute("SELECT gift_name, target_price FROM watchlist WHERE user_id=?", (message.chat.id,))
    items = c.fetchall()
    conn.close()
    text = "🔔 Твои цели:\n" + "".join([f"- {i[0]}: ниже {i[1]} GRAM\n" for i in items]) if items else "Пусто."
    bot.send_message(message.chat.id, text, reply_markup=main_menu())

def show_purchases(message):
    bot.send_message(message.chat.id, "История покупок пуста.", reply_markup=main_menu())

def background_monitor():
    while True:
        time.sleep(600)
        try:
            conn = sqlite3.connect('nft_bot.db')
            c = conn.cursor()
            c.execute("SELECT user_id, gift_name, target_price FROM watchlist")
            items = c.fetchall()
            conn.close()
            for uid, gift, target in items:
                try:
                    price = tgp.get_floor(gift)
                    if price and price <= target:
                        bot.send_message(uid, f"🚨 {gift} упал до {price} GRAM!")
                except: pass
        except: pass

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
