import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
import sys
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from bot.config import BOT_TOKEN, UPDATE_INTERVAL
from bot.database import Database
from bot.scraper import NewsScraper, set_bot_instance
from bot.handlers import router

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Глобальная переменная для доступа к боту
bot_instance = None

class NewsBot:
    def __init__(self):
        global bot_instance
        self.bot = Bot(token=BOT_TOKEN)
        self.dp = Dispatcher(storage=MemoryStorage())
        self.db = Database()
        self.scraper = NewsScraper(self.db)
        
        # Include router
        self.dp.include_router(router)
        
        # Make db accessible in handlers
        self.dp.workflow_data.update({"db": self.db})
    
    async def initialize(self):
        """Initialize database and sources"""
        logger.info("Creating database tables...")
        await self.db.create_tables()
        
        # Add sources to database
        logger.info("Adding news sources...")
        from bot.config import NEWS_SOURCES
        for name, info in NEWS_SOURCES.items():
            await self.db.add_source(name, info['url'], info['type'])
        
        logger.info("Initialization complete")
    
    async def start_scraper(self):
        """Start continuous scraping"""
        logger.info("Starting news scraper...")
        await self.scraper.continuous_scrape(UPDATE_INTERVAL)
    
    async def start_polling(self):
        """Start bot polling"""
        logger.info("Starting bot polling...")
        try:
            await self.dp.start_polling(self.bot)
        finally:
            await self.bot.session.close()
    
    async def run(self):
        """Run the bot"""
        try:
            # Initialize
            await self.initialize()
            
            # Start scraper in background
            asyncio.create_task(self.start_scraper())
            
            # Start bot
            await self.start_polling()
            
        except Exception as e:
            logger.error(f"Error running bot: {e}")
        finally:
            await self.scraper.close()

async def main():
    bot = NewsBot()
    await bot.run()

if __name__ == "__main__":
    asyncio.run(main())