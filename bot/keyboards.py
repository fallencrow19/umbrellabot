from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from typing import List

from .config import NEWS_SOURCES

def get_main_keyboard() -> ReplyKeyboardMarkup:
    """Get main menu keyboard"""
    keyboard = [
        [KeyboardButton(text="📰 Получить новости")],
        [KeyboardButton(text="⚙️ Настройки")],
        [KeyboardButton(text="📋 Подписки")],
        [KeyboardButton(text="ℹ️ Помощь")]
    ]
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)

def get_news_sources_keyboard(include_all: bool = True) -> InlineKeyboardMarkup:
    """Get keyboard with news sources"""
    builder = InlineKeyboardBuilder()
    
    if include_all:
        builder.add(InlineKeyboardButton(
            text="🌐 Все источники",
            callback_data="source_all"
        ))
    
    for source_name in NEWS_SOURCES.keys():
        builder.add(InlineKeyboardButton(
            text=source_name,
            callback_data=f"source_{source_name}"
        ))
    
    builder.adjust(1)
    return builder.as_markup()

def get_settings_keyboard() -> InlineKeyboardMarkup:
    """Get settings keyboard"""
    builder = InlineKeyboardBuilder()
    
    builder.add(InlineKeyboardButton(
        text="📰 Источник по умолчанию",
        callback_data="settings_default_source"
    ))
    builder.add(InlineKeyboardButton(
        text="🔢 Количество новостей",
        callback_data="settings_count"
    ))
    builder.add(InlineKeyboardButton(
        text="◀️ Назад",
        callback_data="settings_back"
    ))
    
    builder.adjust(1)
    return builder.as_markup()

def get_count_keyboard() -> InlineKeyboardMarkup:
    """Get keyboard for selecting number of headlines"""
    builder = InlineKeyboardBuilder()
    
    for count in [3, 5, 10, 15, 20]:
        builder.add(InlineKeyboardButton(
            text=str(count),
            callback_data=f"count_{count}"
        ))
    
    builder.add(InlineKeyboardButton(
        text="◀️ Назад",
        callback_data="count_back"
    ))
    
    builder.adjust(3)
    return builder.as_markup()

def get_subscription_keyboard(subscribed_sources: List[str]) -> InlineKeyboardMarkup:
    """Get keyboard for managing subscriptions"""
    builder = InlineKeyboardBuilder()
    
    for source_name in NEWS_SOURCES.keys():
        status = "✅" if source_name in subscribed_sources else "➕"
        builder.add(InlineKeyboardButton(
            text=f"{status} {source_name}",
            callback_data=f"sub_toggle_{source_name}"
        ))
    
    # Добавим кнопку для просмотра статистики
    builder.add(InlineKeyboardButton(
        text="📊 Статистика подписок",
        callback_data="sub_stats"
    ))
    
    builder.add(InlineKeyboardButton(
        text="◀️ Назад",
        callback_data="sub_back"
    ))
    
    builder.adjust(1)
    return builder.as_markup()

def get_back_keyboard() -> InlineKeyboardMarkup:
    """Get simple back keyboard"""
    builder = InlineKeyboardBuilder()
    builder.add(InlineKeyboardButton(
        text="◀️ Назад",
        callback_data="back"
    ))
    return builder.as_markup()