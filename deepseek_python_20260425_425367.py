import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import sqlite3
import time
import os
import sys
import json
from datetime import datetime

TOKEN = "8032107570:AAHNjjbH37w9aYDSeBNfSa7YFLlkiEdjRCk"
OWNER_ID = 8580974325

bot = telebot.TeleBot(TOKEN)

# БД для каналов и статистики
conn = sqlite3.connect('channels.db', check_same_thread=False)
cursor = conn.cursor()
cursor.execute('''
CREATE TABLE IF NOT EXISTS channels (
    channel_id TEXT PRIMARY KEY,
    channel_title TEXT,
    channel_username TEXT,
    invite_link TEXT,
    added_date INTEGER
)
''')
cursor.execute('''
CREATE TABLE IF NOT EXISTS stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT,
    first_name TEXT,
    last_name TEXT,
    action TEXT,
    timestamp INTEGER
)
''')
cursor.execute('''
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    last_name TEXT,
    first_seen INTEGER,
    last_seen INTEGER
)
''')
conn.commit()

# ---------- РАБОТА СО СТАТИСТИКОЙ ----------
def add_stats(user_id, username, first_name, last_name, action):
    try:
        cursor.execute(
            "INSERT INTO stats (user_id, username, first_name, last_name, action, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, username, first_name, last_name, action, int(time.time()))
        )
        conn.commit()
    except:
        pass

def update_user(user_id, username, first_name, last_name):
    try:
        cursor.execute(
            "INSERT OR REPLACE INTO users (user_id, username, first_name, last_name, first_seen, last_seen) VALUES (?, ?, ?, ?, COALESCE((SELECT first_seen FROM users WHERE user_id=?), ?), ?)",
            (user_id, username, first_name, last_name, user_id, int(time.time()), int(time.time()))
        )
        conn.commit()
    except:
        pass

def get_stats():
    total_users = cursor.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    total_checks = cursor.execute("SELECT COUNT(*) FROM stats WHERE action='check_subscription'").fetchone()[0]
    total_access = cursor.execute("SELECT COUNT(*) FROM stats WHERE action='access_granted'").fetchone()[0]
    total_denied = cursor.execute("SELECT COUNT(*) FROM stats WHERE action='access_denied'").fetchone()[0]
    today = int(time.time()) - 86400
    today_users = cursor.execute("SELECT COUNT(*) FROM users WHERE last_seen > ?", (today,)).fetchone()[0]
    return {
        'total_users': total_users,
        'total_checks': total_checks,
        'total_access': total_access,
        'total_denied': total_denied,
        'today_users': today_users
    }

# ---------- РАБОТА С КАНАЛАМИ ----------
def add_channel_auto(channel_id, title, username, invite_link=None):
    try:
        cursor.execute(
            "INSERT OR REPLACE INTO channels (channel_id, channel_title, channel_username, invite_link, added_date) VALUES (?, ?, ?, ?, ?)",
            (str(channel_id), title, username, invite_link, int(time.time()))
        )
        conn.commit()
        return True
    except:
        return False

def update_channel_link(channel_id, invite_link):
    try:
        cursor.execute("UPDATE channels SET invite_link = ? WHERE channel_id = ?", (invite_link, str(channel_id)))
        conn.commit()
        return True
    except:
        return False

def remove_channel(channel_id):
    cursor.execute("DELETE FROM channels WHERE channel_id = ?", (str(channel_id),))
    conn.commit()
    return cursor.rowcount > 0

def get_all_channels():
    cursor.execute("SELECT channel_id, channel_title, channel_username, invite_link FROM channels")
    return cursor.fetchall()

def get_channel_by_id(channel_id):
    cursor.execute("SELECT channel_id, channel_title, channel_username, invite_link FROM channels WHERE channel_id = ?", (str(channel_id),))
    return cursor.fetchone()

# ---------- ПРОВЕРКА ПОДПИСОК ----------
def check_user_subscriptions(user_id):
    channels = get_all_channels()
    not_subscribed = []
    
    for ch_id, title, username, invite_link in channels:
        try:
            member = bot.get_chat_member(ch_id, user_id)
            if member.status not in ['member', 'administrator', 'creator']:
                not_subscribed.append((ch_id, title, username, invite_link))
                add_stats(user_id, None, None, None, 'access_denied')
        except:
            not_subscribed.append((ch_id, title, username, invite_link))
            add_stats(user_id, None, None, None, 'access_denied')
    
    if not not_subscribed:
        add_stats(user_id, None, None, None, 'access_granted')
    
    return not_subscribed

