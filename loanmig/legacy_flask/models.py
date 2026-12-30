from __future__ import annotations

from sqlalchemy import Column, Date, DateTime, Integer, String, Text

from .database import Base


class Book(Base):
    __tablename__ = "books"

    id = Column(Integer, primary_key=True)
    isbn = Column(String(32), nullable=False, unique=True)
    title = Column(Text, nullable=False)
    author = Column(Text, nullable=False)
    category = Column(String(32), nullable=False)
    publisher = Column(Text, nullable=False)
    published_year = Column(Integer, nullable=False)
    description = Column(Text, nullable=False)
    total_copies = Column(Integer, nullable=False)
    available_copies = Column(Integer, nullable=False)


class Reader(Base):
    __tablename__ = "readers"

    id = Column(Integer, primary_key=True)
    card_no = Column(String(32), nullable=False, unique=True)
    name = Column(String(128), nullable=False)
    reader_type = Column(String(16), nullable=False)
    role = Column(String(16), nullable=False, default="reader")
    pin_hash = Column(String(64), nullable=False)


class Loan(Base):
    __tablename__ = "loans"

    id = Column(Integer, primary_key=True)
    book_id = Column(Integer, nullable=False, index=True)
    reader_id = Column(Integer, nullable=False, index=True)
    status = Column(String(16), nullable=False, index=True)
    borrowed_at = Column(Date, nullable=True)
    due_at = Column(Date, nullable=True)
    returned_at = Column(Date, nullable=True)
    reserved_at = Column(Date, nullable=True)
    renewed_count = Column(Integer, nullable=False, default=0)
    fine_cents = Column(Integer, nullable=False, default=0)


class SessionRecord(Base):
    __tablename__ = "sessions"

    id = Column(String(64), primary_key=True)
    reader_id = Column(Integer, nullable=False)
    role = Column(String(16), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
