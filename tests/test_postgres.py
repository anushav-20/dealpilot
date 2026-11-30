"""Runs only when TEST_POSTGRES_URL points at a PostgreSQL server (CI starts one)."""
import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

URL = os.getenv("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_POSTGRES_URL not set")


@pytest.fixture()
def pg():
    from app.db import Base, init_db
    eng = create_engine(URL)
    Base.metadata.drop_all(eng)
    init_db(eng)
    s = sessionmaker(bind=eng, expire_on_commit=False)()
    yield s
    s.close()
    Base.metadata.drop_all(eng)


def test_full_agent_run_and_approval_on_postgres(pg):
    from app.approvals import decide
    from app.models import Approval, Lead, Step
    from app.service import run_lead
    lead = Lead(company="Acme", domain="acme.com", industry="SaaS", employees=200, funding_usd=20e6,
                contact_name="Dana", contact_email="dana@acme.com", contact_title="CTO", signals=["hiring 12"])
    pg.add(lead); pg.commit()
    run = run_lead(pg, lead)
    assert run.status == "awaiting_approval" and pg.query(Step).filter_by(run_id=run.id).count() == 5
    for ap in pg.query(Approval).order_by(Approval.id).all():
        decide(pg, ap, True, reviewer="ci")
    assert pg.get(type(run), run.id).status == "completed"
