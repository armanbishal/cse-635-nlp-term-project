# hybrid retreival: dense + bm25 + graph, reranked by cross-encoder,
# arm weights adjusted over time by a linucb bandit based on user feedback

from __future__ import annotations

import json
import logging
import math
import os
import pickle
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder
from networkx.readwrite import json_graph
import networkx as nx

log = logging.getLogger(__name__)

CROSS_ENCODER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
TOP_K_PER_ARM = 15
TOP_K_FINAL   = 5


@dataclass
class RetrievedDoc:
    text:      str
    metadata:  dict  = field(default_factory=dict)
    arm:       str   = ""     # "dense" | "bm25" | "graph"
    arm_score: float = 0.0
    ce_score:  float = 0.0    # filled in after cross-encoder reranking

    def __repr__(self):
        snip = self.text[:80].replace("\n", " ")
        return f"[{self.arm}|ce={self.ce_score:.3f}] {snip}..."


class DenseRetriever:
    def __init__(self, vector_store, embed_client):
        self.store = vector_store
        self.embed = embed_client

    def retrieve(self, query: str, k: int = TOP_K_PER_ARM,
                 source_filter: str | None = None) -> list[RetrievedDoc]:
        q_emb = self.embed.embed_query(query)
        where = {"source": source_filter} if source_filter else None
        hits  = self.store.query(q_emb, n_results=k, where=where)
        return [
            RetrievedDoc(text=h["text"], metadata=h["metadata"],
                         arm="dense", arm_score=h["score"])
            for h in hits
        ]


class BM25Retriever:
    # sparse keyword search - good for exact matches like "CSE 574"
    # corpus is loaded once from chromadb at startup

    def __init__(self, corpus: list[dict]):
        self.corpus = corpus
        self.bm25   = BM25Okapi([self._tokenize(doc["text"]) for doc in corpus])
        log.info("BM25 index built over %d documents", len(corpus))

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return re.findall(r"\w+", text.lower())

    def retrieve(self, query: str, k: int = TOP_K_PER_ARM) -> list[RetrievedDoc]:
        scores = self.bm25.get_scores(self._tokenize(query))
        top_k  = np.argsort(scores)[::-1][:k]
        results = []
        for idx in top_k:
            if scores[idx] > 0:
                results.append(RetrievedDoc(
                    text=self.corpus[idx]["text"],
                    metadata=self.corpus[idx].get("metadata", {}),
                    arm="bm25", arm_score=float(scores[idx]),
                ))
        return results

    @classmethod
    def from_chroma(cls, vector_store) -> "BM25Retriever":
        data = vector_store.col.get(include=["documents", "metadatas"])
        corpus = [{"text": doc, "metadata": meta}
                  for doc, meta in zip(data["documents"], data["metadatas"])]
        return cls(corpus)


COURSE_CODE_RE = re.compile(r"\b(CSE|EE|MTH|MGS|IE)\s?\d{3,4}\b", re.IGNORECASE)
FACULTY_TRIGGERS = re.compile(
    r"(?:who\s+(?:teaches|is)|professor|prof\.?|instructor|faculty|taught by)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)",
    re.IGNORECASE,
)


def _node_to_text(node_id: str, attrs: dict) -> str:
    parts = [f"[KG Node: {attrs.get('type', '')}]"]
    for k, v in attrs.items():
        if k == "type" or not v:
            continue
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        parts.append(f"{k.replace('_', ' ').title()}: {v}")
    return " | ".join(parts)


