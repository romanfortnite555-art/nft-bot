import os
import threading
import telebot
import telegram_gifts_price as tgp
from flask import Flask

TOKEN = os.environ.get('9096623756:AAEdoOLtYMt-pgoVT8a4x2OAOAhF5_rFyBQ')
bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

@bot.message_handler(commands=['start'])
def start_message(message):
    bot.send_message(message.chat.id, "Привет! Отправь /price, чтобы узнать цену.")

@bot.message_handler(commands=['price'])
def check_price(message):
    bot.send_message(message.chat.id, "Проверяю цену...")
    try:
        floor_price = tgp.get_floor("plushpepe")
        bot.send_message(message.chat.id, "Подарок: plushpepe\nЦена: " + str(floor_price) + " GRAM")
    except Exception as e:
        bot.send_message(message.chat.id, "Ошибка: " + str(e))

def run_bot():
    bot.infinity_polling()

@app.route('/')
def health():
    return "Bot is running", 200

if __name__ == '__main__':
    threading.Thread(target=run_bot).start()
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
