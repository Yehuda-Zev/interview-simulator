import os, uuid
from datetime import datetime, timezone
from sqlalchemy import (create_engine, String, Text, ForeignKey, JSON, LargeBinary, DateTime)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, relationship, deferred

url = os.environ.get("DATABASE_URL", "sqlite:///local.db")
for prefix in ("postgres://", "postgresql://"):
    if url.startswith(prefix):
        url = "postgresql+psycopg://" + url[len(prefix):]
engine = create_engine(url, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)

def now():
    return datetime.now(timezone.utc)

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    sub: Mapped[str] = mapped_column(String(64), unique=True)
    email: Mapped[str] = mapped_column(String(320))
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default="user")
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

class Interview(Base):
    __tablename__ = "interviews"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    target_role: Mapped[str] = mapped_column(String(100), default="")
    length: Mapped[int]
    questions: Mapped[list] = mapped_column(JSON, default=list)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # "ended early" until proven otherwise, so a closed tab is recorded correctly
    status: Mapped[str] = mapped_column(String(20), default="ended early")
    deleted: Mapped[bool] = mapped_column(default=False)
    report: Mapped[dict | None] = mapped_column(JSON)
    rating: Mapped[int | None]
    comment: Mapped[str | None] = mapped_column(Text)
    user: Mapped[User] = relationship()
    turns: Mapped[list["Turn"]] = relationship(order_by="Turn.seq")

class Turn(Base):
    __tablename__ = "turns"
    id: Mapped[int] = mapped_column(primary_key=True)
    interview_id: Mapped[str] = mapped_column(ForeignKey("interviews.id"), index=True)
    seq: Mapped[int]
    main_index: Mapped[int]
    followup: Mapped[int] = mapped_column(default=0)
    question: Mapped[str] = mapped_column(Text)
    transcript: Mapped[str | None] = mapped_column(Text)
    words: Mapped[list | None] = mapped_column(JSON)
    audio = deferred(mapped_column(LargeBinary, nullable=True))
    mime: Mapped[str | None] = mapped_column(String(80))
    time_to_start: Mapped[float | None]
    duration: Mapped[float | None]

class VoiceSample(Base):
    __tablename__ = "voice_samples"
    interview_id: Mapped[str] = mapped_column(ForeignKey("interviews.id"), primary_key=True)
    audio: Mapped[bytes] = mapped_column(LargeBinary)
    mime: Mapped[str] = mapped_column(String(80))

class Ignored(Base):
    """Words left out of an answer because they were another voice."""
    __tablename__ = "ignored_speech"
    turn_id: Mapped[int] = mapped_column(ForeignKey("turns.id"), primary_key=True)
    text: Mapped[str] = mapped_column(Text)

class AILog(Base):
    __tablename__ = "ai_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    interview_id: Mapped[str] = mapped_column(String(32), index=True)
    step: Mapped[str] = mapped_column(String(30))
    prompt_version: Mapped[str] = mapped_column(String(10))
    model: Mapped[str] = mapped_column(String(60))
    input: Mapped[str] = mapped_column(Text)
    output: Mapped[str] = mapped_column(Text, default="")
    ms: Mapped[int] = mapped_column(default=0)
    cost: Mapped[float] = mapped_column(default=0.0)
    error: Mapped[str | None] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

Base.metadata.create_all(engine)
engine.dispose()    # don't share a connection with forked workers
