"""Demo lexical/hash retrieval and live PostgreSQL FTS + pgvector RRF.
Postgres ts_rank_cd is NOT BM25. The local hash embedder is NOT semantic AI.
"""

import asyncio
import hashlib
import json
import logging
import math
import os
import re
import time
from datetime import date
from pathlib import Path

import httpx

from .config import DEFAULT_EMBEDDING_MODELS
from .models import Clause
from .providers import embedding_cost_for, estimated_embedding_cost

CORPUS = Path(__file__).resolve().parents[1] / "corpus" / "policies.json"


def tokens(text):
    return re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", text.lower())


STOPWORDS = frozenset(
    "a an and are as at be by do does for from has have in is it its of on or "
    "should that the this to was were what when where which who will with".split()
)


def _content_tokens(text):
    return {t for t in tokens(text) if t not in STOPWORDS}


def local_vector(text, dim=64):
    v = [0.0] * dim
    for t in tokens(text):
        v[int(hashlib.sha256(t.encode()).hexdigest(), 16) % dim] += 1
    n = math.sqrt(sum(x * x for x in v)) or 1
    return [x / n for x in v]


def _weighted_vector(text, idf, dim=64):
    v = [0.0] * dim
    for t in tokens(text):
        if t in STOPWORDS:
            continue
        v[int(hashlib.sha256(t.encode()).hexdigest(), 16) % dim] += idf.get(t, 1.0)
    n = math.sqrt(sum(x * x for x in v)) or 1
    return [x / n for x in v]


def rrf(lexical, vector, limit=5):
    scores = {}
    for order in (lexical, vector):
        for rank, cid in enumerate(order, 1):
            scores[cid] = scores.get(cid, 0) + 1 / (60 + rank)
    return sorted(scores, key=lambda x: (-scores[x], x))[:limit]


log = logging.getLogger(__name__)
CLAUSE_METADATA_FIELDS = {"department", "jurisdiction", "effective_from", "effective_to"}


