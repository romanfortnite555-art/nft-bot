import os
import threading
import telebot
import sqlite3
import time
import random
import telegram_gifts_price as tgp
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from flask import Flask

# --- НАСТРОЙКИ ---
TOKEN = '9096623756:AAEdoOLtYMt-pgoVT8a4x2OAOAhF5_rFyBQ'
bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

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
    btn2 = InlineKeyboardButton("🔔 Мои уведомления", callback_data="my_alerts")
    btn3 = InlineKeyboardButton("🛒 История покупок", callback_data="my_purchases")
    btn4 = InlineKeyboardButton("🎲 Случайный подарок", callback_data="random_gift")
    btn5 = InlineKeyboardButton("❓ Помощь", callback_data="help")
    markup.add(btn1, btn2, btn3, btn4)
    markup.add(btn5)
    return markup

# --- КОМАНДЫ И ТЕКСТ ---
@bot.message_handler(commands=['start', 'help'])
@bot.message_handler(func=lambda message: message.text and any(word in message.text.lower() for word in ['привет', 'помощь', 'меню']))
def start_message(message):
    text = "Привет! Я твой NFT-помощник. 🤖\nВыбери действие на кнопках ниже или просто напиши, что хочешь сделать."
    bot.send_message(message.chat.id, text, reply_markup=main_menu())

@bot.message_handler(func=lambda message: message.text and 'цена' in message.text.lower())
def text_check_price(message):
    text = message.text.lower().replace('цена', '').strip()
    if not text:
        bot.reply_to(message, "Напиши название подарка, например: 'цена plushpepe'")
        return
    
    msg = bot.reply_to(message, f"Ищу цену для {text}...")
    try:
        floor_price = tgp.get_floor(text)
        bot.edit_message_text(f"Подарок: {text}\nЦена: {floor_price} GRAM", message.chat.id, msg.message_id)
    except Exception as e:
        bot.edit_message_text(f"Не удалось найти цену для '{text}'. Проверь название.", message.chat.id, msg.message_id)

# --- ОБРАБОТКА КНОПОК (CALLBACK) ---
@bot.callback_query_handler(func=lambda call: True)
def handle_query(call):
    bot.answer_callback_query(call.id)
    
    if call.data == "check_price":
        msg = bot.send_message(call.message.chat.id, "Напиши название подарка (на английском, например: plushpepe, durovscap):")
        bot.register_next_step_handler(msg, process_price_check)
        
    elif call.data == "my_alerts":
        show_alerts(call.message)
        
    elif call.data == "my_purchases":
        show_purchases(call.message)
        
    elif call.data == "random_gift":
        gifts = ["plushpepe", "durovscap", "lolpop", "heart", "bear", "rocket"]
        gift = random.choice(gifts)
        try:
            floor_price = tgp.get_floor(gift)
            bot.send_message(call.message.chat.id, f"🎲 Случайный подарок: {gift}\nЦена: {floor_price} GRAM", reply_markup=main_menu())
        except:
            bot.send_message(call.message.chat.id, f"🎲 Случайный подарок: {gift}. Цену узнать не удалось.", reply_markup=main_menu())
            
    elif call.data == "help":
        text = "📖 Инструкция:\n1. 'Узнать цену' - посмотреть стоимость подарка.\n2. 'Мои уведомления' - список подарков, за которыми я слежу.\n3. 'История покупок' - твой журнал.\n\nТакже ты можешь писать мне: 'цена plushpepe', чтобы быстро узнать цену."
        bot.send_message(call.message.chat.id, text, reply_markup=main_menu())

def process_price_check(message):
    gift = message.text.strip().lower()
    msg = bot.reply_to(message, f"Загружаю данные для {gift}...")
    try:
        floor_price = tgp.get_floor(gift)
        text = f"📦 Подарок: {gift}\n💰 Цена: {floor_price} GRAM\n\nДобавить в отслеживание?"
        markup = InlineKeyboardMarkup()
        btn = InlineKeyboardButton("🔔 Добавить в отслеживание", callback_data=f"watch_{gift}")
        markup.add(btn)
        bot.edit_message_text(text, message.chat.id, msg.message_id, reply_markup=markup)
    except Exception as e:
        bot.edit_message_text(f"Ошибка: не удалось найти {gift}.", message.chat.id, msg.message_id)

@bot.callback_query_handler(func=lambda call: call.data.startswith('watch_'))
def ask_target_price(call):
    bot.answer_callback_query(call.id)
    gift = call.data.split('_')[1]
    msg = bot.send_message(call.message.chat.id, f"Напиши цену в GRAM, ниже которой я должен сообщить о падении (только цифры):")
    bot.register_next_step_handler(msg, save_alert, gift)

def save_alert(message, gift):
    try:
        target = float(message.text.strip())
        conn = sqlite3.connect('nft_bot.db')
        c = conn.cursor()
        c.execute("INSERT INTO watchlist (user_id, gift_name, target_price) VALUES (?, ?, ?)", (message.chat.id, gift, target))
        conn.commit()
        conn.close()
        bot.reply_to(message, f"✅ Готово! Я сообщу, если {gift} упадет ниже {target} GRAM.", reply_markup=main_menu())
    except ValueError:
        bot.reply_to(message, "❌ Ошибка. Введи только число (например, 8500).", reply_markup=main_menu())

def show_alerts(message):
    conn = sqlite3.connect('nft_bot.db')
    c = conn.cursor()
    c.execute("SELECT gift_name, target_price FROM watchlist WHERE user_id=?", (message.chat.id,))
    items = c.fetchall()
    conn.close()
    
    if not items:
        bot.send_message(message.chat.id, "У тебя пока нет активных уведомлений.", reply_markup=main_menu())
        return
        
    text = "🔔 Твои уведомления:\n"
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
        bot.send_message(message.chat.id, "История покупок пуста. (Пока мы не настроили авто-покупку, она будет пустой).", reply_markup=main_menu())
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
                        bot.send_message(user_id, f"🚨 ВНИМАНИЕ!\nПодарок {gift} упал до {current_price} GRAM!\nТвоя цель была {target} GRAM.")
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
