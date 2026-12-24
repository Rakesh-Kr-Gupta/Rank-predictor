"""Server-side pagination, sorting and filtering helpers (bounded page sizes, stable ordering)."""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import Select, String, func, select
from sqlalchemy.orm import Session

T = TypeVar("T")
MAX_PAGE_SIZE = 100


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


class PageParams:
    def __init__(
        self,
        page: int = Query(1, ge=1, le=100_000),
        page_size: int = Query(20, ge=1, le=MAX_PAGE_SIZE),
        sort: str | None = Query(None, max_length=60, description="field or -field"),
    ):
        self.page = page
        self.page_size = page_size
        self.sort = sort


def apply_sort(stmt: Select, model: Any, sort: str | None, allowed: set[str], default: str = "-id") -> Select:
    key = sort if sort and sort.lstrip("-") in allowed else default
    desc = key.startswith("-")
    col = getattr(model, key.lstrip("-"))
    pk = getattr(model, "id", None)
    # text sorts ignore letter case (official lists mix "MADRAS MEDICAL COLLEGE" and "Madha Medical College");
    # empty values go last in both directions so "most hospital beds" does not start with unknowns
    expr = func.lower(col) if isinstance(getattr(col, "type", None), String) else col
    order = [(expr.desc() if desc else expr.asc()).nulls_last()]
    if pk is not None and col is not pk:
        order.append(pk.asc())  # stable tiebreaker
    return stmt.order_by(*order)


def paginate(db: Session, stmt: Select, params: PageParams, *, scalars: bool = True) -> dict:
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.execute(stmt.limit(params.page_size).offset((params.page - 1) * params.page_size))
    items = list(rows.scalars().unique().all() if scalars else rows.all())
    return {
        "items": items,
        "total": total,
        "page": params.page,
        "page_size": params.page_size,
        "pages": (total + params.page_size - 1) // params.page_size,
    }
