"""依赖装配：字典 / 对象 / 文件三个外部系统的桩实例挂在 app.state 上。"""
from __future__ import annotations

from fastapi import Request


def get_taxonomy(request: Request):
    return request.app.state.taxonomy


def get_objects(request: Request):
    return request.app.state.objects


def get_storage(request: Request):
    return request.app.state.storage


def get_actor(request: Request) -> str:
    """S2-IAM 桩：真实环境取网关注入的执行人 id。"""
    return request.headers.get("X-Actor-Id", "u_demo")
