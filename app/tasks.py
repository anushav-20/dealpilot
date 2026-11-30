from celery import Celery

from .config import settings
from .db import SessionLocal
from .executors import from_settings
from .models import Lead
from .service import run_lead

celery = Celery("dealpilot", broker=settings.redis_url, backend=settings.redis_url)


@celery.task(name="dealpilot.run_lead")
def run_lead_task(lead_id: int):
    with SessionLocal() as db:
        run = run_lead(db, db.get(Lead, lead_id), notifier=from_settings().slack)
        return {"run_id": run.id, "status": run.status}