def get_subscribe_keyboard(not_subscribed_channels):
    markup = InlineKeyboardMarkup(row_width=1)
    
    for ch_id, title, username, invite_link in not_subscribed_channels:
        if invite_link:
            link = invite_link
            button_text = f"📢 ПОДПИСАТЬСЯ: {title or 'Канал'}"
        elif username:
            link = f"https://t.me/{username}"
            button_text = f"📢 ПОДПИСАТЬСЯ: {title or username}"
        else:
            link = None
            button_text = f"❌ {title or 'Канал'} (нет ссылки)"
        
        if link:
            markup.add(InlineKeyboardButton(button_text, url=link))
    
    markup.add(InlineKeyboardButton("✅ ПРОВЕРИТЬ ПОДПИСКУ", callback_data="check_subs"))
    return markup

# ---------- КОМАНДА /START ДЛЯ ВСЕХ ПОЛЬЗОВАТЕЛЕЙ ----------
@bot.message_handler(commands=['start'])
def start_command(message):
    user_id = message.from_user.id
    username = message.from_user.username
    first_name = message.from_user.first_name
    last_name = message.from_user.last_name
    
    update_user(user_id, username, first_name, last_name)
    add_stats(user_id, username, first_name, last_name, 'start_command')
    
    if user_id == OWNER_ID:
        markup = InlineKeyboardMarkup(row_width=1)
        markup.add(InlineKeyboardButton("📢 РАССЫЛКА ВО ВСЕ", callback_data="start_broadcast"))
        markup.add(InlineKeyboardButton("📤 ОТПРАВИТЬ В ОТДЕЛЬНЫЙ КАНАЛ", callback_data="send_to_single_channel"))
        markup.add(InlineKeyboardButton("📊 СТАТИСТИКА", callback_data="show_stats"))
        markup.add(InlineKeyboardButton("🔄 ПЕРЕЗАГРУЗИТЬ БОТА", callback_data="restart_bot"))
        markup.add(InlineKeyboardButton("🔗 ДОБАВИТЬ ССЫЛКУ", callback_data="add_channel_link"))
        markup.add(InlineKeyboardButton("❌ УДАЛИТЬ КАНАЛ", callback_data="show_remove_channels"))
        markup.add(InlineKeyboardButton("📋 СПИСОК КАНАЛОВ", callback_data="list_channels"))
        bot.reply_to(message, "🔧 **АДМИН ПАНЕЛЬ SWILL**\n\nУправление ботом:", parse_mode="Markdown", reply_markup=markup)
        return
    
    not_subscribed = check_user_subscriptions(user_id)
    
    if not_subscribed:
        markup = get_subscribe_keyboard(not_subscribed)
        text = "🚫 **ДОСТУП ЗАПРЕЩЁН**\n\n📌 **Чтобы использовать бота, подпишитесь на эти каналы:**\n\n"
        for ch_id, title, username_ch, invite_link in not_subscribed:
            text += f"🔹 **{title or 'Канал'}**\n"
            if username_ch:
                text += f"   👤 @{username_ch}\n"
            text += "\n"
        text += "✅ **После подписки нажмите кнопку «ПРОВЕРИТЬ ПОДПИСКУ»**"
        bot.send_message(user_id, text, parse_mode="Markdown", reply_markup=markup)
    else:
        bot.send_message(user_id, "✅ **ДОСТУП ОТКРЫТ**\n\nВы подписаны на все обязательные каналы!\nБот готов к работе.", parse_mode="Markdown")

# ---------- ЛЮБЫЕ ДРУГИЕ СООБЩЕНИЯ ----------
@bot.message_handler(func=lambda message: message.from_user.id != OWNER_ID and not message.text.startswith('/start'))
def handle_other_messages(message):
    user_id = message.from_user.id
    not_subscribed = check_user_subscriptions(user_id)
    
    if not_subscribed:
        markup = get_subscribe_keyboard(not_subscribed)
        text = "🚫 **ДОСТУП ЗАПРЕЩЁН**\n\n📌 **Подпишитесь на каналы:**\n\n"
        for ch_id, title, username_ch, invite_link in not_subscribed:
            text += f"🔹 {title or 'Канал'}\n"
            if username_ch:
                text += f"   👤 @{username_ch}\n"
            text += "\n"
        text += "✅ **После подписки нажмите «ПРОВЕРИТЬ ПОДПИСКУ»**"
        bot.send_message(user_id, text, parse_mode="Markdown", reply_markup=markup)
        return

