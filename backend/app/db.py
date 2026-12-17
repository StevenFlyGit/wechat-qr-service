from fastapi import Request
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session

from .config import Settings
from .models import Base


def initialize(settings: Settings):
    (settings.data_dir / "uploads").mkdir(parents=True, exist_ok=True)
    engine = create_engine(URL.create("sqlite", database=str(settings.data_dir / "app.db")))
    try:
        Base.metadata.create_all(engine)
    except Exception:
        engine.dispose()
        raise
    return engine


def session(request: Request):
    with Session(request.app.state.engine, expire_on_commit=False) as db:
        yield db
