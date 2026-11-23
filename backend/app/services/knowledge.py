"""Knowledge base for the AI mentor (RAG). Chunks come only from archived source documents and
published articles. Source-document chunks become authoritative only after a data admin approves them.
Retrieval: PostgreSQL full-text search (keyword) ranked by ts_rank; vector search can be added via pgvector."""
from __future__ import annotations

import re

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import BlogPost, KnowledgeChunk, SourceDocument

CHUNK_CHARS = 1200
OVERLAP = 150


def chunk_text(text: str) -> list[str]:
    text = re.sub(r"[ \t]+", " ", text).strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        if len(cur) + len(p) + 1 <= CHUNK_CHARS:
            cur = f"{cur}\n{p}" if cur else p
            continue
        if cur:
            chunks.append(cur)
        while len(p) > CHUNK_CHARS:
            chunks.append(p[:CHUNK_CHARS])
            p = p[CHUNK_CHARS - OVERLAP :]
        cur = p
    if cur:
        chunks.append(cur)
    return chunks


def index_source_document(db: Session, source_document_id: int, *, authoritative: bool = False, approver_id: int | None = None) -> int:
    doc = db.get(SourceDocument, source_document_id)
    if not doc or not doc.extracted_text:
        return 0
    db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.source_document_id == doc.id))
    chunks = chunk_text(doc.extracted_text)
    for i, c in enumerate(chunks):
        db.add(KnowledgeChunk(source_document_id=doc.id, title=doc.title, chunk_index=i, text=c, tsv=func.to_tsvector("simple", c),
                              data_year=doc.data_year, is_authoritative=authoritative, approved_by_id=approver_id))
    return len(chunks)


def index_article(db: Session, post: BlogPost) -> int:
    db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.article_id == post.id))
    if post.status != "published" or post.deleted_at is not None:
        return 0
    chunks = chunk_text(post.body_md)
    for i, c in enumerate(chunks):
        db.add(KnowledgeChunk(article_id=post.id, title=post.title, chunk_index=i, text=c, tsv=func.to_tsvector("simple", c), is_authoritative=False))
    return len(chunks)


def search(db: Session, query: str, limit: int = 5, authoritative_only: bool = False) -> list[dict]:
    q = func.plainto_tsquery("simple", query)
    rank = func.ts_rank(KnowledgeChunk.tsv, q)
    stmt = select(KnowledgeChunk, rank.label("score")).where(KnowledgeChunk.tsv.op("@@")(q))
    if authoritative_only:
        stmt = stmt.where(KnowledgeChunk.is_authoritative.is_(True))
    rows = db.execute(stmt.order_by(rank.desc()).limit(limit)).all()
    out = []
    for ch, score in rows:
        src = db.get(SourceDocument, ch.source_document_id) if ch.source_document_id else None
        out.append({"title": ch.title, "text": ch.text[:1200], "score": round(float(score), 4), "authoritative": ch.is_authoritative,
                    "source_url": src.url if src else None, "data_year": ch.data_year,
                    "published": src.publication_date.isoformat() if src and src.publication_date else None,
                    "kind": "official_document" if src else "article"})
    return out