# ---------- КНОПКА ПРОВЕРКИ ПОДПИСОК ----------
@bot.callback_query_handler(func=lambda call: call.data == "check_subs")
def check_subscriptions_callback(call):
    user_id = call.from_user.id
    
    if user_id == OWNER_ID:
        bot.answer_callback_query(call.id, "👑 Вы владелец, проверка не требуется")
        return
    
    add_stats(user_id, None, None, None, 'check_subscription')
    not_subscribed = check_user_subscriptions(user_id)
    
    if not_subscribed:
        markup = get_subscribe_keyboard(not_subscribed)
        text = "❌ **ВЫ НЕ ПОДПИСАНЫ**\n\n📌 **Осталось подписаться:**\n\n"
        for ch_id, title, username_ch, invite_link in not_subscribed:
            text += f"🔹 **{title or 'Канал'}**\n"
            if username_ch:
                text += f"   👤 @{username_ch}\n"
            text += "\n"
        
        bot.edit_message_text(
            text, 
            call.message.chat.id, 
            call.message.message_id, 
            parse_mode="Markdown", 
            reply_markup=markup
        )
        bot.answer_callback_query(call.id, "❌ Вы не подписаны на все каналы")
    else:
        bot.edit_message_text(
            "✅ **ДОСТУП ОТКРЫТ**\n\nСпасибо за подписки! Теперь вы можете использовать бота.", 
            call.message.chat.id, 
            call.message.message_id, 
            parse_mode="Markdown"
        )
        bot.answer_callback_query(call.id, "✅ Доступ получен!")

# ---------- СТАТИСТИКА ----------
@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID and call.data == "show_stats")
def show_statistics(call):
    stats = get_stats()
    
    text = "📊 **СТАТИСТИКА БОТА**\n\n"
    text += f"👥 **Всего пользователей:** {stats['total_users']}\n"
    text += f"📅 **Активных сегодня:** {stats['today_users']}\n"
    text += f"🔍 **Проверок подписки:** {stats['total_checks']}\n"
    text += f"✅ **Получили доступ:** {stats['total_access']}\n"
    text += f"❌ **Отказано в доступе:** {stats['total_denied']}\n"
    text += f"\n📌 **Каналов в боте:** {len(get_all_channels())}\n"
    text += f"🤖 **Статус:** Работает\n"
    text += f"🕐 **Время:** {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}"
    
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("🔄 ОБНОВИТЬ", callback_data="show_stats"))
    markup.add(InlineKeyboardButton("🔙 НАЗАД", callback_data="back_to_admin"))
    
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=markup)

# ---------- ПЕРЕЗАГРУЗКА БОТА ----------
@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID and call.data == "restart_bot")
def restart_bot_callback(call):
    bot.edit_message_text("🔄 **ПЕРЕЗАГРУЗКА БОТА...**\n\nПодождите несколько секунд.", call.message.chat.id, call.message.message_id, parse_mode="Markdown")
    
    def restart():
        time.sleep(2)
        os.execl(sys.executable, sys.executable, *sys.argv)
    
    threading.Thread(target=restart, daemon=True).start()

# ---------- РАССЫЛКА ВО ВСЕ КАНАЛЫ ----------
@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID and call.data == "start_broadcast")
def ask_broadcast_text(call):
    bot.send_message(OWNER_ID, "✏️ **Введите текст для рассылки ВО ВСЕ каналы:**\n\n(бот отправит молча)")
    bot.register_next_step_handler(call.message, send_broadcast_all)

def send_broadcast_all(message):
    if message.from_user.id != OWNER_ID:
        return
    
    text = message.text
    channels = get_all_channels()
    
    if not channels:
        bot.send_message(OWNER_ID, "❌ Нет каналов")
        return
    
    bot.send_message(OWNER_ID, f"⏳ Отправляю рассылку в {len(channels)} каналов...")
    
    count = 0
    for ch_id, title, username, invite_link in channels:
        try:
            bot.send_message(ch_id, f"📢 {text}")
            count += 1
            time.sleep(0.3)
        except:
            pass
    
    bot.send_message(OWNER_ID, f"✅ Рассылка отправлена в {count} каналов")

