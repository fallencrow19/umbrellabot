"""
News from Umbrella - Telegram Bot
Пакет для сбора и рассылки новостных заголовков
"""

__version__ = "1.0.0"
__author__ = "Your Name"
__description__ = "Telegram bot for collecting news headlines from various sources"

from .config import BOT_TOKEN, DATABASE_URL, NEWS_SOURCES
from .database import Database
from .scraper import NewsScraper

__all__ = [
    'BOT_TOKEN',
    'DATABASE_URL',
    'NEWS_SOURCES',
    'Database',
    'NewsScraper'
]