def _audit_date(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def filter_applicable_clauses(clauses, policy_context):
    """Fail closed on missing scope/date metadata; return eligible clauses + reasons."""
    context = policy_context or {}
    required_context = {"department", "jurisdiction", "audit_date"}
    missing_context = sorted(
        key for key in required_context if not isinstance(context.get(key), str) or not context[key]
    )
    audit_date = _audit_date(context.get("audit_date"))
    if audit_date is None and "audit_date" not in missing_context:
        missing_context.append("audit_date")
    excluded = []
    if missing_context:
        for field in sorted(set(missing_context)):
            log.warning("policy_retrieval_excluded reason=missing_audit_context field=%s", field)
        return [], {
            "missing_context_fields": sorted(set(missing_context)),
            "excluded": [],
            "reason": "missing_audit_context",
        }

    applicable = []
    for clause in clauses:
        missing = sorted(CLAUSE_METADATA_FIELDS - clause.model_fields_set)
        missing += [
            key for key in ("department", "jurisdiction", "effective_from")
            if getattr(clause, key) in (None, "")
        ]
        if missing:
            reason = "missing_clause_metadata"
            log.warning(
                "policy_retrieval_excluded clause_id=%s reason=%s fields=%s",
                clause.id,
                reason,
                ",".join(sorted(set(missing))),
            )
            excluded.append({"clause_id": clause.id, "reason": reason, "fields": sorted(set(missing))})
            continue
        start = _audit_date(clause.effective_from)
        end = _audit_date(clause.effective_to) if clause.effective_to is not None else None
        if start is None or (clause.effective_to is not None and end is None):
            reason = "invalid_effective_date"
        elif clause.department != "ALL" and clause.department != context["department"]:
            reason = "department_mismatch"
        elif clause.jurisdiction != "ALL" and clause.jurisdiction != context["jurisdiction"]:
            reason = "jurisdiction_mismatch"
        elif audit_date < start:
            reason = "not_yet_effective"
        elif end is not None and audit_date > end:
            reason = "expired"
        else:
            applicable.append(clause)
            continue
        log.warning("policy_retrieval_excluded clause_id=%s reason=%s", clause.id, reason)
        excluded.append({"clause_id": clause.id, "reason": reason})
    return applicable, {"missing_context_fields": [], "excluded": excluded, "reason": None}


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

    async def search(self, query, limit=5, *, policy_context=None):
        clauses, _ = await self.search_with_diagnostics(query, limit, policy_context=policy_context)
        return clauses

    async def search_with_diagnostics(self, query, limit=5, *, policy_context=None):
        active_list = [c for c in self.clauses.values() if c.active]
        active_list, diagnostics = filter_applicable_clauses(active_list, policy_context)
        active = {c.id: c for c in active_list}
        if not active:
            return [], diagnostics
        qt = set(tokens(query))
        # Reported relevance stays plain token coverage so the refusal threshold
        # keeps its calibration. IDF weighting is used only for ranking.
        overlap = {
            k: len(qt & set(tokens(c.title + " " + c.text))) / max(len(qt), 1)
            for k, c in active.items()
        }
        doc_content = {
            k: _content_tokens(c.title + " " + c.text) for k, c in active.items()
        }
        df = {}
        for toks in doc_content.values():
            for t in toks:
                df[t] = df.get(t, 0) + 1
        n = len(active)
        idf = {t: math.log((n + 1) / (count + 1)) + 1 for t, count in df.items()}
        q_content = _content_tokens(query)
        total = sum(idf.get(t, 1.0) for t in q_content)
        idf_score = {
            k: (
                sum(idf.get(t, 1.0) for t in q_content & toks) / total
                if total
                else 0.0
            )
            for k, toks in doc_content.items()
        }
        # Fixture retrieval is IDF-weighted lexical coverage plus a hash-vector
        # cosine; it is not semantic AI. Common words are down-weighted and
        # title tokens are included in both rankings.
        lexical = sorted(
            (k for k in active if overlap[k] > 0),
            key=lambda k: (-idf_score[k], k),
        )[:20]
        qv = _weighted_vector(query, idf)
        vectors = {
            k: _weighted_vector(active[k].title + " " + active[k].text, idf)
            for k in lexical
        }
        vector = sorted(
            lexical,
            key=lambda k: (
                -sum(a * b for a, b in zip(qv, vectors[k], strict=True)),
                k,
            ),
        )
        ids = rrf(lexical, vector, limit)
        return (
            [
                active[k].model_copy(update={"relevance": round(overlap[k], 6)})
                for k in ids
            ],
            diagnostics,
        )


class EmbeddingProviderError(RuntimeError):
    """Safe provider failure without response bodies, URLs or keys."""


class OpenAIEmbedder:
    provider = "openai"

    def __init__(
        self,
        key,
        model="text-embedding-3-small",
        dim=1536,
        transport=None,
        spend_limiter=None,
    ):
        if not key:
            raise ValueError("OPENAI_API_KEY required for live semantic embeddings")
        self.key, self.model, self.dim = key, model, dim
        self.transport = transport
        self.spend_limiter = spend_limiter
        self.usage = []

    async def embed(self, texts, *, task_type=None):
        if not texts:
            return []
        reservation = None
        if self.spend_limiter is not None:
            estimate = estimated_embedding_cost(self.provider, texts)
            reservation = await self.spend_limiter.reserve_daily_spend(estimate)
        reserved_usd = reservation.micro_usd / 1_000_000 if reservation else None
        start = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=30, transport=self.transport) as c:
                r = await c.post(
                    "https://api.openai.com/v1/embeddings",
                    headers={"Authorization": f"Bearer {self.key}"},
                    json={"model": self.model, "dimensions": self.dim, "input": texts},
                )
                r.raise_for_status()
                data = r.json()
            rows = sorted(data["data"], key=lambda x: x["index"])
            if len(rows) != len(texts):
                raise ValueError("Embedding count mismatch")
            vectors = [x["embedding"] for x in rows]
            if any(
                len(v) != self.dim or not all(math.isfinite(x) for x in v)
                for v in vectors
            ):
                raise ValueError("Invalid embedding")
        except httpx.HTTPStatusError as e:
            if reservation is not None:
                await self.spend_limiter.settle_daily_spend(reservation, None)
            self.usage.append(
                {
                    "provider": self.provider,
                    "model": self.model,
                    "outcome": "http_error",
                    "status": e.response.status_code,
                    "seconds": time.monotonic() - start,
                    "tokens": None,
                    "cost_usd": None,
                    "reserved_cost_usd": reserved_usd,
                    "cap_charged_usd": reserved_usd,
                }
            )
            raise
        except Exception:
            if reservation is not None:
                await self.spend_limiter.settle_daily_spend(reservation, None)
            self.usage.append(
                {
                    "provider": self.provider,
                    "model": self.model,
                    "outcome": "error",
                    "seconds": time.monotonic() - start,
                    "tokens": None,
                    "cost_usd": None,
                    "reserved_cost_usd": reserved_usd,
                    "cap_charged_usd": reserved_usd,
                }
            )
            raise
        usage = data.get("usage") if isinstance(data, dict) else None
        usage = usage if isinstance(usage, dict) else {}
        actual = embedding_cost_for(self.provider, usage)
        if reservation is not None:
            await self.spend_limiter.settle_daily_spend(reservation, actual)
        self.usage.append(
            {
                "provider": self.provider,
                "model": self.model,
                "outcome": "response_received",
                "seconds": time.monotonic() - start,
                "tokens": usage or None,
                "cost_usd": actual,
                "reserved_cost_usd": reserved_usd,
                "cap_charged_usd": actual if actual is not None else reserved_usd,
            }
        )
        return vectors


