from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from ..runtime import feed

router = APIRouter(prefix="/api/v1/feed", tags=["feed"])


class FeedReadRequest(BaseModel):
    work_ids: list[int] | None = None


@router.get("")
@router.get("/")
def get_feed(refresh: bool = False):
    return feed.get_feed(refresh=refresh)


@router.get("/unread")
def get_unread():
    return feed.unread_count()


@router.post("/read")
def mark_read(payload: FeedReadRequest | None = None):
    return feed.mark_read(payload.work_ids if payload else None)


from typing import Literal

class FeedState(BaseModel):
    account_id: int
    work_id: int
    state: Literal["read","unread","ignore"]


@router.post("/state")
def change_state(payload: FeedState):
    return feed.change_state(payload.account_id,payload.work_id,payload.state)


from pydantic import Field

class RuleRequest(BaseModel):
    action: Literal["read","preview","save","delete"]
    account_id: int
    author_id: int = Field(gt=0)
    enabled: bool = True
    ignore: list[str] = Field(default_factory=list,max_length=100)
    skip_ai: bool = False
    ugoira: bool = False


@router.post("/rule")
def feed_rule(payload: RuleRequest):
    rule=payload.model_dump(exclude={"action","account_id","author_id"})
    rule["ignore"]=[s.strip()[:64] for s in rule["ignore"] if s.strip()]
    return feed.author_rule(payload.account_id,payload.author_id,payload.action,rule)
