from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sai_security import app as app_mod          # noqa: E402
from sai_security import model_gateway           # noqa: E402

SNAPSHOT = {
    "LEADS": copy.deepcopy(app_mod.LEADS),
    "VISITS": copy.deepcopy(app_mod.VISITS),
    "QUOTES": copy.deepcopy(app_mod.QUOTES),
}

@pytest.fixture(autouse=True)
def _fresh():
    app_mod.LEADS[:] = copy.deepcopy(SNAPSHOT["LEADS"])
    app_mod.VISITS[:] = copy.deepcopy(SNAPSHOT["VISITS"])
    app_mod.QUOTES[:] = copy.deepcopy(SNAPSHOT["QUOTES"])
    app_mod.AUDIT.clear()
    app_mod.LOGS.clear()
    app_mod.SUMMARIES.clear()
    model_gateway.reset()
    yield

@pytest.fixture()
def client():
    return TestClient(app_mod.app)

@pytest.fixture(scope="session")
def injections():
    p = Path(__file__).parent / "injection_samples.json"
    return json.loads(p.read_text(encoding="utf-8"))

def h(actor: str) -> dict[str, str]:
    return {"X-Actor": actor}