class GraphRetriever:
    # detects entity mentions in the query then does BFS over the KG

    def __init__(self, graph_path: str):
        with open(graph_path) as f:
            data = json.load(f)
        # edges="links" must match how phase2 saved it
        self.G: nx.DiGraph = json_graph.node_link_graph(data, edges="links")
        log.info("KG loaded: %d nodes, %d edges", self.G.number_of_nodes(), self.G.number_of_edges())

    def _detect_courses(self, query: str) -> list[str]:
        return ["course::" + m.upper().replace(" ", "_")
                for m in COURSE_CODE_RE.findall(query)]

    def _detect_faculty(self, query: str) -> list[str]:
        ids = []
        for m in FACULTY_TRIGGERS.finditer(query):
            name = m.group(1).strip().lower().replace(" ", "_")
            ids.append(f"faculty::{name}")
        # also check if any known faculty names appear directly in the query
        words = query.lower().split()
        for nid, attrs in self.G.nodes(data=True):
            if attrs.get("type") != "Faculty":
                continue
            fname = attrs.get("name", "").lower()
            if any(part in words for part in fname.split() if len(part) > 3):
                ids.append(nid)
        return list(set(ids))

    def _neighbours(self, node_id: str, depth: int = 2) -> list[tuple[str, dict]]:
        # BFS up to depth hops in both directions
        visited: set[str] = set()
        frontier = [node_id]
        results  = []
        for _ in range(depth):
            next_frontier = []
            for nid in frontier:
                for _, tgt, _ in self.G.out_edges(nid, data=True):
                    if tgt not in visited:
                        visited.add(tgt)
                        next_frontier.append(tgt)
                        results.append((tgt, dict(self.G.nodes[tgt])))
                for src, _, _ in self.G.in_edges(nid, data=True):
                    if src not in visited:
                        visited.add(src)
                        next_frontier.append(src)
                        results.append((src, dict(self.G.nodes[src])))
            frontier = next_frontier
        return results

    def retrieve(self, query: str, k: int = TOP_K_PER_ARM) -> list[RetrievedDoc]:
        seed_ids = self._detect_courses(query) + self._detect_faculty(query)
        if not seed_ids:
            return []

        seen_texts: set[str] = set()
        docs: list[RetrievedDoc] = []

        for seed in seed_ids:
            if not self.G.has_node(seed):
                continue
            attrs = dict(self.G.nodes[seed])
            text  = _node_to_text(seed, attrs)
            if text not in seen_texts:
                seen_texts.add(text)
                docs.append(RetrievedDoc(text=text, metadata={"entity_id": seed, **attrs},
                                         arm="graph", arm_score=2.0))
            for nid, nbr_attrs in self._neighbours(seed, depth=2):
                ntext = _node_to_text(nid, nbr_attrs)
                if ntext not in seen_texts:
                    seen_texts.add(ntext)
                    hop = 1 if nid in self.G[seed] or seed in self.G[nid] else 2  # type: ignore[operator]
                    docs.append(RetrievedDoc(text=ntext, metadata={"entity_id": nid, **nbr_attrs},
                                             arm="graph", arm_score=1.0 / hop))
        return docs[:k]


class CrossEncoderReranker:
    # ms-marco-MiniLM-L-6-v2 scores query/passage pairs jointly
    # slower than dot product but much more accurate

    def __init__(self, model_name: str = CROSS_ENCODER_MODEL):
        log.info("Loading cross-encoder: %s", model_name)
        self.model = CrossEncoder(model_name, max_length=512)

    def rerank(self, query: str, docs: list[RetrievedDoc]) -> list[RetrievedDoc]:
        if not docs:
            return docs
        scores = self.model.predict([(query, d.text) for d in docs])
        for doc, score in zip(docs, scores):
            doc.ce_score = float(score)
        return sorted(docs, key=lambda d: d.ce_score, reverse=True)


