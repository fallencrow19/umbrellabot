from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import logging
import asyncio

from bot.database import Database
from bot.keyboards import *
from bot.config import NEWS_SOURCES, DEFAULT_HEADLINES_COUNT

logger = logging.getLogger(__name__)
router = Router()

class SettingsStates(StatesGroup):
    waiting_for_default_source = State()
    waiting_for_count = State()

@router.message(CommandStart())
async def cmd_start(message: Message, db: Database):
    """Handle /start command"""
    try:
        user = await db.get_or_create_user(
            message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name
        )
        
        welcome_text = (
            f"👋 Добро пожаловать в News from Umbrella!\n\n"
            f"Я бот, который собирает новостные заголовки из различных источников "
            f"о вирусологии, фармацевтике и заболеваниях.\n\n"
            f"Доступные команды:\n"
            f"/start - Показать это сообщение\n"
            f"/news - Получить свежие новости\n"
            f"/settings - Настройки бота\n"
            f"/subscribe - Управление подписками\n"
            f"/help - Помощь\n\n"
            f"Используйте кнопки меню для навигации."
        )
        
        await message.answer(welcome_text, reply_markup=get_main_keyboard())
    except Exception as e:
        logger.error(f"Error in cmd_start: {e}")
        await message.answer("Произошла ошибка. Пожалуйста, попробуйте позже.")

@router.message(F.text == "📰 Получить новости")
@router.message(Command("news"))
async def cmd_news(message: Message, db: Database):
    """Handle news request"""
    try:
        user = await db.get_or_create_user(message.from_user.id)
        
        await message.answer(
            "Выберите источник новостей:",
            reply_markup=get_news_sources_keyboard()
        )
    except Exception as e:
        logger.error(f"Error in cmd_news: {e}")
        await message.answer("Произошла ошибка. Пожалуйста, попробуйте позже.")

@router.callback_query(F.data.startswith("source_"))
async def process_source_selection(callback: CallbackQuery, db: Database):
    """Process source selection for news"""
    await callback.answer()
    
    try:
        source_name = callback.data.replace("source_", "")
        user = await db.get_or_create_user(callback.from_user.id)
        
        # Ограничиваем количество новостей
        headlines_count = min(user.headlines_per_request or DEFAULT_HEADLINES_COUNT, 10)
        
        # Показываем, что бот печатает
        await callback.bot.send_chat_action(
            chat_id=callback.message.chat.id, 
            action="typing"
        )
        
        if source_name == "all":
            # Получаем новости из всех источников
            sources = await db.get_all_sources()
            all_headlines = []
            
            # Получаем новости из каждого источника
            for source in sources:
                headlines = await db.get_recent_headlines(
                    source_id=source.id,
                    limit=headlines_count
                )
                for h in headlines:
                    all_headlines.append((source.name, h))
            
            if not all_headlines:
                await callback.message.edit_text(
                    "😕 Пока нет новостей. Попробуйте позже.",
                    reply_markup=get_back_keyboard()
                )
                return
            
            # Форматируем сообщение
            text = "📰 *Последние новости со всех источников:*\n\n"
            current_source = None
            count = 0
            
            for src_name, headline in all_headlines[:15]:  # Максимум 15 новостей всего
                if src_name != current_source:
                    if count > 0:
                        text += "\n"
                    text += f"*{src_name}:*\n"
                    current_source = src_name
                
                # Обрезаем длинные заголовки
                short_title = headline.title[:100] + "..." if len(headline.title) > 100 else headline.title
                text += f"• [{short_title}]({headline.url})\n"
                count += 1
            
            if len(all_headlines) > 15:
                text += f"\n*... и ещё {len(all_headlines) - 15} новостей*"
        
        else:
            # Новости из конкретного источника
            # Проверяем, что источник существует в NEWS_SOURCES
            if source_name not in NEWS_SOURCES:
                await callback.message.edit_text(
                    f"❌ Источник '{source_name}' не найден.",
                    reply_markup=get_back_keyboard()
                )
                return
            
            source = await db.get_source_by_name(source_name)
            if not source:
                # Если источника нет в БД, добавляем его
                source_info = NEWS_SOURCES[source_name]
                source = await db.add_source(
                    name=source_name,
                    url=source_info['url'],
                    source_type=source_info['type']
                )
            
            headlines = await db.get_recent_headlines(
                source_id=source.id,
                limit=headlines_count
            )
            
            if not headlines:
                await callback.message.edit_text(
                    f"😕 Пока нет новостей из источника {source_name}.",
                    reply_markup=get_back_keyboard()
                )
                return
            
            text = f"📰 *{source_name}:*\n\n"
            for headline in headlines[:10]:
                short_title = headline.title[:100] + "..." if len(headline.title) > 100 else headline.title
                text += f"• [{short_title}]({headline.url})\n"
        
        # Отправляем сообщение
        if len(text) > 4096:
            # Разбиваем на части
            parts = []
            current_part = ""
            
            for line in text.split('\n'):
                if len(current_part) + len(line) + 1 < 4000:
                    current_part += line + '\n'
                else:
                    if current_part:
                        parts.append(current_part)
                    current_part = line + '\n'
            
            if current_part:
                parts.append(current_part)
            
            # Отправляем первую часть как edit
            await callback.message.edit_text(
                parts[0],
                parse_mode="Markdown",
                disable_web_page_preview=True,
                reply_markup=get_back_keyboard() if len(parts) == 1 else None
            )
            
            # Отправляем остальные части
            for part in parts[1:]:
                await callback.message.answer(
                    part,
                    parse_mode="Markdown",
                    disable_web_page_preview=True
                )
        else:
            await callback.message.edit_text(
                text,
                parse_mode="Markdown",
                disable_web_page_preview=True,
                reply_markup=get_back_keyboard()
            )
            
    except Exception as e:
        logger.error(f"Error in process_source_selection: {e}")
        await callback.message.edit_text(
            "❌ Произошла ошибка при получении новостей. Попробуйте позже.",
            reply_markup=get_back_keyboard()
        )

