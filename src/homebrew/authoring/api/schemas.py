"""Request bodies of the authoring API (responses are plain dicts, built next to the routes)."""

from typing import Literal

from pydantic import BaseModel


class CreateEntry(BaseModel):
    category: str
    draft: dict


class SaveDraft(BaseModel):
    draft: dict
    draft_rev: int


class Sharing(BaseModel):
    visibility: Literal["private", "link"]
    show_author: bool