# ---------- ОТПРАВКА В ОТДЕЛЬНЫЙ КАНАЛ ----------
@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID and call.data == "send_to_single_channel")
def ask_channel_for_single(call):
    channels = get_all_channels()
    if not channels:
        bot.send_message(OWNER_ID, "❌ Нет добавленных каналов")
        return
    
    markup = InlineKeyboardMarkup(row_width=1)
    for ch_id, title, username, invite_link in channels:
        display = title if title else (f"@{username}" if username else ch_id[:15])
        markup.add(InlineKeyboardButton(f"📤 {display}", callback_data=f"select_channel_{ch_id}"))
    
    markup.add(InlineKeyboardButton("🔙 НАЗАД", callback_data="back_to_admin"))
    bot.send_message(OWNER_ID, "📌 **Выберите канал для отправки сообщения:**", parse_mode="Markdown", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID and call.data.startswith("select_channel_"))
def ask_message_for_single(call):
    ch_id = call.data.replace("select_channel_", "")
    channel_info = get_channel_by_id(ch_id)
    
    if not channel_info:
        bot.answer_callback_query(call.id, "❌ Канал не найден")
        return
    
    channel_title = channel_info[1] or "Выбранный канал"
    
    bot.send_message(OWNER_ID, f"✏️ **Введите текст для отправки в канал:**\n\n📌 {channel_title}\n\n(ID: `{ch_id}`)", parse_mode="Markdown")
    bot.register_next_step_handler(call.message, send_to_single_channel, ch_id, channel_title)

def send_to_single_channel(message, ch_id, channel_title):
    if message.from_user.id != OWNER_ID:
        return
    
    text = message.text
    
    try:
        bot.send_message(ch_id, f"📢 {text}")
        bot.send_message(OWNER_ID, f"✅ **Сообщение отправлено в канал:**\n\n📌 {channel_title}\n\nТекст: {text[:100]}...")
    except Exception as e:
        bot.send_message(OWNER_ID, f"❌ **Ошибка отправки:**\n\n{str(e)}")

# ---------- АДМИН ФУНКЦИИ ----------
@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID and call.data == "back_to_admin")
def back_to_admin(call):
    markup = InlineKeyboardMarkup(row_width=1)
    markup.add(InlineKeyboardButton("📢 РАССЫЛКА ВО ВСЕ", callback_data="start_broadcast"))
    markup.add(InlineKeyboardButton("📤 ОТПРАВИТЬ В ОТДЕЛЬНЫЙ КАНАЛ", callback_data="send_to_single_channel"))
    markup.add(InlineKeyboardButton("📊 СТАТИСТИКА", callback_data="show_stats"))
    markup.add(InlineKeyboardButton("🔄 ПЕРЕЗАГРУЗИТЬ БОТА", callback_data="restart_bot"))
    markup.add(InlineKeyboardButton("🔗 ДОБАВИТЬ ССЫЛКУ", callback_data="add_channel_link"))
    markup.add(InlineKeyboardButton("❌ УДАЛИТЬ КАНАЛ", callback_data="show_remove_channels"))
    markup.add(InlineKeyboardButton("📋 СПИСОК КАНАЛОВ", callback_data="list_channels"))
    bot.edit_message_text("🔧 **АДМИН ПАНЕЛЬ SWILL**\n\nУправление ботом:", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID and call.data == "add_channel_link")
def add_link_step1(call):
    channels = get_all_channels()
    if not channels:
        bot.send_message(OWNER_ID, "❌ Нет добавленных каналов. Сначала добавьте бота в канал администратором.")
        return
    
    markup = InlineKeyboardMarkup(row_width=1)
    for ch_id, title, username, invite_link in channels:
        display = title if title else (f"@{username}" if username else ch_id[:15])
        current_link = invite_link[:30] + "..." if invite_link and len(invite_link) > 30 else (invite_link or "Нет ссылки")
        markup.add(InlineKeyboardButton(f"🔗 {display} ({current_link})", callback_data=f"link_{ch_id}"))
    
    markup.add(InlineKeyboardButton("🔙 НАЗАД", callback_data="back_to_admin"))
    bot.send_message(OWNER_ID, "📌 **Выберите канал для добавления/изменения ссылки:**", parse_mode="Markdown", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID and call.data.startswith("link_"))
def add_link_step2(call):
    ch_id = call.data.replace("link_", "")
    bot.send_message(OWNER_ID, f"🔗 **Введите ссылку-приглашение для канала**\n\nID: `{ch_id}`\n\nПример: https://t.me/joinchat/xxxxxx или https://t.me/username")
    bot.register_next_step_handler(call.message, save_channel_link, ch_id)

