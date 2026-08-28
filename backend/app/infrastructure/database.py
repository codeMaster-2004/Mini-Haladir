from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


class DecisionRow(Base):
    __tablename__ = "decisions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    action: Mapped[str] = mapped_column(String(32))
    disruption_summary: Mapped[str] = mapped_column(Text)
    expected_late: Mapped[int] = mapped_column(Integer)
    actual_late: Mapped[int] = mapped_column(Integer)
    expected_sla: Mapped[float] = mapped_column(Float)
    actual_sla: Mapped[float] = mapped_column(Float)
    movement: Mapped[int] = mapped_column(Integer)
    objective_score: Mapped[float] = mapped_column(Float)
    payload: Mapped[dict] = mapped_column(JSON)


class LearnedRuleRow(Base):
    __tablename__ = "learned_rules"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), default="proposed")
    payload: Mapped[dict] = mapped_column(JSON)


def _engine_url() -> str:
    url = settings.database_url
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


engine = create_engine(_engine_url(), future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    Base.metadata.create_all(engine)
