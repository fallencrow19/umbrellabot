import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL")

# Настройки парсинга
UPDATE_INTERVAL = 600  # 10 минут
MAX_HEADLINES_PER_SOURCE = 10

# Источники новостей
NEWS_SOURCES = {
    "Nature – Virology": {
        "url": "https://www.nature.com/subjects/virology",
        "type": "nature"
    },
    "KDCA (Korea Disease Control)": {
        "url": "https://www.kdca.go.kr/board/board.es?mid=a20501000000&bid=0015",
        "type": "kdca"
    },
    "Xinhuanet Health (新华健康)": {  # Заменяем FiercePharma
        "url": "http://www.xinhuanet.com/health/",
        "type": "xinhuanet",
        "lang": "zh"  # Китайский язык
    },
    "Фармжурнал": {
        "url": "https://www.pharmjournal.ru/jour",
        "type": "pharmjournal"
    }
}

# Настройки бота
DEFAULT_HEADLINES_COUNT = 5
MAX_HEADLINES_PER_REQUEST = 20

# Настройки прокси (если нужен)
PROXY = os.getenv("PROXY")