def save_channel_link(message, ch_id):
    if message.from_user.id != OWNER_ID:
        return
    
    link = message.text.strip()
    
    if not (link.startswith("https://t.me/") or link.startswith("http://t.me/")):
        bot.send_message(OWNER_ID, "❌ Неверная ссылка. Ссылка должна начинаться с https://t.me/")
        return
    
    if update_channel_link(ch_id, link):
        bot.send_message(OWNER_ID, f"✅ Ссылка сохранена!\n\n{link}")
    else:
        bot.send_message(OWNER_ID, "❌ Ошибка при сохранении")

@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID and call.data == "show_remove_channels")
def show_remove_list(call):
    channels = get_all_channels()
    if not channels:
        bot.send_message(OWNER_ID, "📭 Нет каналов")
        return
    
    markup = InlineKeyboardMarkup(row_width=1)
    for ch_id, title, username, invite_link in channels:
        display = title if title else (f"@{username}" if username else ch_id[:15])
        markup.add(InlineKeyboardButton(f"❌ УДАЛИТЬ: {display}", callback_data=f"remove_{ch_id}"))
    
    markup.add(InlineKeyboardButton("🔙 НАЗАД", callback_data="back_to_admin"))
    bot.send_message(OWNER_ID, "🗑 **Выберите канал для удаления:**", parse_mode="Markdown", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID and call.data.startswith("remove_"))
def execute_remove(call):
    ch_id = call.data.replace("remove_", "")
    if remove_channel(ch_id):
        bot.answer_callback_query(call.id, "✅ Удалён")
        bot.send_message(OWNER_ID, f"✅ Канал удалён")
    else:
        bot.answer_callback_query(call.id, "❌ Ошибка")

@bot.callback_query_handler(func=lambda call: call.from_user.id == OWNER_ID and call.data == "list_channels")
def list_all_channels(call):
    channels = get_all_channels()
    if not channels:
        txt = "📭 Каналов нет\n\nДобавьте бота в канал администратором"
    else:
        txt = f"📋 **КАНАЛЫ ({len(channels)})**\n\n"
        for ch_id, title, username, invite_link in channels:
            txt += f"🔹 **{title or 'Без названия'}**\n"
            if username:
                txt += f"   👤 @{username}\n"
            txt += f"   🆔 `{ch_id}`\n"
            if invite_link:
                txt += f"   🔗 [Ссылка]({invite_link})\n"
            else:
                txt += f"   ⚠️ Ссылка не добавлена\n"
            txt += "\n"
    
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("🔙 НАЗАД", callback_data="back_to_admin"))
    bot.send_message(OWNER_ID, txt, parse_mode="Markdown", disable_web_page_preview=True, reply_markup=markup)

# ---------- АВТОДОБАВЛЕНИЕ КАНАЛОВ ----------
@bot.my_chat_member_handler()
def on_bot_added_as_admin(message):
    new_status = message.new_chat_member.status
    old_status = message.old_chat_member.status
    
    if new_status in ["administrator", "member"] and old_status in ["left", "kicked"]:
        channel_id = str(message.chat.id)
        channel_title = message.chat.title or "Без названия"
        channel_username = message.chat.username
        
        if add_channel_auto(channel_id, channel_title, channel_username, None):
            notify = f"➕ **БОТ ДОБАВЛЕН В КАНАЛ**\n\n📌 {channel_title}"
            if channel_username:
                notify += f"\n🔗 @{channel_username}"
            notify += f"\n🆔 `{channel_id}`"
            notify += f"\n\n⚠️ Добавьте ссылку для подписки через админ-панель"
            bot.send_message(OWNER_ID, notify, parse_mode="Markdown")
    
    elif new_status in ["left", "kicked"] and old_status in ["administrator", "member"]:
        channel_id = str(message.chat.id)
        remove_channel(channel_id)
        bot.send_message(OWNER_ID, f"❌ Бот удалён из: {message.chat.title or channel_id}")

# ---------- ЗАПУСК ----------
import threading

def start_bot():
    print("SWILL бот запущен")
    print("="*50)
    print(f"Владелец: {OWNER_ID}")
    print("Команда /start работает для всех пользователей")
    print("Добавлены функции:")
    print("  - Перезагрузка бота")
    print("  - Статистика пользователей")
    print("  - Отправка в отдельный канал")
    print("="*50)
    bot.infinity_polling()

if __name__ == "__main__":
    start_bot()