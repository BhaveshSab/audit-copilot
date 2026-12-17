"""Demo lexical/hash retrieval and live PostgreSQL FTS + pgvector RRF.
Postgres ts_rank_cd is NOT BM25. The local hash embedder is NOT semantic AI.
"""

import hashlib
import json
import math
import re
from pathlib import Path

import httpx

from .models import Clause

CORPUS = Path(__file__).resolve().parents[1] / "corpus" / "policies.json"


def tokens(text):
    return re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", text.lower())


def local_vector(text, dim=64):
    v = [0.0] * dim
    for t in tokens(text):
        v[int(hashlib.sha256(t.encode()).hexdigest(), 16) % dim] += 1
    n = math.sqrt(sum(x * x for x in v)) or 1
    return [x / n for x in v]


def rrf(lexical, vector, limit=5):
    scores = {}
    for order in (lexical, vector):
        for rank, cid in enumerate(order, 1):
            scores[cid] = scores.get(cid, 0) + 1 / (60 + rank)
    return sorted(scores, key=lambda x: (-scores[x], x))[:limit]


class DemoRetrieval:
    def __init__(self, clauses=None):
        self.clauses = {
            c.id: c
            for c in (
                clauses
                if clauses is not None
                else [Clause(**x) for x in json.loads(CORPUS.read_text())]
            )
        }

    async def search(self, query, limit=5):
        qt = set(tokens(query))
        qv = local_vector(query)
        active = {k: c for k, c in self.clauses.items() if c.active}
        overlap = {
            k: len(qt & set(tokens(c.title + " " + c.text))) / max(len(qt), 1)
            for k, c in active.items()
        }
        # Fixture retrieval is lexical/hash only; relevance is transparent token
        # coverage, not a claim that the hash vector is a semantic embedding.
        lexical = sorted(
            (k for k in active if overlap[k] > 0),
            key=lambda k: (-overlap[k], k),
        )[:20]
        vector = sorted(
            lexical,
            key=lambda k: (
                -sum(
                    a * b
                    for a, b in zip(qv, local_vector(active[k].text), strict=True)
                ),
                k,
            ),
        )
        ids = rrf(lexical, vector, limit)
        return [
            active[k].model_copy(update={"relevance": round(overlap[k], 6)})
            for k in ids
        ]


class OpenAIEmbedder:
    def __init__(self, key, model="text-embedding-3-small", dim=1536):
        if not key:
            raise ValueError("OPENAI_API_KEY required for live semantic embeddings")
        self.key, self.model, self.dim = key, model, dim

    async def embed(self, texts):
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {self.key}"},
                json={"model": self.model, "dimensions": self.dim, "input": texts},
            )
            r.raise_for_status()
            rows = sorted(r.json()["data"], key=lambda x: x["index"])
            if len(rows) != len(texts):
                raise ValueError("Embedding count mismatch")
            vectors = [x["embedding"] for x in rows]
            if any(
                len(v) != self.dim or not all(math.isfinite(x) for x in v)
                for v in vectors
            ):
                raise ValueError("Invalid embedding")
            return vectors


class PgRetrieval:
    def __init__(self, dsn, embedder):
        self.dsn, self.embedder = dsn, embedder

    async def ingest(self, clauses):
        import psycopg

        vectors = await self.embedder.embed([c.title + " " + c.text for c in clauses])
        async with await psycopg.AsyncConnection.connect(self.dsn) as db:
            for c, v in zip(clauses, vectors, strict=True):
                await db.execute(
                    """INSERT INTO copilot_clause(id,title,body,source,version,active,embedding_model,embedding)
                  VALUES(%s,%s,%s,%s,%s,%s,%s,%s::vector)
                  ON CONFLICT(id) DO UPDATE SET title=excluded.title,body=excluded.body,source=excluded.source,
                  version=excluded.version,active=excluded.active,embedding_model=excluded.embedding_model,embedding=excluded.embedding""",
                    (
                        c.id,
                        c.title,
                        c.text,
                        c.source,
                        c.version,
                        c.active,
                        self.embedder.model,
                        json.dumps(v),
                    ),
                )

    async def search(self, query, limit=5):
        import psycopg
        from psycopg.rows import dict_row

        v = (await self.embedder.embed([query]))[0]
        async with await psycopg.AsyncConnection.connect(
            self.dsn, row_factory=dict_row
        ) as db:
            # Both ranked lists exclude retired clauses and use the configured model.
            lex = await (
                await db.execute(
                    """SELECT id FROM copilot_clause
                WHERE active AND embedding_model=%s AND search @@ plainto_tsquery('english',%s)
                ORDER BY ts_rank_cd(search,plainto_tsquery('english',%s)) DESC,id LIMIT 20""",
                    (self.embedder.model, query, query),
                )
            ).fetchall()
            vec = await (
                await db.execute(
                    """SELECT id FROM copilot_clause WHERE active AND embedding_model=%s
                ORDER BY embedding <=> %s::vector,id LIMIT 20""",
                    (self.embedder.model, json.dumps(v)),
                )
            ).fetchall()
            ids = rrf([x["id"] for x in lex], [x["id"] for x in vec], limit)
            if not ids:
                return []
            rows = await (
                await db.execute(
                    """SELECT id,title,body AS text,source,version,active,
                         GREATEST(0,LEAST(1,1-(embedding <=> %s::vector))) AS semantic_score
                       FROM copilot_clause
                       WHERE id=ANY(%s) AND active AND embedding_model=%s""",
                    (json.dumps(v), ids, self.embedder.model),
                )
            ).fetchall()
            qtokens = set(tokens(query))
            byid = {}
            for row in rows:
                coverage = len(
                    qtokens & set(tokens(row["title"] + " " + row["text"]))
                ) / max(len(qtokens), 1)
                score = 0.7 * coverage + 0.3 * float(row.pop("semantic_score"))
                byid[row["id"]] = Clause(**row, relevance=round(score, 6))
            return [byid[k] for k in ids if k in byid]
