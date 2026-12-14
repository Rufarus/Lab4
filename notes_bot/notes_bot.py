import sqlite3
import logging
from datetime import datetime
import telebot
from telebot import types

# Настройка логирования для отладки и обработки ошибок
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# Инициализация бота
TOKEN = 'YOUR_BOT_TOKEN'
bot = telebot.TeleBot(TOKEN)

# Инициализация базы данных
def init_db():
    try:
        conn = sqlite3.connect('notes_bot.db')
        cursor = conn.cursor()
        # Таблица пользователей (настройки)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                items_per_page INTEGER DEFAULT 5
            )
        ''')
        # Таблица заметок
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS notes (
                note_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                title TEXT,
                content TEXT,
                created_at TEXT,
                updated_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        conn.commit()
    except sqlite3.Error as e:
        logging.error(f"Ошибка инициализации БД: {e}")
    finally:
        if conn:
            conn.close()

init_db()

# Словарь для хранения временных состояний пользователей
user_states = {}

# Вспомогательные функции для работы с БД

def register_user(user_id, username):
    try:
        conn = sqlite3.connect('notes_bot.db')
        cursor = conn.cursor()
        cursor.execute('INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)', (user_id, username))
        conn.commit()
    except sqlite3.Error as e:
        logging.error(f"Ошибка регистрации пользователя: {e}")
    finally:
        conn.close()

def get_user_setting(user_id):
    try:
        conn = sqlite3.connect('notes_bot.db')
        cursor = conn.cursor()
        cursor.execute('SELECT items_per_page FROM users WHERE user_id = ?', (user_id,))
        result = cursor.fetchone()
        return result[0] if result else 5
    except sqlite3.Error as e:
        logging.error(f"Ошибка получения настроек: {e}")
        return 5
    finally:
        conn.close()

def update_user_setting(user_id, limit):
    try:
        conn = sqlite3.connect('notes_bot.db')
        cursor = conn.cursor()
        cursor.execute('UPDATE users SET items_per_page = ? WHERE user_id = ?', (limit, user_id))
        conn.commit()
        return True
    except sqlite3.Error as e:
        logging.error(f"Ошибка обновления настроек: {e}")
        return False
    finally:
        conn.close()

# Клавиатуры

def main_menu_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    btn_create = types.KeyboardButton('📝 Создать заметку')
    btn_view = types.KeyboardButton('📚 Мои заметки')
    btn_settings = types.KeyboardButton('⚙️ Настройки')
    btn_help = types.KeyboardButton('❓ Помощь')
    markup.add(btn_create, btn_view, btn_settings, btn_help)
    return markup

def cancel_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(types.KeyboardButton('❌ Отмена'))
    return markup

# Обработчики команд

@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    try:
        register_user(message.from_user.id, message.from_user.username or "Без имени")
        user_states.pop(message.from_user.id, None)
        
        welcome_text = (
            f"Привет, {message.from_user.first_name}! 👋\n\n"
            "Я бот для управления заметками. Вот что я умею:\n"
            "📝 <b>Создать заметку</b> — добавлю новую запись.\n"
            "📚 <b>Мои заметки</b> — покажу список ваших заметок с возможностью просмотра, редактирования и удаления.\n"
            "⚙️ <b>Настройки</b> — позволю изменить количество заметок, выводимых на одной странице.\n\n"
            "Выберите действие на клавиатуре ниже:"
        )
        bot.send_message(message.chat.id, welcome_text, parse_mode='HTML', reply_markup=main_menu_keyboard())
    except Exception as e:
        logging.error(f"Ошибка в send_welcome: {e}")
        bot.send_message(message.chat.id, "Произошла ошибка. Попробуйте позже.")

@bot.message_handler(func=lambda message: message.text == '⚙️ Настройки')
def settings_menu(message):
    user_id = message.from_user.id
    current_limit = get_user_setting(user_id)
    
    markup = types.InlineKeyboardMarkup(row_width=3)
    for num in [3, 5, 10]:
        btn = types.InlineKeyboardButton(
            text=f"{'✅ ' if num == current_limit else ''}{num}", 
            callback_data=f"set_limit_{num}"
        )
        markup.add(btn)
        
    bot.send_message(
        message.chat.id, 
        f"⚙️ <b>Настройки</b>\n\nТекущее количество заметок на странице: <b>{current_limit}</b>.\nВыберите новое значение:",
        parse_mode='HTML',
        reply_markup=markup
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith('set_limit_'))
def callback_set_limit(call):
    try:
        new_limit = int(call.data.split('_')[2])
        update_user_setting(call.from_user.id, new_limit)
        bot.answer_callback_query(call.id, f"Установлено: {new_limit} заметок на страницу")
        bot.edit_message_text(
            f"⚙️ <b>Настройки</b>\n\nКоличество заметок на странице успешно изменено на <b>{new_limit}</b>.",
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            parse_mode='HTML'
        )
    except Exception as e:
        logging.error(f"Ошибка callback_set_limit: {e}")
        bot.answer_callback_query(call.id, "Ошибка при сохранении настройки.")

# Создание заметки

@bot.message_handler(func=lambda message: message.text == '📝 Создать заметку')
def start_create_note(message):
    user_id = message.from_user.id
    user_states[user_id] = {'action': 'create_title'}
    bot.send_message(
        message.chat.id, 
        "Введите <b>заголовок</b> для новой заметки (или нажмите «Отмена»):", 
        parse_mode='HTML', 
        reply_markup=cancel_keyboard()
    )

# Просмотр заметок

@bot.message_handler(func=lambda message: message.text == '📚 Мои заметки')
def list_notes(message, page=0):
    user_id = message.from_user.id
    limit = get_user_setting(user_id)
    offset = page * limit

    try:
        conn = sqlite3.connect('notes_bot.db')
        cursor = conn.cursor()
        
        # Получаем общее количество для пагинации
        cursor.execute('SELECT COUNT(*) FROM notes WHERE user_id = ?', (user_id,))
        total_notes = cursor.fetchone()[0]
        
        if total_notes == 0:
            bot.send_message(message.chat.id, "📭 У вас пока нет заметок. Создайте первую!", reply_markup=main_menu_keyboard())
            return

        # Получаем заметки для текущей страницы
        cursor.execute(
            'SELECT note_id, title, updated_at FROM notes WHERE user_id = ? ORDER BY updated_at DESC LIMIT ? OFFSET ?',
            (user_id, limit, offset)
        )
        notes = cursor.fetchall()

        markup = types.InlineKeyboardMarkup(row_width=1)
        for note_id, title, updated_at in notes:
            # Обрезаем длинный заголовок для кнопки
            short_title = (title[:25] + '...') if len(title) > 25 else title
            btn = types.InlineKeyboardButton(
                text=f"📄 {short_title} ({updated_at[:10]})", 
                callback_data=f"view_note_{note_id}"
            )
            markup.add(btn)

        # Кнопки пагинации
        nav_buttons = []
        if page > 0:
            nav_buttons.append(types.InlineKeyboardButton("⬅️ Назад", callback_data=f"page_{page-1}"))
        if offset + limit < total_notes:
            nav_buttons.append(types.InlineKeyboardButton("Вперед ➡️", callback_data=f"page_{page+1}"))
        
        if nav_buttons:
            markup.row(*nav_buttons)

        bot.send_message(
            message.chat.id, 
            f"📚 <b>Ваши заметки</b> (Страница {page + 1}, всего: {total_notes}):\nВыберите заметку для действий:",
            parse_mode='HTML',
            reply_markup=markup
        )
    except sqlite3.Error as e:
        logging.error(f"Ошибка БД в list_notes: {e}")
        bot.send_message(message.chat.id, "Ошибка при загрузке заметок.")
    finally:
        conn.close()

@bot.callback_query_handler(func=lambda call: call.data.startswith('page_'))
def callback_pagination(call):
    page = int(call.data.split('_')[1])
    bot.delete_message(call.message.chat.id, call.message.message_id)
    # Эмулируем вызов списка заметок для нужной страницы
    class FakeMessage:
        def __init__(self, chat_id, user_id):
            self.chat = types.Chat(chat_id, 'private')
            self.from_user = types.User(user_id, False, 'User')
    list_notes(FakeMessage(call.message.chat.id, call.from_user.id), page=page)

# Действия с конкретной заметкой

def show_note_details(call, note_id):
    try:
        conn = sqlite3.connect('notes_bot.db')
        cursor = conn.cursor()
        cursor.execute('SELECT title, content, created_at, updated_at FROM notes WHERE note_id = ? AND user_id = ?', (note_id, call.from_user.id))
        note = cursor.fetchone()
        
        if not note:
            bot.answer_callback_query(call.id, "Заметка не найдена или удалена.")
            return

        title, content, created_at, updated_at = note
        
        text = (
            f"📌 <b>{title}</b>\n"
            f"────────────────\n"
            f"{content}\n"
            f"────────────────\n"
            f"🕒 Создано: {created_at}\n"
            f"🔄 Изменено: {updated_at}"
        )

        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(
            types.InlineKeyboardButton("✏️ Редактировать", callback_data=f"edit_note_{note_id}"),
            types.InlineKeyboardButton("🗑 Удалить", callback_data=f"delete_note_{note_id}")
        )
        markup.add(types.InlineKeyboardButton("🔙 К списку заметок", callback_data="back_to_list"))

        bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, parse_mode='HTML', reply_markup=markup)
    except sqlite3.Error as e:
        logging.error(f"Ошибка БД в show_note_details: {e}")
        bot.answer_callback_query(call.id, "Ошибка при загрузке заметки.")
    finally:
        conn.close()

@bot.callback_query_handler(func=lambda call: call.data.startswith('view_note_'))
def callback_view_note(call):
    note_id = int(call.data.split('_')[2])
    show_note_details(call, note_id)

@bot.callback_query_handler(func=lambda call: call.data == 'back_to_list')
def callback_back_to_list(call):
    bot.delete_message(call.message.chat.id, call.message.message_id)
    class FakeMessage:
        def __init__(self, chat_id, user_id):
            self.chat = types.Chat(chat_id, 'private')
            self.from_user = types.User(user_id, False, 'User')
    list_notes(FakeMessage(call.message.chat.id, call.from_user.id))

# Удаление заметки
@bot.callback_query_handler(func=lambda call: call.data.startswith('delete_note_'))
def callback_delete_note(call):
    note_id = int(call.data.split('_')[2])
    try:
        conn = sqlite3.connect('notes_bot.db')
        cursor = conn.cursor()
        cursor.execute('DELETE FROM notes WHERE note_id = ? AND user_id = ?', (note_id, call.from_user.id))
        conn.commit()
        bot.answer_callback_query(call.id, "✅ Заметка успешно удалена!")
        callback_back_to_list(call)
    except sqlite3.Error as e:
        logging.error(f"Ошибка удаления заметки: {e}")
        bot.answer_callback_query(call.id, "Ошибка при удалении.")
    finally:
        conn.close()

# Редактирование заметки
@bot.callback_query_handler(func=lambda call: call.data.startswith('edit_note_'))
def callback_edit_note(call):
    note_id = int(call.data.split('_')[2])
    user_id = call.from_user.id
    user_states[user_id] = {'action': 'edit_note', 'note_id': note_id}
    
    bot.send_message(
        call.message.chat.id, 
        "✏️ Введите <b>новый текст</b> заметки (он полностью заменит старый текст):", 
        parse_mode='HTML',
        reply_markup=cancel_keyboard()
    )
    bot.answer_callback_query(call.id)

# Обработка текстовых состояний (FSM)

@bot.message_handler(func=lambda message: message.from_user.id in user_states)
def handle_states(message):
    user_id = message.from_user.id
    state = user_states[user_id]
    action = state['action']

    # Отмена действия
    if message.text == '❌ Отмена':
        user_states.pop(user_id, None)
        bot.send_message(message.chat.id, "Действие отменено.", reply_markup=main_menu_keyboard())
        return

    # Ввод заголовка
    if action == 'create_title':
        if len(message.text) > 100:
            bot.send_message(message.chat.id, "⚠️ Заголовок слишком длинный (макс. 100 символов). Попробуйте снова:")
            return
        state['title'] = message.text
        state['action'] = 'create_content'
        bot.send_message(message.chat.id, "Отлично! Теперь введите <b>текст заметки</b>:", parse_mode='HTML')
        return

    # Ввод текста
    elif action == 'create_content':
        title = state['title']
        content = message.text
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        try:
            conn = sqlite3.connect('notes_bot.db')
            cursor = conn.cursor()
            cursor.execute(
                'INSERT INTO notes (user_id, title, content, created_at, updated_at) VALUES (?, ?, ?, ?, ?)',
                (user_id, title, content, now, now)
            )
            conn.commit()
            bot.send_message(
                message.chat.id, 
                f"✅ Заметка <b>«{title}»</b> успешно создана!", 
                parse_mode='HTML', 
                reply_markup=main_menu_keyboard()
            )
        except sqlite3.Error as e:
            logging.error(f"Ошибка сохранения заметки: {e}")
            bot.send_message(message.chat.id, "❌ Ошибка при сохранении заметки в БД.", reply_markup=main_menu_keyboard())
        finally:
            conn.close()
            user_states.pop(user_id, None)

    # Редактирование существующей заметки
    elif action == 'edit_note':
        note_id = state['note_id']
        new_content = message.text
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        try:
            conn = sqlite3.connect('notes_bot.db')
            cursor = conn.cursor()
            cursor.execute(
                'UPDATE notes SET content = ?, updated_at = ? WHERE note_id = ? AND user_id = ?',
                (new_content, now, note_id, user_id)
            )
            conn.commit()
            bot.send_message(message.chat.id, "✅ Заметка успешно обновлена!", reply_markup=main_menu_keyboard())
        except sqlite3.Error as e:
            logging.error(f"Ошибка обновления заметки: {e}")
            bot.send_message(message.chat.id, "❌ Ошибка при обновлении заметки.", reply_markup=main_menu_keyboard())
        finally:
            conn.close()
            user_states.pop(user_id, None)

# Обработка неизвестных команд

@bot.message_handler(func=lambda message: True)
def echo_all(message):
    # Если пользователь пишет что-то вне состояния и не нажал кнопку
    if message.from_user.id not in user_states:
        bot.send_message(
            message.chat.id, 
            "Я не понимаю эту команду. 🤖\nПожалуйста, воспользуйтесь кнопками меню ниже:",
            reply_markup=main_menu_keyboard()
        )

# Запуск бота
if __name__ == '__main__':
    print("Бот запущен...")
    while True:
        try:
            bot.infinity_polling(timeout=10, long_polling_timeout=5)
        except Exception as e:
            logging.error(f"Критическая ошибка polling: {e}")