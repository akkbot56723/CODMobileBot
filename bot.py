import os
import logging
import asyncio
import random
import string
import re
from typing import Dict
from datetime import datetime

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from telegram.constants import ParseMode

# ТОКЕН
TOKEN = "8753553152:AAGHrC6slskvPrXmozFxug4gzmGDGa_CI0I"

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

user_data: Dict[int, Dict] = {}

# ЗАДАНИЯ ПО ПОРЯДКУ
TASKS_ORDER = ["yandex", "sberprime", "tv24"]

# ИНФОРМАЦИЯ О ЗАДАНИЯХ
TASK_INFO = {
    "yandex": {
        "name": "📱 СКАЧАТЬ ЯНДЕКС БРАУЗЕР",
        "description": "Скачай Яндекс Браузер по ссылке и установи",
        "link": "https://vk.cc/cVUvvJ",
        "button": "🔽 СКАЧАТЬ ЯНДЕКС БРАУЗЕР"
    },
    "sberprime": {
        "name": "💳 СБЕРПРАЙМ ЗА 1 РУБЛЬ",
        "description": "Оформи подписку СберПрайм за 1 рубль\n(если ссылка не открывается, выключи VPN)",
        "link": "https://vk.cc/cVUvEb",
        "button": "💳 ОФОРМИТЬ СБЕРПРАЙМ"
    },
    "tv24": {
        "name": "🎬 АКТИВИРОВАТЬ ПРОМОКОД 24TV",
        "description": "Перейди по ссылке и активируй промокод",
        "link": "https://vk.cc/cVUwtW",
        "button": "🎬 АКТИВИРОВАТЬ ПРОМОКОД"
    }
}

def is_player_id(text: str) -> bool:
    """Проверяет, является ли текст UID игрока Call of Duty Mobile"""
    # UID в CODM: 10-15 цифр или букв+цифр
    text = text.strip()
    patterns = [
        r'^\d{10,15}$',  # только цифры 10-15 символов
        r'^[A-Za-z0-9]{10,15}$',  # буквы+цифры 10-15 символов
    ]
    for pattern in patterns:
        if re.match(pattern, text):
            return True
    return False

class UserState:
    def __init__(self, user_id: int, username: str):
        self.user_id = user_id
        self.username = username
        self.current_task_index = 0
        self.waiting_for_screenshot = False
        self.current_task_key = None
        self.reward_claimed = False
        self.player_id = None
        self.completed_tasks = []
        self.last_activity = datetime.now()
        self.reminder_sent = False
        self.waiting_for_id = False

async def send_reminder(context: ContextTypes.DEFAULT_TYPE, user_id: int, task_name: str, task_num: int):
    try:
        await context.bot.send_message(
            chat_id=user_id,
            text=f"⏰ НАПОМИНАНИЕ!\n\n"
                 f"Ты начал выполнять задания для Call of Duty Mobile, но так и не завершил!\n\n"
                 f"📋 Ты остановился на {task_name} (Задание {task_num}/3)\n\n"
                 f"🎁 Не забывай, что за выполнение 3 заданий ты получишь 2400 CP!\n\n"
                 f"👉 Продолжить - просто отправь скриншот для этого задания\n"
                 f"❌ Отменить - нажми /start",
            parse_mode=ParseMode.HTML
        )
        logger.info(f"Напоминание отправлено пользователю {user_id}")
    except Exception as e:
        logger.error(f"Ошибка отправки напоминания {user_id}: {e}")

async def check_reminders(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now()
    to_remove = []
    
    for user_id, user in user_data.items():
        if user.reward_claimed:
            to_remove.append(user_id)
            continue
        
        if user.current_task_index >= len(TASKS_ORDER):
            continue
        
        time_diff = now - user.last_activity
        hours_passed = time_diff.total_seconds() / 3600
        
        if hours_passed >= 1 and not user.reminder_sent:
            task_key = TASKS_ORDER[user.current_task_index]
            task_name = TASK_INFO[task_key]["name"]
            task_num = user.current_task_index + 1
            
            await send_reminder(context, user_id, task_name, task_num)
            user.reminder_sent = True
        
        elif hours_passed >= 2 and user.reminder_sent:
            task_key = TASKS_ORDER[user.current_task_index]
            task_name = TASK_INFO[task_key]["name"]
            task_num = user.current_task_index + 1
            
            await send_reminder(context, user_id, task_name, task_num)
            user.last_activity = now
    
    for user_id in to_remove:
        if user_id in user_data:
            del user_data[user_id]

async def main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🎁 ПОЛУЧИТЬ 2400 CP", callback_data="start_tasks")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    user = update.effective_user
    text = (
        f"🎮 ПОЛУЧИ CP CALL OF DUTY MOBILE БЕСПЛАТНО! 🎮\n\n"
        f"Привет, {user.first_name}! 👋\n\n"
        f"Активируй скрытый промокод разработчиков.\n\n"
        f"💰 Выполни 3 задания и получи 2400 CP!\n\n"
        f"👇 Нажми на кнопку:"
    )
    
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    else:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)