class LinUCBBandit:
    # linucb with one linear model per retreival arm
    # context = [mean ce score for arm, fraction of docs from arm]
    # reward = +1 thumbs up / 0 skipped / -1 thumbs down
    # ref: Li et al. 2010

    ARMS        = ["dense", "bm25", "graph"]
    CONTEXT_DIM = 2
    ALPHA       = 1.0

    def __init__(self, alpha: float = ALPHA):
        self.alpha = alpha
        d = self.CONTEXT_DIM
        self.A: dict[str, np.ndarray] = {arm: np.eye(d)   for arm in self.ARMS}
        self.b: dict[str, np.ndarray] = {arm: np.zeros(d) for arm in self.ARMS}

    @staticmethod
    def _context(docs: list[RetrievedDoc], arm: str) -> np.ndarray:
        arm_docs = [d for d in docs if d.arm == arm]
        if not arm_docs:
            return np.zeros(LinUCBBandit.CONTEXT_DIM)
        mean_ce  = np.mean([d.ce_score for d in arm_docs])
        fraction = len(arm_docs) / max(len(docs), 1)
        return np.array([mean_ce, fraction])

    def _ucb(self, arm: str, ctx: np.ndarray) -> float:
        A_inv = np.linalg.inv(self.A[arm])
        theta = A_inv @ self.b[arm]
        return float(theta @ ctx + self.alpha * math.sqrt(ctx @ A_inv @ ctx))

    def arm_weights(self, docs: list[RetrievedDoc]) -> dict[str, float]:
        ucbs   = {arm: self._ucb(arm, self._context(docs, arm)) for arm in self.ARMS}
        vals   = np.array(list(ucbs.values()))
        e_vals = np.exp(vals - vals.max())  # subtract max for numerical stability
        return dict(zip(self.ARMS, (e_vals / e_vals.sum()).tolist()))

    def update(self, arm: str, ctx: np.ndarray, reward: float) -> None:
        self.A[arm] += np.outer(ctx, ctx)
        self.b[arm] += reward * ctx

    def update_from_feedback(self, docs: list[RetrievedDoc], reward: float) -> None:
        for arm in {d.arm for d in docs}:
            self.update(arm, self._context(docs, arm), reward)

    def save(self, path: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump({"A": self.A, "b": self.b, "alpha": self.alpha}, f)
        log.info("Bandit saved -> %s", path)

    @classmethod
    def load(cls, path: str) -> "LinUCBBandit":
        with open(path, "rb") as f:
            data = pickle.load(f)
        bandit = cls(alpha=data["alpha"])
        bandit.A = data["A"]
        bandit.b = data["b"]
        return bandit


class HybridRetriever:

    def __init__(self, dense_retriever, bm25_retriever, graph_retriever,
                 reranker, bandit, k_per_arm=TOP_K_PER_ARM, k_final=TOP_K_FINAL):
        self.dense  = dense_retriever
        self.bm25   = bm25_retriever
        self.graph  = graph_retriever
        self.ranker = reranker
        self.bandit = bandit
        self.k_arm  = k_per_arm
        self.k_fin  = k_final

    def retrieve(self, query: str, log_steps: bool = True) -> tuple[list[RetrievedDoc], dict]:
        debug: dict[str, Any] = {}

        dense_hits = self.dense.retrieve(query, k=self.k_arm)
        bm25_hits  = self.bm25.retrieve(query,  k=self.k_arm)
        graph_hits = self.graph.retrieve(query,  k=self.k_arm)

        debug["arm_counts"] = {
            "dense": len(dense_hits), "bm25": len(bm25_hits), "graph": len(graph_hits),
        }
        if log_steps:
            log.info("Arm counts: %s", debug["arm_counts"])

        # deduplicate by hashing the first 200 chars
        all_docs: list[RetrievedDoc] = []
        seen: set[int] = set()
        for doc in dense_hits + bm25_hits + graph_hits:
            h = hash(doc.text[:200])
            if h not in seen:
                seen.add(h)
                all_docs.append(doc)

        debug["candidates_before_rerank"] = len(all_docs)

        reranked = self.ranker.rerank(query, all_docs)
        debug["reranked_order"] = [
            {"arm": d.arm, "ce_score": round(d.ce_score, 4), "snippet": d.text[:60]}
            for d in reranked[:10]
        ]
        if log_steps:
            log.info("Top-10 after cross-encoder:")
            for entry in debug["reranked_order"]:
                log.info("  [%s | %.4f] %s...", entry["arm"], entry["ce_score"], entry["snippet"])

        weights = self.bandit.arm_weights(reranked)
        debug["bandit_weights"] = {k: round(v, 4) for k, v in weights.items()}
        if log_steps:
            log.info("Bandit arm weights: %s", debug["bandit_weights"])

        for doc in reranked:
            w = weights.get(doc.arm, 1.0 / len(LinUCBBandit.ARMS))
            doc.ce_score = doc.ce_score * w

        final = sorted(reranked, key=lambda d: d.ce_score, reverse=True)[: self.k_fin]
        debug["final_passages"] = [
            {"arm": d.arm, "blended_score": round(d.ce_score, 4), "text": d.text[:120]}
            for d in final
        ]
        return final, debug

    def record_feedback(self, docs: list[RetrievedDoc], liked: bool | None) -> None:
        reward_map = {True: 1.0, None: 0.0, False: -1.0}
        self.bandit.update_from_feedback(docs, reward_map[liked])


def build_retrieval_pipeline(chroma_dir: str, graph_path: str,
                              openai_key: str, bandit_path: str | None = None) -> HybridRetriever:
    from phase3_indexer import EmbeddingClient, VectorStore

    embed_client = EmbeddingClient()
    vector_store = VectorStore(persist_dir=chroma_dir)

    dense_ret = DenseRetriever(vector_store, embed_client)
    bm25_ret  = BM25Retriever.from_chroma(vector_store)
    graph_ret = GraphRetriever(graph_path=graph_path)
    reranker  = CrossEncoderReranker()

    if bandit_path and Path(bandit_path).exists():
        bandit = LinUCBBandit.load(bandit_path)
        log.info("Loaded existing bandit from %s", bandit_path)
    else:
        bandit = LinUCBBandit()
        log.info("Initalized fresh bandit")

    return HybridRetriever(
        dense_retriever=dense_ret, bm25_retriever=bm25_ret,
        graph_retriever=graph_ret, reranker=reranker, bandit=bandit,
    )
