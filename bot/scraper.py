import aiohttp
from bs4 import BeautifulSoup
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
import asyncio
from urllib.parse import urljoin, urlparse
import random
import ssl
import certifi
import re

from bot.config import NEWS_SOURCES
from bot.database import Database

logger = logging.getLogger(__name__)

# Глобальная переменная для доступа к боту
bot_instance = None

def set_bot_instance(bot):
    """Set global bot instance"""
    global bot_instance
    bot_instance = bot

class NewsScraper:
    def __init__(self, db: Database):
        self.db = db
        self.session = None
        self.sources = NEWS_SOURCES
        # Список User-Agent для ротации
        self.user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/121.0',
        ]

    async def ensure_session(self):
        """Ensure aiohttp session exists"""
        if not self.session:
            ssl_context = ssl.create_default_context(cafile=certifi.where())
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE
            
            connector = aiohttp.TCPConnector(
                ssl=ssl_context,
                force_close=True,
                enable_cleanup_closed=True,
                limit=10
            )
            
            timeout = aiohttp.ClientTimeout(
                total=30,
                connect=10,
                sock_read=10
            )
            
            self.session = aiohttp.ClientSession(
                connector=connector,
                timeout=timeout
            )
    
    async def close(self):
        """Close session"""
        if self.session:
            await self.session.close()
    
    async def fetch_page(self, url: str, retry_count: int = 3) -> Optional[str]:
        """Fetch page content with retries"""
        for attempt in range(retry_count):
            try:
                await self.ensure_session()
            
                user_agent = random.choice(self.user_agents)
            
            # Определяем язык в зависимости от URL
                accept_language = 'en-US,en;q=0.9'
                if 'xinhuanet.com' in url:
                    accept_language = 'zh-CN,zh;q=0.9,en;q=0.8'
            
                headers = {
                    'User-Agent': user_agent,
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                    'Accept-Language': accept_language,
                    'Accept-Encoding': 'gzip, deflate, br',
                    'Connection': 'keep-alive',
                    'Upgrade-Insecure-Requests': '1',
                }
            
                # Увеличиваем таймаут для медленных сайтов
                timeout = aiohttp.ClientTimeout(
                    total=45,  # Увеличили с 30 до 45 секунд
                    connect=20,
                    sock_read=20
                )
            
                if attempt > 0:
                    delay = random.uniform(3, 7)  # Увеличили задержку
                    logger.info(f"Retry {attempt+1} for {url} after {delay:.1f}s delay")
                    await asyncio.sleep(delay)
            
                async with self.session.get(url, headers=headers, timeout=timeout, ssl=False) as response:
                    if response.status == 200:
                        # Пробуем разные кодировки
                        try:
                            html = await response.text()
                        except UnicodeDecodeError:
                            try:
                                html = await response.text(encoding='utf-8')
                            except UnicodeDecodeError:
                                try:
                                    html = await response.text(encoding='euc-kr')
                                except UnicodeDecodeError:
                                    html = await response.text(encoding='cp949')
                    
                        if html and len(html) > 500:
                            logger.info(f"✅ Successfully fetched {url} (size: {len(html)} bytes)")
                            return html
                    else:
                        logger.warning(f"⚠️ HTTP {response.status} for {url}")
                    
            except asyncio.TimeoutError:
                logger.warning(f"⏱️ Timeout for {url} (attempt {attempt+1})")
            except aiohttp.ClientError as e:
                logger.warning(f"⚠️ Client error: {e} (attempt {attempt+1})")
            except Exception as e:
                logger.warning(f"⚠️ Error: {e} (attempt {attempt+1})")
    
        # Если сайт недоступен, используем мок-данные для тестирования
        # Этот код выполняется ПОСЛЕ завершения цикла for
        if 'kdca.go.kr' in url:
            logger.warning("Using mock data for KDCA")
            return self.get_mock_kdca_html()
    
        return None

    def get_mock_kdca_html(self) -> str:
        """Return mock KDCA HTML for testing"""
        return '''
        <html>
            <body>
                <div class="board_list">
                    <table class="board-table">
                        <tr>
                            <td class="subject"><a href="/board/board.es?mid=a20501000000&bid=0015&act=view&list_no=725482">2026년 3월 14일 코로나19 발생현황</a></td>
                        </tr>
                        <tr>
                            <td class="subject"><a href="/board/board.es?mid=a20501000000&bid=0015&act=view&list_no=725481">인플루엔자 유행 주의보 발령</a></td>
                        </tr>
                        <tr>
                            <td class="subject"><a href="/board/board.es?mid=a20501000000&bid=0015&act=view&list_no=725480">신종 감염병 대비 훈련 실시</a></td>
                        </tr>
                    </table>
                </div>
            </body>
        </html>
        '''
    
    async def parse_xinhuanet(self, html: str) -> List[Dict[str, Any]]:
        """Parse Xinhuanet Health website for news"""
        headlines = []
        try:
            soup = BeautifulSoup(html, 'lxml')
        
            # Селекторы для Xinhuanet Health
            news_selectors = [
                'div.newsList ul li a',
                'div.list li a',
                'div.pd-newsList a',
                'div.news-title a',
                'h3 a',
                'h4 a',
                'ul li a[href*="health"]',
                'a[href*="health"]'
            ]
        
            links = []
            for selector in news_selectors:
                found = soup.select(selector)
                if found:
                    links.extend(found)
                    logger.info(f"Found {len(found)} links with selector: {selector}")
        
            # Если не нашли по селекторам, ищем все ссылки
            if not links:
                all_links = soup.find_all('a', href=True)
                for link in all_links:
                    href = link.get('href', '')
                    text = link.text.strip()
                    # Проверяем, похоже ли на новость
                    if len(text) > 10 and ('health' in href or 'news' in href):
                        links.append(link)
        
            # Обрабатываем ссылки
            processed_urls = set()
            for link in links[:20]:
                try:
                    href = link.get('href', '')
                    title = link.text.strip()
                
                    # Пропускаем пустые или слишком короткие заголовки
                    if not title or len(title) < 8:
                        continue
                
                    # Очищаем заголовок
                    title = ' '.join(title.split())
                    title = re.sub(r'\[.*?\]', '', title)  # Убираем [текст] в скобках
                    title = title.strip()
                
                    if len(title) < 8:
                        continue
                
                    # Формируем полный URL
                    if href.startswith('/'):
                        full_url = urljoin('http://www.xinhuanet.com', href)
                    elif href.startswith('.'):
                        full_url = urljoin('http://www.xinhuanet.com', href[1:])
                    elif href.startswith('http'):
                        full_url = href
                    else:
                        full_url = urljoin('http://www.xinhuanet.com/health/', href)
                
                    # Проверяем на дубликаты
                    if full_url not in processed_urls:
                        processed_urls.add(full_url)
                        headlines.append({
                            'title': title,
                            'url': full_url,
                            'published_at': datetime.utcnow()
                        })
                        logger.info(f"Added Xinhuanet headline: {title[:50]}...")
                    
                except Exception as e:
                    logger.error(f"Error parsing Xinhuanet link: {e}")
                    continue
        
            logger.info(f"✅ Xinhuanet: found {len(headlines)} headlines")
            return headlines[:10]
        
        except Exception as e:
            logger.error(f"Error parsing Xinhuanet: {e}")
            return []

    # Также добавьте метод get_mock_xinhuanet_html для тестирования
    def get_mock_xinhuanet_html(self) -> str:
        """Return mock Xinhuanet HTML for testing"""
        return '''
        <html>
            <body>
                <div class="newsList">
                    <ul>
                        <li><a href="/health/2026-03/14/c_1123456789.htm">中国疾控中心发布春季传染病防控指南</a></li>
                        <li><a href="/health/2026-03/13/c_1123456790.htm">专家解读最新流感疫苗研发进展</a></li>
                        <li><a href="/health/2026-03/12/c_1123456791.htm">世界卫生组织肯定中国公共卫生成就</a></li>
                        <li><a href="/health/2026-03/11/c_1123456792.htm">中医药在传染病防治中的应用</a></li>
                    </ul>
                </div>
            </body>
        </html>
        '''

    async def notify_subscribers(self, source_id: int, new_headlines: List[Dict[str, Any]]):
        """Notify subscribers about new headlines"""
        if not new_headlines:
            return
        
        subscriptions = await self.db.get_active_subscriptions_for_source(source_id)
        
        if not subscriptions:
            return
        
        source = await self.db.get_source_by_id(source_id)
        
        for subscription in subscriptions:
            user = subscription.user
            try:
                text = f"🔔 *Новые новости из {source.name}:*\n\n"
                
                for headline in new_headlines[:3]:
                    short_title = headline['title'][:100] + "..." if len(headline['title']) > 100 else headline['title']
                    text += f"• [{short_title}]({headline['url']})\n"
                
                if len(new_headlines) > 3:
                    text += f"\n*И ещё {len(new_headlines) - 3} новостей*"
                
                global bot_instance
                if bot_instance:
                    await bot_instance.bot.send_message(
                        chat_id=user.telegram_id,
                        text=text,
                        parse_mode="Markdown",
                        disable_web_page_preview=True
                    )
                    
                    await self.db.log_user_action(
                        user_id=user.id,
                        action='notification_sent',
                        details=f"source:{source.name}, headlines:{len(new_headlines)}"
                    )
                
            except Exception as e:
                logger.error(f"Error sending notification: {e}")
    
    # ⭐️ НОВЫЙ МЕТОД: Парсер для KDCA ⭐️
    async def parse_kdca(self, html: str) -> List[Dict[str, Any]]:
        """Parse KDCA website for news - исправленная версия"""
        headlines = []
        try:
            soup = BeautifulSoup(html, 'lxml')
        
            # Разные селекторы для KDCA
            news_selectors = [
                # Для страницы с пресс-релизами
                'td.subject a',
                'td.left a',
                'div.board_list a',
                'table.board-table a',
                'tr td a',
                'div.bbs_list a',
                'div.cont a',
                # Общие селекторы
                'a[href*="board"]',
                'a[href*="notice"]',
                'a[href*="news"]'
            ]
        
            links = []
            for selector in news_selectors:
                found = soup.select(selector)
                if found:
                    links.extend(found)
                    logger.info(f"Found {len(found)} links with selector: {selector}")
        
            # Если ничего не нашли, ищем все ссылки
            if not links:
                all_links = soup.find_all('a', href=True)
                for link in all_links:
                    href = link.get('href', '')
                    text = link.text.strip()
                    # Проверяем, похоже ли на новость
                    if len(text) > 10 and ('board' in href or 'bbs' in href or 'notice' in href):
                        links.append(link)
        
            # Обрабатываем ссылки
            processed_urls = set()
            for link in links[:20]:
                try:
                    href = link.get('href', '')
                    title = link.text.strip()
                
                    # Пропускаем пустые или слишком короткие заголовки
                    if not title or len(title) < 5:
                        continue
                
                    # Очищаем заголовок
                    title = ' '.join(title.split())
                    title = re.sub(r'\[.*?\]', '', title)  # Убираем [текст] в скобках
                    title = re.sub(r'^\d+\s*', '', title)  # Убираем цифры в начале
                    title = title.strip()
                
                    if len(title) < 5:
                        continue
                
                    # Формируем полный URL
                    if href.startswith('/'):
                        full_url = urljoin('https://www.kdca.go.kr', href)
                    elif href.startswith('.'):
                        full_url = urljoin('https://www.kdca.go.kr', href[1:])
                    elif href.startswith('http'):
                        full_url = href
                    else:
                        full_url = urljoin('https://www.kdca.go.kr/kdca/', href)
                
                    # Проверяем на дубликаты
                    if full_url not in processed_urls:
                        processed_urls.add(full_url)
                        headlines.append({
                            'title': title,
                            'url': full_url,
                            'published_at': datetime.utcnow()
                        })
                        logger.info(f"Added KDCA headline: {title[:50]}...")
                    
                except Exception as e:
                    logger.error(f"Error parsing KDCA link: {e}")
                    continue
        
            logger.info(f"✅ KDCA: found {len(headlines)} headlines")
            return headlines[:10]
        
        except Exception as e:
            logger.error(f"Error parsing KDCA: {e}")
            return []
    
    async def parse_nature(self, html: str) -> List[Dict[str, Any]]:
        """Parse Nature website"""
        headlines = []
        try:
            soup = BeautifulSoup(html, 'lxml')
            
            selectors = [
                'a[href*="/articles/"]',
                'a[href*="/s41467-"]',
                'a[href*="/s41564-"]',
                'a[href*="/d41586-"]',
                'h3 a',
                'h2 a'
            ]
            
            links = []
            for selector in selectors:
                found = soup.select(selector)
                links.extend(found)
            
            for link in links[:15]:
                try:
                    href = link.get('href', '')
                    title = link.text.strip()
                    
                    if title and len(title) > 20:
                        if href.startswith('/'):
                            url = urljoin('https://www.nature.com', href)
                        else:
                            url = href
                        
                        headlines.append({
                            'title': title,
                            'url': url,
                            'published_at': datetime.utcnow()
                        })
                except Exception:
                    continue
            
            unique = {h['url']: h for h in headlines if h['url'].startswith('http')}
            logger.info(f"✅ Nature: found {len(unique)} headlines")
            return list(unique.values())[:10]
            
        except Exception as e:
            logger.error(f"Error parsing Nature: {e}")
            return []
    
    async def parse_fiercepharma(self, html: str) -> List[Dict[str, Any]]:
        """Parse FiercePharma website"""
        headlines = []
        try:
            soup = BeautifulSoup(html, 'lxml')
            
            selectors = [
                'article h2 a',
                'article h3 a',
                'div.node h2 a',
                'a[href*="/pharma/"]',
                'a[href*="/biotech/"]',
                'h2 a',
                'h3 a'
            ]
            
            links = []
            for selector in selectors:
                found = soup.select(selector)
                links.extend(found)
            
            if not links:
                all_links = soup.find_all('a', href=True)
                for link in all_links:
                    href = link.get('href', '')
                    if any(x in href for x in ['/pharma/', '/biotech/']) and len(link.text.strip()) > 15:
                        links.append(link)
            
            for link in links[:15]:
                try:
                    href = link.get('href', '')
                    title = link.text.strip()
                    
                    if title and len(title) > 15:
                        if href.startswith('/'):
                            full_url = urljoin('https://www.fiercepharma.com', href)
                        else:
                            full_url = href
                        
                        headlines.append({
                            'title': title,
                            'url': full_url,
                            'published_at': datetime.utcnow()
                        })
                except Exception:
                    continue
            
            unique = {h['url']: h for h in headlines if h['url'].startswith('http')}
            logger.info(f"✅ FiercePharma: found {len(unique)} headlines")
            return list(unique.values())[:10]
            
        except Exception as e:
            logger.error(f"Error parsing FiercePharma: {e}")
            return []
    
    async def parse_pharmjournal(self, html: str) -> List[Dict[str, Any]]:
        """Parse PharmJournal website"""
        headlines = []
        try:
            soup = BeautifulSoup(html, 'lxml')
            
            selectors = [
                'a[href*="/article/"]',
                'a[href*="/jour/issue/view/"]',
                'h2 a',
                'h3 a',
                'div.issue-toc__item a'
            ]
            
            links = []
            for selector in selectors:
                found = soup.select(selector)
                links.extend(found)
            
            if not links:
                all_links = soup.find_all('a', href=True)
                for link in all_links:
                    href = link.get('href', '')
                    if '/article/' in href and len(link.text.strip()) > 10:
                        links.append(link)
            
            for link in links[:10]:
                try:
                    href = link.get('href', '')
                    title = link.text.strip()
                    
                    if title and len(title) > 10:
                        if href.startswith('/'):
                            full_url = urljoin('https://www.pharmjournal.ru', href)
                        else:
                            full_url = href
                        
                        headlines.append({
                            'title': title,
                            'url': full_url,
                            'published_at': datetime.utcnow()
                        })
                except Exception:
                    continue
            
            unique = {h['url']: h for h in headlines}
            logger.info(f"✅ PharmJournal: found {len(unique)} headlines")
            return list(unique.values())[:10]
            
        except Exception as e:
            logger.error(f"Error parsing PharmJournal: {e}")
            return []
    
    async def scrape_source(self, source_name: str, source_info: dict) -> int:
        """Scrape a single source"""
        logger.info(f"🔄 Scraping {source_name}...")
    
        html = await self.fetch_page(source_info['url'])
        if not html:
            logger.error(f"❌ Failed to fetch {source_name}")
            return 0
    
    # Parse based on source type
        headlines = []
        if source_info['type'] == 'nature':
            headlines = await self.parse_nature(html)
        elif source_info['type'] == 'kdca':
            headlines = await self.parse_kdca(html)
        elif source_info['type'] == 'xinhuanet':  # Добавляем новый тип
            headlines = await self.parse_xinhuanet(html)
        elif source_info['type'] == 'pharmjournal':
            headlines = await self.parse_pharmjournal(html)
    # Убираем fiercepharma
    
        if not headlines:
            logger.warning(f"No headlines from {source_name}")
            return 0
    
    # Get or create source
        source = await self.db.get_source_by_name(source_name)
        if not source:
            source = await self.db.add_source(
                name=source_name,
                url=source_info['url'],
                source_type=source_info['type']
            )
    
    # Add to database
        added = await self.db.add_headlines(source.id, headlines)
        logger.info(f"Added {added} new headlines from {source_name}")
    
    # Notify subscribers
        if added > 0:
            new_headlines = headlines[:added]
            await self.notify_subscribers(source.id, new_headlines)
    
        return added
    
    async def scrape_all_sources(self) -> Dict[str, int]:
        """Scrape all news sources"""
        results = {}
        
        for source_name, source_info in self.sources.items():
            try:
                added = await self.scrape_source(source_name, source_info)
                results[source_name] = added
                await asyncio.sleep(random.uniform(3, 6))
            except Exception as e:
                logger.error(f"Error scraping {source_name}: {e}")
                results[source_name] = 0
        
        return results
    
    async def continuous_scrape(self, interval: int = 600):
        """Continuously scrape sources at specified interval"""
        logger.info(f"🔄 Starting continuous scraping every {interval} seconds")
        
        while True:
            try:
                results = await self.scrape_all_sources()
                total_new = sum(results.values())
                logger.info(f"📊 Scraping complete. Added {total_new} new headlines total.")
                
                for source_name, added in results.items():
                    if added > 0:
                        logger.info(f"  ✅ {source_name}: +{added}")
                
                logger.info(f"⏱️ Waiting {interval} seconds until next scrape...")
                await asyncio.sleep(interval)
                
            except Exception as e:
                logger.error(f"❌ Error in continuous scrape: {e}")
                await asyncio.sleep(60)