class GeminiEmbedder:
    provider = "gemini"
    _BATCH_SIZE = 100

    def __init__(
        self,
        key,
        model="gemini-embedding-001",
        dim=1536,
        transport=None,
        retry_delay=0.2,
        spend_limiter=None,
    ):
        if not key:
            raise ValueError("GEMINI_API_KEY required for live Gemini embeddings")
        if not isinstance(dim, int) or dim <= 0:
            raise ValueError("Invalid embedding dimension")
        self.key = key
        self.model = model.removeprefix("models/")
        self.dim = dim
        self.transport = transport
        self.retry_delay = retry_delay
        self.spend_limiter = spend_limiter
        self.usage = []

    def _config(self, task_type):
        config = {"outputDimensionality": self.dim}
        if task_type:
            mapped = {
                "document": "RETRIEVAL_DOCUMENT",
                "query": "RETRIEVAL_QUERY",
            }.get(task_type, task_type)
            # gemini-embedding-2 rejects taskType; it uses prompt prefixes.
            if "gemini-embedding-2" not in self.model:
                config["taskType"] = mapped
        return config

    async def embed(self, texts, *, task_type=None):
        if not texts:
            return []
        config = self._config(task_type)
        vectors = []
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:batchEmbedContents"
        )
        async with httpx.AsyncClient(timeout=60, transport=self.transport) as c:
            for start in range(0, len(texts), self._BATCH_SIZE):
                batch = texts[start : start + self._BATCH_SIZE]
                payload = {
                    "requests": [
                        {
                            "model": f"models/{self.model}",
                            "content": {"parts": [{"text": text}]},
                            **config,
                        }
                        for text in batch
                    ]
                }
                for attempt in range(2):
                    reservation = None
                    if self.spend_limiter is not None:
                        estimate = estimated_embedding_cost(self.provider, batch)
                        reservation = await self.spend_limiter.reserve_daily_spend(
                            estimate
                        )
                    reserved_usd = (
                        reservation.micro_usd / 1_000_000 if reservation else None
                    )
                    request_start = time.monotonic()
                    try:
                        response = await c.post(
                            url,
                            headers={"x-goog-api-key": self.key},
                            json=payload,
                        )
                    except (httpx.TimeoutException, httpx.ConnectError):
                        if reservation is not None:
                            await self.spend_limiter.settle_daily_spend(
                                reservation, None
                            )
                        self.usage.append(
                            {
                                "provider": self.provider,
                                "model": self.model,
                                "outcome": "transport_error",
                                "seconds": time.monotonic() - request_start,
                                "tokens": None,
                                "cost_usd": None,
                                "reserved_cost_usd": reserved_usd,
                                "cap_charged_usd": reserved_usd,
                            }
                        )
                        if attempt == 0:
                            await asyncio.sleep(self.retry_delay)
                            continue
                        raise EmbeddingProviderError(
                            "Gemini embedding request timed out or could not connect"
                        ) from None
                    status = response.status_code
                    if status == 429:
                        if reservation is not None:
                            await self.spend_limiter.settle_daily_spend(
                                reservation, None
                            )
                        self.usage.append(
                            {
                                "provider": self.provider,
                                "model": self.model,
                                "outcome": "http_error",
                                "status": status,
                                "seconds": time.monotonic() - request_start,
                                "tokens": None,
                                "cost_usd": None,
                                "reserved_cost_usd": reserved_usd,
                                "cap_charged_usd": reserved_usd,
                            }
                        )
                        raise EmbeddingProviderError(
                            "Gemini embedding request failed with HTTP 429"
                        ) from None
                    if status in {500, 502, 503, 504}:
                        if reservation is not None:
                            await self.spend_limiter.settle_daily_spend(
                                reservation, None
                            )
                        self.usage.append(
                            {
                                "provider": self.provider,
                                "model": self.model,
                                "outcome": "http_error",
                                "status": status,
                                "seconds": time.monotonic() - request_start,
                                "tokens": None,
                                "cost_usd": None,
                                "reserved_cost_usd": reserved_usd,
                                "cap_charged_usd": reserved_usd,
                            }
                        )
                        if attempt == 0:
                            await asyncio.sleep(self.retry_delay)
                            continue
                        raise EmbeddingProviderError(
                            f"Gemini embedding request failed with HTTP {status}"
                        ) from None
                    if status >= 400:
                        if reservation is not None:
                            await self.spend_limiter.settle_daily_spend(
                                reservation, None
                            )
                        self.usage.append(
                            {
                                "provider": self.provider,
                                "model": self.model,
                                "outcome": "http_error",
                                "status": status,
                                "seconds": time.monotonic() - request_start,
                                "tokens": None,
                                "cost_usd": None,
                                "reserved_cost_usd": reserved_usd,
                                "cap_charged_usd": reserved_usd,
                            }
                        )
                        raise EmbeddingProviderError(
                            f"Gemini embedding request failed with HTTP {status}"
                        ) from None
                    try:
                        try:
                            data = response.json()
                        except ValueError:
                            raise ValueError("Invalid embedding response") from None
                        rows = (
                            data.get("embeddings")
                            if isinstance(data, dict)
                            else None
                        )
                        if not isinstance(rows, list) or len(rows) != len(batch):
                            raise ValueError("Embedding count mismatch")
                        batch_vectors = []
                        for row in rows:
                            vector = (
                                row.get("values")
                                if isinstance(row, dict)
                                else None
                            )
                            if (
                                not isinstance(vector, list)
                                or len(vector) != self.dim
                                or not all(
                                    isinstance(x, (int, float))
                                    and not isinstance(x, bool)
                                    and math.isfinite(x)
                                    for x in vector
                                )
                            ):
                                raise ValueError("Invalid embedding")
                            # gemini-embedding-001 needs manual normalization below 3072 dims.
                            norm = math.sqrt(sum(x * x for x in vector))
                            if not math.isfinite(norm) or norm == 0:
                                raise ValueError("Invalid embedding")
                            batch_vectors.append([x / norm for x in vector])
                    except ValueError:
                        if reservation is not None:
                            await self.spend_limiter.settle_daily_spend(
                                reservation, None
                            )
                        self.usage.append(
                            {
                                "provider": self.provider,
                                "model": self.model,
                                "outcome": "invalid_response",
                                "seconds": time.monotonic() - request_start,
                                "tokens": None,
                                "cost_usd": None,
                                "reserved_cost_usd": reserved_usd,
                                "cap_charged_usd": reserved_usd,
                            }
                        )
                        raise
                    usage = data.get("usageMetadata") or data.get("usage") or {}
                    usage = usage if isinstance(usage, dict) else {}
                    actual = embedding_cost_for(self.provider, usage)
                    if reservation is not None:
                        await self.spend_limiter.settle_daily_spend(
                            reservation, actual
                        )
                    self.usage.append(
                        {
                            "provider": self.provider,
                            "model": self.model,
                            "outcome": "response_received",
                            "seconds": time.monotonic() - request_start,
                            "tokens": usage or None,
                            "cost_usd": actual,
                            "reserved_cost_usd": reserved_usd,
                            "cap_charged_usd": actual
                            if actual is not None
                            else reserved_usd,
                            "inputs": len(batch),
                        }
                    )
                    vectors.extend(batch_vectors)
                    break
        return vectors


