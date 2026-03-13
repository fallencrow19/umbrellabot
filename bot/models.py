from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, BigInteger, Text, UniqueConstraint, Index
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

Base = declarative_base()

class User(Base):
    __tablename__ = 'users'
    
    id = Column(Integer, primary_key=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False)
    username = Column(String(255))
    first_name = Column(String(255))
    last_name = Column(String(255))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    is_active = Column(Boolean, default=True)
    
    # Настройки пользователя
    default_source = Column(String(255), nullable=True)
    headlines_per_request = Column(Integer, default=5)
    
    # Relationships
    subscriptions = relationship("Subscription", back_populates="user", cascade="all, delete-orphan")
    actions = relationship("UserAction", back_populates="user", cascade="all, delete-orphan")
    
    # Indexes
    __table_args__ = (
        Index('ix_users_telegram_id', 'telegram_id'),
        Index('ix_users_is_active', 'is_active'),
    )


class Source(Base):
    __tablename__ = 'sources'
    
    id = Column(Integer, primary_key=True)
    name = Column(String(255), unique=True, nullable=False)
    url = Column(String(500), nullable=False)
    source_type = Column(String(50), nullable=False)
    is_active = Column(Boolean, default=True)
    last_updated = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    headlines = relationship("Headline", back_populates="source", cascade="all, delete-orphan")
    subscriptions = relationship("Subscription", back_populates="source", cascade="all, delete-orphan")
    
    # Indexes
    __table_args__ = (
        Index('ix_sources_name', 'name'),
        Index('ix_sources_is_active', 'is_active'),
    )


class Headline(Base):
    __tablename__ = 'headlines'
    
    id = Column(Integer, primary_key=True)
    source_id = Column(Integer, ForeignKey('sources.id', ondelete='CASCADE'), nullable=False)
    title = Column(Text, nullable=False)
    url = Column(String(500), nullable=False)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    source = relationship("Source", back_populates="headlines")
    
    # Indexes for better performance
    __table_args__ = (
        Index('ix_headlines_source_id_created_at', 'source_id', 'created_at'),
        Index('ix_headlines_url', 'url'),
        Index('ix_headlines_created_at', 'created_at'),
    )


class Subscription(Base):
    __tablename__ = 'subscriptions'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    source_id = Column(Integer, ForeignKey('sources.id', ondelete='CASCADE'), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    is_active = Column(Boolean, default=True)
    
    # Relationships
    user = relationship("User", back_populates="subscriptions")
    source = relationship("Source", back_populates="subscriptions")
    
    # Indexes and constraints
    __table_args__ = (
        UniqueConstraint('user_id', 'source_id', name='unique_user_source'),
        Index('ix_subscriptions_user_id_active', 'user_id', 'is_active'),
        Index('ix_subscriptions_source_id_active', 'source_id', 'is_active'),
    )


class UserAction(Base):
    __tablename__ = 'user_actions'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    action = Column(String(100), nullable=False)
    details = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    user = relationship("User", back_populates="actions")
    
    # Indexes
    __table_args__ = (
        Index('ix_user_actions_user_id_created_at', 'user_id', 'created_at'),
    )