@router.message(F.text == "⚙️ Настройки")
@router.message(Command("settings"))
async def cmd_settings(message: Message, db: Database):
    """Handle settings command"""
    try:
        user = await db.get_or_create_user(message.from_user.id)
        
        settings_text = (
            f"⚙️ *Настройки*\n\n"
            f"Источник по умолчанию: {user.default_source or 'Не выбран'}\n"
            f"Количество новостей за раз: {user.headlines_per_request}\n\n"
            f"Выберите параметр для настройки:"
        )
        
        await message.answer(
            settings_text,
            parse_mode="Markdown",
            reply_markup=get_settings_keyboard()
        )
    except Exception as e:
        logger.error(f"Error in cmd_settings: {e}")
        await message.answer("Произошла ошибка. Пожалуйста, попробуйте позже.")

@router.callback_query(F.data == "settings_default_source")
async def settings_default_source(callback: CallbackQuery, state: FSMContext):
    """Handle default source setting"""
    await callback.answer()
    await callback.message.edit_text(
        "Выберите источник по умолчанию:",
        reply_markup=get_news_sources_keyboard(include_all=False)
    )
    await state.set_state(SettingsStates.waiting_for_default_source)

@router.callback_query(SettingsStates.waiting_for_default_source, F.data.startswith("source_"))
async def process_default_source(callback: CallbackQuery, state: FSMContext, db: Database):
    """Process default source selection"""
    await callback.answer()
    
    try:
        source_name = callback.data.replace("source_", "")
        user = await db.get_or_create_user(callback.from_user.id)
        
        await db.update_user_settings(
            user.id,
            default_source=source_name if source_name != "none" else None
        )
        
        await callback.message.edit_text(
            f"✅ Источник по умолчанию установлен: {source_name}",
            reply_markup=get_back_keyboard()
        )
    except Exception as e:
        logger.error(f"Error in process_default_source: {e}")
        await callback.message.edit_text(
            "❌ Произошла ошибка.",
            reply_markup=get_back_keyboard()
        )
    finally:
        await state.clear()

@router.callback_query(F.data == "settings_count")
async def settings_count(callback: CallbackQuery, state: FSMContext):
    """Handle count setting"""
    await callback.answer()
    await callback.message.edit_text(
        "Выберите количество новостей за раз:",
        reply_markup=get_count_keyboard()
    )
    await state.set_state(SettingsStates.waiting_for_count)

@router.callback_query(SettingsStates.waiting_for_count, F.data.startswith("count_"))
async def process_count(callback: CallbackQuery, state: FSMContext, db: Database):
    """Process count selection"""
    await callback.answer()
    
    try:
        count = int(callback.data.replace("count_", ""))
        user = await db.get_or_create_user(callback.from_user.id)
        
        await db.update_user_settings(
            user.id,
            headlines_per_request=count
        )
        
        await callback.message.edit_text(
            f"✅ Количество новостей установлено: {count}",
            reply_markup=get_back_keyboard()
        )
    except Exception as e:
        logger.error(f"Error in process_count: {e}")
        await callback.message.edit_text(
            "❌ Произошла ошибка.",
            reply_markup=get_back_keyboard()
        )
    finally:
        await state.clear()

