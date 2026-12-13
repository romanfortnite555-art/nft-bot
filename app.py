import os
import threading
import telebot
import sqlite3
import time
import random
import telegram_gifts_price as tgp
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, Message
from flask import Flask

# --- НАСТРОЙКИ ---
TOKEN = '9096623756:AAEdoOLtYMt-pgoVT8a4x2OAOAhF5_rFyBQ'
ADMIN_ID = 7327524782  # Твой ID

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

# --- ФИЛЬТР ДОСТУПА (ТОЛЬКО ДЛЯ ТЕБЯ) ---
def admin_only(func):
    def wrapper(message: Message):
        if message.from_user.id != ADMIN_ID:
            bot.reply_to(message, "⛔ Доступ запрещен. Этот бот только для моего создателя!")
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

# --- КЛАВИАТУРЫ ---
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

# --- КОМАНДЫ И ТЕКСТ ---
@bot.message_handler(commands=['start', 'help'])
@admin_only
def start_message(message):
    text = (
        "Здарова, босс! 🤖 Я твой личный NFT-ассистент.\n"
        "Я умею следить за ценами, вести историю и готов к будущим сделкам.\n\n"
        "Жми кнопки ниже или просто напиши, что хочешь сделать."
    )
    bot.send_message(message.chat.id, text, reply_markup=main_menu())

# Обработка текстовых команд (например, "цена plushpepe")
@bot.message_handler(func=lambda message: message.text and 'цена' in message.text.lower())
@admin_only
def text_check_price(message):
    text = message.text.lower().replace('цена', '').strip()
    if not text:
        bot.reply_to(message, "Напиши название подарка, например: 'цена plushpepe'")
        return
    
    msg = bot.reply_to(message, f"Секунду, ищу цену для {text}...")
    try:
        floor_price = tgp.get_floor(text)
        bot.edit_message_text(f"📦 Подарок: {text}\n💰 Цена: {floor_price} GRAM", message.chat.id, msg.message_id)
    except Exception:
        bot.edit_message_text(f"Босс, я не нашел '{text}'. Возможно, название написано с ошибкой или этого подарка нет на маркете.", message.chat.id, msg.message_id)

# --- ОБРАБОТКА КНОПОК (CALLBACK) ---
@bot.callback_query_handler(func=lambda call: True)
def handle_query(call):
    bot.answer_callback_query(call.id)
    
    if call.data == "check_price":
        msg = bot.send_message(call.message.chat.id, "Скинь мне название подарка на английском (например: plushpepe, durovscap):")
        bot.register_next_step_handler(msg, process_price_check)
        
    elif call.data == "my_alerts":
        show_alerts(call.message)
        
    elif call.data == "my_purchases":
        show_purchases(call.message)
        
    elif call.data == "random_gift":
        gifts = ["plushpepe", "durovscap", "lolpop", "heart", "bear", "rocket", "santa", "bouquet"]
        gift = random.choice(gifts)
        try:
            floor_price = tgp.get_floor(gift)
            bot.send_message(call.message.chat.id, f"🎲 Рулетка нашептала: {gift}\n💰 Цена на рынке: {floor_price} GRAM", reply_markup=main_menu())
        except:
            bot.send_message(call.message.chat.id, f"🎲 Рулетка нашептала: {gift}.\nНо цену я найти не смог.", reply_markup=main_menu())
            
    elif call.data == "wallet_info":
        bot.send_message(call.message.chat.id, "💼 Проверка кошелька находится в разработке.\nМы подключим TON-кошелек в следующем обновлении!", reply_markup=main_menu())
        
    elif call.data == "buy_gift":
        bot.send_message(call.message.chat.id, "🛒 Функция автопокупки готовится. Нам нужно привязать твой TON-кошелек и настроить смарт-контракт для GetGems.", reply_markup=main_menu())
        
    elif call.data == "sell_gift":
        bot.send_message(call.message.chat.id, "💸 Выставление на продажу в разработке. Скоро я смогу сам выставлять твои NFT на маркетплейс.", reply_markup=main_menu())

    elif call.data == "help":
        text = (
            "📖 Шпаргалка:\n"
            "1. Узнать цену — смотрю floor price.\n"
            "2. Уведомления — смотрю, за чем ты следишь.\n"
            "3. История — твои прошлые покупки.\n"
            "4. Кошелек/Купить/Продать — скоро подключим реальный блокчейн.\n\n"
            "Можешь просто писать мне: 'цена plushpepe'."
        )
        bot.send_message(call.message.chat.id, text, reply_markup=main_menu())

def process_price_check(message):
    gift = message.text.strip().lower()
    msg = bot.reply_to(message, f"Проверяю {gift}...")
    try:
        floor_price = tgp.get_floor(gift)
        text = f"📦 Подарок: {gift}\n💰 Цена: {floor_price} GRAM\n\nБудем следить за ним?"
        markup = InlineKeyboardMarkup()
        btn = InlineKeyboardButton("🔔 Добавить в уведомления", callback_data=f"watch_{gift}")
        markup.add(btn)
        bot.edit_message_text(text, message.chat.id, msg.message_id, reply_markup=markup)
    except Exception:
        bot.edit_message_text(f"Не нашел {gift}. Проверь название (всегда на английском).", message.chat.id, msg.message_id)

@bot.callback_query_handler(func=lambda call: call.data.startswith('watch_'))
def ask_target_price(call):
    bot.answer_callback_query(call.id)
    gift = call.data.split('_')[1]
    msg = bot.send_message(call.message.chat.id, f"Напиши цену в GRAM, ниже которой я должен подать сигнал (только цифры):")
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
        bot.send_message(message.chat.id, "Список уведомлений пуст. Добавь что-нибудь!", reply_markup=main_menu())
        return
        
    text = "🔔 Твои цели:\n"
    for item in items:
        text += f"- {item[0]}: ниже {item[1]} GRAM\n"
    bot.send_message(message.chat.id, text, reply_markup=main_menu())

def show_purchases(message):
    conn = sqlite3.connect('nft_bot.db')
    c = conn.cursor()
    c.execute("SELECT gift_name, price, buy_date FROM purchases WHERE user_id=?", (message.chat.id,))
    items = c.fetchall()
    conn.close()
    
    if not items:
        bot.send_message(message.chat.id, "История покупок пуста. Мы еще ничего не покупали.", reply_markup=main_menu())
        return
        
    text = "🛒 Твои покупки:\n"
    for item in items:
        text += f"- {item[0]}: {item[1]} GRAM ({item[2]})\n"
    bot.send_message(message.chat.id, text, reply_markup=main_menu())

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
                        bot.send_message(user_id, f"🚨 БОСС, СИГНАЛ!\nПодарок {gift} упал до {current_price} GRAM!\nТвоя цель была {target} GRAM.")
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
    init_db()
    threading.Thread(target=run_bot, daemon=True).start()
    threading.Thread(target=background_monitor, daemon=True).start()
    
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