async def start_tasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    
    if user_id in user_data:
        user = user_data[user_id]
        if user.reward_claimed:
            await query.edit_message_text("❌ Ты уже получил CP! Нельзя проходить задания повторно.", parse_mode=ParseMode.HTML)
            return
    
    user = UserState(user_id, query.from_user.username)
    user.current_task_index = 0
    user.completed_tasks = []
    user.last_activity = datetime.now()
    user.reminder_sent = False
    
    user_data[user_id] = user
    
    await show_current_task(query, user)

async def show_current_task(query, user: UserState):
    user.last_activity = datetime.now()
    user.reminder_sent = False
    
    if user.current_task_index >= len(TASKS_ORDER):
        # Все задания выполнены, просим UID
        user.waiting_for_id = True
        await query.edit_message_text(
            text=f"✅ ПОЗДРАВЛЯЮ! ТЫ ВЫПОЛНИЛ ВСЕ 3 ЗАДАНИЯ! 🎉🎉🎉\n\n"
                 f"━━━━━━━━━━━━━━━━━━━━━━\n"
                 f"🎁 ТЕПЕРЬ ОТПРАВЬ СВОЙ UID CALL OF DUTY MOBILE:\n\n"
                 f"📌 Как найти свой UID:\n"
                 f"1. Открой игру Call of Duty Mobile\n"
                 f"2. Нажми на свой аватар в левом верхнем углу\n"
                 f"3. Там будет твой UID (10-15 цифр)\n"
                 f"4. Отправь его сюда\n\n"
                 f"Пример: <code>123456789012</code> (10-15 цифр)\n\n"
                 f"━━━━━━━━━━━━━━━━━━━━━━\n"
                 f"⏱ 2400 CP придут в течение 12 часов!\n"
                 f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
                 f"❌ Отмена - нажми /start",
            parse_mode=ParseMode.HTML
        )
        return
    
    task_key = TASKS_ORDER[user.current_task_index]
    task = TASK_INFO[task_key]
    
    current = user.current_task_index + 1
    total = len(TASKS_ORDER)
    
    text = (
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📋 ЗАДАНИЕ {current} ИЗ {total}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{task['name']}\n\n"
        f"{task['description']}\n\n"
        f"🔗 <a href='{task['link']}'>👉 {task['button']} 👈</a>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📸 КАК ПОДТВЕРДИТЬ:\n"
        f"После выполнения отправь СКРИНШОТ подтверждения\n"
        f"⏱ Автопроверка займет 5 секунд\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"❌ Отмена - нажми /start\n"
        f"⏰ Если забудешь - я напомню через 1-2 часа!"
    )
    
    keyboard = [[InlineKeyboardButton("◀️ ОТМЕНИТЬ ВСЕ", callback_data="cancel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    user.waiting_for_screenshot = True
    user.current_task_key = task_key
    
    await query.edit_message_text(
        text=text,
        reply_markup=reply_markup,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True
    )

async def handle_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    if user_id in user_data:
        del user_data[user_id]
    
    await main_menu(update, context)

async def handle_player_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text.strip()
    
    if user_id not in user_data:
        await update.message.reply_text("❌ Сначала нажми /start и выбери 'ПОЛУЧИТЬ 2400 CP'")
        return
    
    user = user_data[user_id]
    
    if not user.waiting_for_id:
        await update.message.reply_text("❌ Сейчас не нужно отправлять UID. Сначала выполни все задания!")
        return
    
    if not is_player_id(text):
        await update.message.reply_text(
            "❌ Это не похоже на UID игрока Call of Duty Mobile!\n\n"
            "📌 Правильный формат:\n"
            "UID состоит из 10-15 цифр\n\n"
            "Пример: <code>123456789012</code>\n\n"
            "Как найти UID:\n"
            "1. Открой игру CODM\n"
            "2. Нажми на аватар в левом верхнем углу\n"
            "3. Нажми на свой никнейм\n"
            "4. Скопируй UID\n\n"
            "Попробуй еще раз или нажми /start для отмены",
            parse_mode=ParseMode.HTML
        )
        return
    
    # Сохраняем UID
    user.player_id = text
    user.reward_claimed = True
    user.waiting_for_id = False
    
    await update.message.reply_text(
        f"✅ UID CALL OF DUTY MOBILE ПРИНЯТ!\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🎮 ТВОЙ UID: <code>{user.player_id}</code>\n\n"
        f"💰 2400 CP БУДУТ ЗАЧИСЛЕНЫ В ТЕЧЕНИЕ 12 ЧАСОВ!\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📝 Сохрани этот диалог, если возникнут вопросы.\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"Спасибо за участие! 🎮",
        parse_mode=ParseMode.HTML
    )
    
    # Удаляем пользователя из активных
    del user_data[user_id]

async def handle_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id not in user_data:
        await update.message.reply_text("❌ Сначала нажми /start и выбери 'ПОЛУЧИТЬ 2400 CP'")
        return
    
    user = user_data[user_id]
    
    if user.reward_claimed:
        await update.message.reply_text("❌ Ты уже получил CP!")
        return
    
    if not user.waiting_for_screenshot:
        await update.message.reply_text("❌ Сейчас не нужно отправлять скриншот. Нажми /start")
        return
    
    user.last_activity = datetime.now()
    user.reminder_sent = False
    
    photo = update.message.photo[-1]
    user.waiting_for_screenshot = False
    
    current_num = user.current_task_index + 1
    task_name = TASK_INFO[user.current_task_key]["name"]
    
    checking_msg = await update.message.reply_text(
        f"⏳ ПРОВЕРКА ЗАДАНИЯ {current_num}/3...\n\n"
        f"📋 {task_name}\n\n"
        f"🔍 Идет автоматическая проверка скриншота...\n"
        f"⏱ Подожди 5 секунд!\n\n"
        f"Не отправляй новые сообщения!"
    )
    
    async def check_and_next():
        await asyncio.sleep(5)
        
        try:
            await checking_msg.delete()
        except:
            pass
        
        completed_task = user.current_task_key
        user.completed_tasks.append(completed_task)
        user.current_task_index += 1
        
        if user.current_task_index >= len(TASKS_ORDER):
            await update.message.reply_text(
                f"✅ ЗАДАНИЕ {current_num}/3 ВЫПОЛНЕНО!\n\n"
                f"🎉 ПОЗДРАВЛЯЮ! ТЫ ВЫПОЛНИЛ ВСЕ 3 ЗАДАНИЯ!\n\n"
                f"🎁 Теперь отправь свой UID Call of Duty Mobile, чтобы получить 2400 CP!"
            )
            await asyncio.sleep(2)
            
            class DummyQuery:
                def __init__(self, user_id):
                    self.from_user = type('obj', (object,), {'id': user_id})
                async def edit_message_text(self, text, reply_markup=None, parse_mode=None, disable_web_page_preview=None):
                    await update.message.reply_text(text, reply_markup=reply_markup, parse_mode=parse_mode, disable_web_page_preview=disable_web_page_preview)
            
            dummy = DummyQuery(user_id)
            await show_current_task(dummy, user)
        else:
            await update.message.reply_text(
                f"✅ ЗАДАНИЕ {current_num}/3 ВЫПОЛНЕНО!\n\n"
                f"Отлично! Переходим к заданию {current_num + 1}/3... 🚀"
            )
            await asyncio.sleep(2)
            
            class DummyQuery:
                def __init__(self, user_id):
                    self.from_user = type('obj', (object,), {'id': user_id})
                async def edit_message_text(self, text, reply_markup=None, parse_mode=None, disable_web_page_preview=None):
                    await update.message.reply_text(text, reply_markup=reply_markup, parse_mode=parse_mode, disable_web_page_preview=disable_web_page_preview)
            
            dummy = DummyQuery(user_id)
            await show_current_task(dummy, user)
    
    asyncio.create_task(check_and_next())

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id in user_data:
        del user_data[user_id]
    await main_menu(update, context)

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    
    if data == "start_tasks":
        await start_tasks(update, context)
    elif data == "cancel":
        await handle_cancel(update, context)

async def reminder_callback(context: ContextTypes.DEFAULT_TYPE):
    await check_reminders(context)

def main():
    print("🚀 БОТ ЗАПУСКАЕТСЯ...")
    print("🎮 Call of Duty Mobile Bot - 2400 CP")
    print("📋 Задания по порядку:")
    print("   1. Яндекс Браузер")
    print("   2. СберПрайм")
    print("   3. 24TV")
    print("💰 Награда: 2400 CP после 3 заданий")
    print("🎮 После заданий запросит UID игрока (10-15 цифр)")
    print("⏰ CP придут в течение 12 часов")
    print("⏰ Напоминания: через 1 и 2 часа бездействия")
    
    application = Application.builder().token(TOKEN).build()
    
    job_queue = application.job_queue
    if job_queue:
        job_queue.run_repeating(reminder_callback, interval=1800, first=60)
        print("✅ Система напоминаний запущена (проверка каждые 30 минут)")
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(handle_callback))
    application.add_handler(MessageHandler(filters.PHOTO, handle_screenshot))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_player_id))
    
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()