@router.message(F.text == "📋 Подписки")
@router.message(Command("subscribe"))
async def cmd_subscribe(message: Message, db: Database):
    """Handle subscriptions command"""
    try:
        user = await db.get_or_create_user(message.from_user.id)
        
        subscriptions = await db.get_user_subscriptions(user.id)
        subscribed_sources = [sub.source.name for sub in subscriptions]
        
        text = "📋 *Управление подписками*\n\n"
        if subscribed_sources:
            text += "Вы подписаны на:\n"
            for source in subscribed_sources:
                text += f"✅ {source}\n"
        else:
            text += "У вас пока нет активных подписок.\n\n"
        
        text += "\nНажмите на источник, чтобы подписаться или отписаться:"
        
        await message.answer(
            text,
            parse_mode="Markdown",
            reply_markup=get_subscription_keyboard(subscribed_sources)
        )
    except Exception as e:
        logger.error(f"Error in cmd_subscribe: {e}")
        await message.answer("Произошла ошибка. Пожалуйста, попробуйте позже.")

@router.callback_query(F.data.startswith("sub_toggle_"))
async def toggle_subscription(callback: CallbackQuery, db: Database):
    """Toggle subscription for a source"""
    await callback.answer()
    
    try:
        source_name = callback.data.replace("sub_toggle_", "")
        user = await db.get_or_create_user(callback.from_user.id)
        source = await db.get_source_by_name(source_name)
        
        if not source:
            await callback.message.edit_text(
                "❌ Источник не найден.",
                reply_markup=get_back_keyboard()
            )
            return
        
        subscriptions = await db.get_user_subscriptions(user.id)
        is_subscribed = source_name in [sub.source.name for sub in subscriptions]
        
        if is_subscribed:
            await db.remove_subscription(user.id, source.id)
            status = "отписались от"
        else:
            await db.add_subscription(user.id, source.id)
            status = "подписались на"
        
        # Обновляем клавиатуру
        subscriptions = await db.get_user_subscriptions(user.id)
        subscribed_sources = [sub.source.name for sub in subscriptions]
        
        await callback.message.edit_text(
            f"✅ Вы {status} источник {source_name}",
            reply_markup=get_subscription_keyboard(subscribed_sources)
        )
    except Exception as e:
        logger.error(f"Error in toggle_subscription: {e}")
        await callback.message.edit_text(
            "❌ Произошла ошибка.",
            reply_markup=get_back_keyboard()
        )

@router.message(F.text == "ℹ️ Помощь")
@router.message(Command("help"))
async def cmd_help(message: Message):
    """Handle help command"""
    help_text = (
        "🤖 *News from Umbrella - Помощь*\n\n"
        "*Основные команды:*\n"
        "/start - Запустить бота\n"
        "/news - Получить свежие новости\n"
        "/settings - Настройки бота\n"
        "/subscribe - Управление подписками\n"
        "/help - Показать это сообщение\n\n"
        "*Как это работает:*\n"
        "• Бот автоматически собирает новости из указанных источников\n"
        "• Новости сохраняются в базу данных\n"
        "• Вы можете получать новости по запросу или подписаться на рассылку\n"
        "• При подписке вы будете получать уведомления о новых заголовках\n\n"
        "*Доступные источники:*\n"
        "• Nature – Virology\n"
        "• KDCA (Korea Disease Control Agency)\n"
        "• Xinhuanet Health (新华健康)\n"  # Заменено
        "• Фармжурнал\n\n"
        "По всем вопросам обращайтесь к @your_support"
    )
    
    await message.answer(help_text, parse_mode="Markdown")

@router.callback_query(F.data == "back")
async def go_back(callback: CallbackQuery, db: Database):
    """Handle back button"""
    await callback.answer()
    await callback.message.delete()
    await cmd_start(callback.message, db)

@router.message()
async def handle_unknown(message: Message):
    """Handle unknown messages"""
    await message.answer(
        "Извините, я не понимаю эту команду. Используйте /help для списка команд.",
        reply_markup=get_main_keyboard()
    )

@router.message(Command("my_subscriptions"))
async def cmd_my_subscriptions(message: Message, db: Database):
    """Show user's subscriptions"""
    try:
        user = await db.get_or_create_user(message.from_user.id)
        subscriptions = await db.get_user_subscriptions(user.id)
        
        if not subscriptions:
            await message.answer(
                "У вас нет активных подписок. Используйте /subscribe чтобы подписаться на источники."
            )
            return
        
        text = "📋 *Ваши подписки:*\n\n"
        for sub in subscriptions[:5]:
            stats = await db.get_source_stats(sub.source_id)
            text += f"✅ *{sub.source.name}*\n"
            text += f"   • Новостей в базе: {stats['total_headlines']}\n"
            text += f"   • Подписчиков: {stats['active_subscribers']}\n\n"
        
        await message.answer(text, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Error in cmd_my_subscriptions: {e}")
        await message.answer("Произошла ошибка. Пожалуйста, попробуйте позже.")