def make_embedder(settings, transport=None, spend_limiter=None):
    provider = settings.embedding_provider or settings.provider
    model = settings.embedding_model or DEFAULT_EMBEDDING_MODELS.get(provider, "")
    if provider == "openai":
        return OpenAIEmbedder(
            os.getenv("OPENAI_API_KEY", ""),
            model or DEFAULT_EMBEDDING_MODELS["openai"],
            settings.embedding_dim,
            transport=transport,
            spend_limiter=spend_limiter,
        )
    if provider == "gemini":
        return GeminiEmbedder(
            os.getenv("GEMINI_API_KEY", ""),
            model or DEFAULT_EMBEDDING_MODELS["gemini"],
            settings.embedding_dim,
            transport=transport,
            spend_limiter=spend_limiter,
        )
    raise ValueError(f"Unsupported embedding provider {provider}")


class PgRetrieval:
    def __init__(self, dsn, embedder):
        self.dsn, self.embedder = dsn, embedder

    async def ingest(self, clauses):
        import psycopg

        vectors = await self.embedder.embed(
            [c.title + " " + c.text for c in clauses], task_type="document"
        )
        async with await psycopg.AsyncConnection.connect(self.dsn) as db:
            for c, v in zip(clauses, vectors, strict=True):
                await db.execute(
                    """INSERT INTO copilot_clause
                       (id,title,body,source,version,active,department,jurisdiction,
                        effective_from,effective_to,embedding_model,embedding)
                       VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::vector)
                       ON CONFLICT(id) DO UPDATE SET
                       title=excluded.title,body=excluded.body,source=excluded.source,
                       version=excluded.version,active=excluded.active,
                       department=excluded.department,jurisdiction=excluded.jurisdiction,
                       effective_from=excluded.effective_from,effective_to=excluded.effective_to,
                       embedding_model=excluded.embedding_model,embedding=excluded.embedding""",
                    (
                        c.id,
                        c.title,
                        c.text,
                        c.source,
                        c.version,
                        c.active,
                        c.department,
                        c.jurisdiction,
                        c.effective_from,
                        c.effective_to or "9999-12-31",
                        self.embedder.model,
                        json.dumps(v),
                    ),
                )

    async def search(self, query, limit=5, *, policy_context=None):
        clauses, _ = await self.search_with_diagnostics(
            query, limit, policy_context=policy_context
        )
        return clauses

    async def search_with_diagnostics(self, query, limit=5, *, policy_context=None):
        import psycopg
        from psycopg.rows import dict_row

        _, diagnostics = filter_applicable_clauses([], policy_context)
        if diagnostics["missing_context_fields"]:
            return [], diagnostics
        context = policy_context
        audit_day = _audit_date(context["audit_date"]).isoformat()
        v = (await self.embedder.embed([query], task_type="query"))[0]
        scope = """department IS NOT NULL AND jurisdiction IS NOT NULL
                    AND effective_from IS NOT NULL
                    AND (department='ALL' OR department=%s)
                    AND (jurisdiction='ALL' OR jurisdiction=%s)
                    AND effective_from<=%s::date
                    AND effective_to IS NOT NULL AND effective_to>=%s::date"""
        params = (
            context["department"], context["jurisdiction"], audit_day, audit_day
        )
        async with await psycopg.AsyncConnection.connect(
            self.dsn, row_factory=dict_row
        ) as db:
            missing_rows = await (
                await db.execute(
                    """SELECT id, department, jurisdiction, effective_from, effective_to
                       FROM copilot_clause WHERE active AND embedding_model=%s
                       AND (department IS NULL OR jurisdiction IS NULL
                            OR effective_from IS NULL OR effective_to IS NULL) LIMIT 100""",
                    (self.embedder.model,),
                )
            ).fetchall()
            for row in missing_rows:
                missing = [k for k in CLAUSE_METADATA_FIELDS if row[k] is None]
                log.warning(
                    "policy_retrieval_excluded clause_id=%s reason=missing_clause_metadata fields=%s",
                    row["id"], ",".join(sorted(missing)),
                )
                diagnostics["excluded"].append({
                    "clause_id": row["id"], "reason": "missing_clause_metadata", "fields": sorted(missing)
                })

            lex = await (
                await db.execute(
                    f"""SELECT id FROM copilot_clause
                        WHERE active AND embedding_model=%s AND {scope}
                        AND search @@ plainto_tsquery('english',%s)
                        ORDER BY ts_rank_cd(search,plainto_tsquery('english',%s)) DESC,id LIMIT 20""",
                    (self.embedder.model, *params, query, query),
                )
            ).fetchall()
            vec = await (
                await db.execute(
                    f"""SELECT id FROM copilot_clause
                        WHERE active AND embedding_model=%s AND {scope}
                        ORDER BY embedding <=> %s::vector,id LIMIT 20""",
                    (self.embedder.model, *params, json.dumps(v)),
                )
            ).fetchall()
            ids = rrf([x["id"] for x in lex], [x["id"] for x in vec], limit)
            if not ids:
                return [], diagnostics
            rows = await (
                await db.execute(
                    f"""SELECT id,title,body AS text,source,version,active,
                              department,jurisdiction,effective_from::text,effective_to::text,
                              GREATEST(0,LEAST(1,1-(embedding <=> %s::vector))) AS semantic_score
                       FROM copilot_clause WHERE id=ANY(%s) AND active
                       AND embedding_model=%s AND {scope}""",
                    (json.dumps(v), ids, self.embedder.model, *params),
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
            return [byid[k] for k in ids if k in byid], diagnostics
