from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, update, delete, and_, func, desc, text, insert
from contextlib import asynccontextmanager
from sqlalchemy.orm import selectinload, joinedload
from typing import Optional, List, Dict, Any
from datetime import datetime
import logging
import asyncio

from bot.config import DATABASE_URL
from bot.models import Base, User, Source, Headline, Subscription, UserAction

logger = logging.getLogger(__name__)

class Database:
    def __init__(self):
        self.engine = create_async_engine(
            DATABASE_URL,
            echo=False,
            pool_size=20,
            max_overflow=10,
            pool_pre_ping=True,
            pool_recycle=3600,
        )
        self.async_session = sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )
    
    async def create_tables(self):
        """Create all tables"""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    
    @asynccontextmanager
    async def get_session(self):
        """Get database session with timeout"""
        async with self.async_session() as session:
            try:
                # Исправлено: используем text() для явного указания SQL выражения
                await session.execute(text("SET statement_timeout = '30s'"))
                yield session
                await session.commit()
            except Exception as e:
                await session.rollback()
                logger.error(f"Database error: {e}")
                raise
            finally:
                await session.close()
    
    # User methods
    async def get_or_create_user(self, telegram_id: int, **kwargs) -> User:
        """Get existing user or create new one"""
        async with self.get_session() as session:
            result = await session.execute(
                select(User).where(User.telegram_id == telegram_id).with_for_update()
            )
            user = result.scalar_one_or_none()
            
            if not user:
                user = User(
                    telegram_id=telegram_id,
                    username=kwargs.get('username'),
                    first_name=kwargs.get('first_name'),
                    last_name=kwargs.get('last_name')
                )
                session.add(user)
                await session.flush()
                
                # Логируем создание пользователя
                user_action = UserAction(
                    user_id=user.id,
                    action='user_created',
                    details=None
                )
                session.add(user_action)
            else:
                # Логируем вход пользователя
                user_action = UserAction(
                    user_id=user.id,
                    action='user_started',
                    details=None
                )
                session.add(user_action)
            
            return user
    
    async def update_user_settings(self, user_id: int, **kwargs) -> None:
        """Update user settings"""
        async with self.get_session() as session:
            await session.execute(
                update(User)
                .where(User.id == user_id)
                .values(**kwargs)
            )
    
    async def get_user_by_telegram_id(self, telegram_id: int) -> Optional[User]:
        """Get user by telegram ID"""
        async with self.get_session() as session:
            result = await session.execute(
                select(User).where(User.telegram_id == telegram_id)
            )
            return result.scalar_one_or_none()
    
    # Source methods
    async def add_source(self, name: str, url: str, source_type: str) -> Source:
        """Add new news source"""
        async with self.get_session() as session:
            result = await session.execute(
                select(Source).where(Source.name == name).with_for_update()
            )
            source = result.scalar_one_or_none()
            
            if not source:
                source = Source(
                    name=name,
                    url=url,
                    source_type=source_type
                )
                session.add(source)
                await session.flush()
            
            return source
    
    async def get_all_sources(self, active_only: bool = True) -> List[Source]:
        """Get all news sources"""
        async with self.get_session() as session:
            query = select(Source)
            if active_only:
                query = query.where(Source.is_active == True)
            result = await session.execute(query.order_by(Source.name))
            return result.scalars().all()
    
    async def get_source_by_name(self, name: str) -> Optional[Source]:
        """Get source by name"""
        async with self.get_session() as session:
            result = await session.execute(
                select(Source).where(Source.name == name)
            )
            return result.scalar_one_or_none()
    
    async def get_source_by_id(self, source_id: int) -> Optional[Source]:
        """Get source by ID"""
        async with self.get_session() as session:
            result = await session.execute(
                select(Source).where(Source.id == source_id)
            )
            return result.scalar_one_or_none()
    
    # Headline methods
    async def add_headlines(self, source_id: int, headlines: List[Dict[str, Any]]) -> int:
        """Add new headlines to database"""
        added = 0
        async with self.get_session() as session:
            # Получаем существующие URL за один запрос
            urls = [h['url'] for h in headlines]
            if urls:
                result = await session.execute(
                    select(Headline.url).where(
                        and_(
                            Headline.source_id == source_id,
                            Headline.url.in_(urls)
                        )
                    )
                )
                existing_urls = {row[0] for row in result.fetchall()}
            else:
                existing_urls = set()
            
            # Добавляем только новые
            for headline in headlines:
                if headline['url'] not in existing_urls:
                    new_headline = Headline(
                        source_id=source_id,
                        title=headline['title'],
                        url=headline['url'],
                        published_at=headline.get('published_at')
                    )
                    session.add(new_headline)
                    added += 1
            
            if added > 0:
                # Update source last_updated
                await session.execute(
                    update(Source)
                    .where(Source.id == source_id)
                    .values(last_updated=datetime.utcnow())
                )
            
            return added
    
    async def get_recent_headlines(self, source_id: Optional[int] = None, 
                                  limit: int = 10) -> List[Headline]:
        """Get recent headlines with source eagerly loaded"""
        async with self.get_session() as session:
            query = select(Headline).options(joinedload(Headline.source))
            
            if source_id:
                query = query.where(Headline.source_id == source_id)
            
            query = query.order_by(Headline.created_at.desc()).limit(limit)
            
            result = await session.execute(query)
            return result.unique().scalars().all()
    
    async def get_headlines_by_source(self, source_id: int, limit: int = 10) -> List[Headline]:
        """Get headlines for specific source"""
        return await self.get_recent_headlines(source_id, limit)
    
    # Subscription methods
    async def add_subscription(self, user_id: int, source_id: int) -> bool:
        """Add subscription for user"""
        async with self.get_session() as session:
            result = await session.execute(
                select(Subscription).where(
                    and_(
                        Subscription.user_id == user_id,
                        Subscription.source_id == source_id
                    )
                ).with_for_update()
            )
            subscription = result.scalar_one_or_none()
            
            if subscription:
                if not subscription.is_active:
                    subscription.is_active = True
                    await self.log_user_action(user_id, 'subscription_reactivated', 
                                             f"source_id:{source_id}")
                    return True
                return False
            else:
                subscription = Subscription(
                    user_id=user_id,
                    source_id=source_id
                )
                session.add(subscription)
                await self.log_user_action(user_id, 'subscription_added', 
                                         f"source_id:{source_id}")
                return True
    
    async def remove_subscription(self, user_id: int, source_id: int) -> bool:
        """Remove subscription for user"""
        async with self.get_session() as session:
            result = await session.execute(
                select(Subscription).where(
                    and_(
                        Subscription.user_id == user_id,
                        Subscription.source_id == source_id,
                        Subscription.is_active == True
                    )
                ).with_for_update()
            )
            subscription = result.scalar_one_or_none()
            
            if subscription:
                subscription.is_active = False
                await self.log_user_action(user_id, 'subscription_removed', 
                                         f"source_id:{source_id}")
                return True
            return False
    
    async def get_user_subscriptions(self, user_id: int) -> List[Subscription]:
        """Get all active subscriptions for user"""
        async with self.get_session() as session:
            result = await session.execute(
                select(Subscription)
                .where(
                    and_(
                        Subscription.user_id == user_id,
                        Subscription.is_active == True
                    )
                )
                .options(joinedload(Subscription.source))
            )
            return result.scalars().all()
    
    async def get_all_active_subscriptions(self) -> List[Subscription]:
        """Get all active subscriptions for notification"""
        async with self.get_session() as session:
            result = await session.execute(
                select(Subscription)
                .where(Subscription.is_active == True)
                .options(
                    joinedload(Subscription.source),
                    joinedload(Subscription.user)
                )
            )
            return result.scalars().all()
    
    async def get_active_subscriptions_for_source(self, source_id: int) -> List[Subscription]:
        """Get all active subscriptions for a specific source"""
        async with self.get_session() as session:
            result = await session.execute(
                select(Subscription)
                .where(
                    and_(
                        Subscription.source_id == source_id,
                        Subscription.is_active == True
                    )
                )
                .options(joinedload(Subscription.user))
            )
            return result.scalars().all()
    
    async def check_subscription(self, user_id: int, source_id: int) -> bool:
        """Check if user is subscribed to source"""
        async with self.get_session() as session:
            result = await session.execute(
                select(Subscription).where(
                    and_(
                        Subscription.user_id == user_id,
                        Subscription.source_id == source_id,
                        Subscription.is_active == True
                    )
                )
            )
            return result.scalar_one_or_none() is not None
    
    async def get_subscribed_users_for_source(self, source_id: int) -> List[User]:
        """Get all users subscribed to a source"""
        async with self.get_session() as session:
            result = await session.execute(
                select(User)
                .join(Subscription)
                .where(
                    and_(
                        Subscription.source_id == source_id,
                        Subscription.is_active == True,
                        User.is_active == True
                    )
                )
            )
            return result.scalars().all()
    
    # User actions logging
    async def log_user_action(self, user_id: int, action: str, details: str = None):
        """Log user action"""
        async with self.get_session() as session:
            user_action = UserAction(
                user_id=user_id,
                action=action,
                details=details
            )
            session.add(user_action)
    
    async def get_user_actions(self, user_id: int, limit: int = 50) -> List[UserAction]:
        """Get user action history"""
        async with self.get_session() as session:
            result = await session.execute(
                select(UserAction)
                .where(UserAction.user_id == user_id)
                .order_by(UserAction.created_at.desc())
                .limit(limit)
            )
            return result.scalars().all()
    
    # Stats methods
    async def get_source_stats(self, source_id: int) -> Dict[str, Any]:
        """Get statistics for a source"""
        async with self.get_session() as session:
            source = await self.get_source_by_id(source_id)
            
            # Используем count() для эффективного подсчета
            headlines_count = await session.scalar(
                select(func.count(Headline.id))
                .where(Headline.source_id == source_id)
            )
            
            subscribers_count = await session.scalar(
                select(func.count(Subscription.id))
                .where(
                    and_(
                        Subscription.source_id == source_id,
                        Subscription.is_active == True
                    )
                )
            )
            
            return {
                'source_name': source.name if source else 'Unknown',
                'total_headlines': headlines_count or 0,
                'active_subscribers': subscribers_count or 0,
                'last_updated': source.last_updated if source else None
            }
    
    async def get_user_stats(self, user_id: int) -> Dict[str, Any]:
        """Get statistics for a user"""
        async with self.get_session() as session:
            result = await session.execute(
                select(User).where(User.id == user_id)
            )
            user = result.scalar_one_or_none()
            
            subscriptions_count = await session.scalar(
                select(func.count(Subscription.id))
                .where(
                    and_(
                        Subscription.user_id == user_id,
                        Subscription.is_active == True
                    )
                )
            )
            
            actions_count = await session.scalar(
                select(func.count(UserAction.id))
                .where(UserAction.user_id == user_id)
            )
            
            return {
                'username': user.username if user else 'Unknown',
                'subscriptions_count': subscriptions_count or 0,
                'total_actions': actions_count or 0,
                'created_at': user.created_at if user else None
            }
    
    async def get_total_stats(self) -> Dict[str, Any]:
        """Get overall statistics"""
        async with self.get_session() as session:
            total_users = await session.scalar(select(func.count(User.id)))
            active_users = await session.scalar(
                select(func.count(User.id)).where(User.is_active == True)
            )
            total_sources = await session.scalar(select(func.count(Source.id)))
            total_headlines = await session.scalar(select(func.count(Headline.id)))
            total_subscriptions = await session.scalar(
                select(func.count(Subscription.id)).where(Subscription.is_active == True)
            )
            
            return {
                'total_users': total_users or 0,
                'active_users': active_users or 0,
                'total_sources': total_sources or 0,
                'total_headlines': total_headlines or 0,
                'total_active_subscriptions': total_subscriptions or 0
            }