from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

WikiEntityType = Literal["project", "goal", "task"]


class WikiTreeNodeOut(BaseModel):
    name: str
    path: str
    type: Literal["folder", "file"]
    title: str | None = None
    is_daily: bool = False
    daily_date: date | None = None
    updated_at: datetime | None = None
    children: list[WikiTreeNodeOut] = Field(default_factory=list)


class WikiNoteSummaryOut(BaseModel):
    path: str
    title: str
    is_daily: bool
    daily_date: date | None = None
    tags: list[str] = Field(default_factory=list)
    updated_at: datetime


class WikiTreeOut(BaseModel):
    today_daily_path: str
    tree: list[WikiTreeNodeOut] = Field(default_factory=list)
    notes: list[WikiNoteSummaryOut] = Field(default_factory=list)


class WikiBacklinkOut(BaseModel):
    path: str
    title: str


class WikiEntityLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    note_path: str
    entity_type: WikiEntityType
    entity_id: uuid.UUID
    entity_title: str | None = None
    created_at: datetime


class WikiNoteOut(BaseModel):
    path: str
    title: str
    content: str
    etag: str
    is_daily: bool
    daily_date: date | None = None
    is_today_daily: bool
    wikilinks: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    backlinks: list[WikiBacklinkOut] = Field(default_factory=list)
    entity_links: list[WikiEntityLinkOut] = Field(default_factory=list)
    toggled_task_ids: list[uuid.UUID] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class WikiNoteCreateIn(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)
    content: str = ""


class WikiNoteSaveIn(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)
    content: str
    expected_etag: str | None = None


class WikiMoveIn(BaseModel):
    source_path: str = Field(..., min_length=1, max_length=500)
    destination_path: str = Field(..., min_length=1, max_length=500)
    update_wikilinks: bool = True


class WikiFolderCreateIn(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)


class WikiFolderMoveIn(BaseModel):
    source_path: str = Field(..., min_length=1, max_length=500)
    destination_path: str = Field(..., min_length=1, max_length=500)
    update_wikilinks: bool = True


class WikiFolderOut(BaseModel):
    path: str
    name: str


class WikiEntityLinkCreateIn(BaseModel):
    note_path: str = Field(..., min_length=1, max_length=500)
    entity_type: WikiEntityType
    entity_id: uuid.UUID


class WikiLinkedNoteOut(BaseModel):
    link_id: uuid.UUID
    note_path: str
    note_title: str
    is_daily: bool
    daily_date: date | None = None
    updated_at: datetime
