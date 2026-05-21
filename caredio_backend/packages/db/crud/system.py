# packages/db/crud/system.py

from typing import Optional
from sqlalchemy.orm import Session
from ..models.system import Config


def get_config(db: Session, model_id: int) -> Optional[Config]:
    return db.query(Config).filter(Config.model_id == model_id).first()


def get_latest_config(db: Session) -> Optional[Config]:
    return db.query(Config).order_by(Config.id.desc()).first()
