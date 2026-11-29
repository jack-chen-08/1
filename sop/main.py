"""FastAPI 应用入口。"""
from __future__ import annotations

from fastapi import FastAPI

from .api import router
from .db import init_db
from .objects import ObjectStore, RefObject
from .storage import FileStore
from .taxonomy import DictEntry, TaxonomyStore


def _seed_taxonomy() -> TaxonomyStore:
    tax = TaxonomyStore()
    for v, label in [("mfg", "制造业"), ("retail", "零售"), ("logistics", "物流")]:
        tax.add("industry", DictEntry(v, label))
    tax.add("industry", DictEntry("mining", "采矿（已停用）", status="disabled"))
    for v, label in [("ai", "人工智能"), ("esg", "ESG")]:
        tax.add("interest", DictEntry(v, label))
    tax.add("interest", DictEntry("metaverse", "元宇宙（已停用）", status="disabled"))
    return tax


def create_app() -> FastAPI:
    app = FastAPI(title="SOP 步骤输出表单", version="1.0.0")
    app.state.taxonomy = _seed_taxonomy()
    app.state.objects = ObjectStore([
        RefObject("company", "c_001", "示范科技（虚构）"),
        RefObject("company", "c_002", "示范物流（虚构）", visible_to={"u_demo"}),
        RefObject("company", "c_secret", "不可见企业（虚构）", visible_to={"u_other"}),
        RefObject("contact", "p_001", "张三（虚构）"),
        RefObject("activity", "a_001", "春季对接会（虚构）"),
        RefObject("opportunity", "o_001", "商机 A（虚构）"),
    ])
    app.state.storage = FileStore()
    app.include_router(router)

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
init_db()
