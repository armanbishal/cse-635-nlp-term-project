import os
import json
import time

from config import (
    EMBEDDING_MODEL,
    CHROMA_PERSIST_DIR, CHROMA_COLLECTION_NAME,
    BM25_INDEX_PATH,
    SEMANTIC_TOP_K, BM25_TOP_K, KG_TOP_K,
    FINAL_TOP_K, DEFAULT_RETRIEVAL_WEIGHTS,
    RERANKER_MODEL, RERANKER_TOP_K, LOGS_DIR,
)

try:
    from sentence_transformers import SentenceTransformer, CrossEncoder
    HAS_ST = True
except ImportError:
    HAS_ST = False

try:
    import chromadb
    HAS_CHROMA = True
except ImportError:
    HAS_CHROMA = False

from embedder import BM25Index
from kg_retriever import KnowledgeGraphRetriever


class HybridRetriever:

    def __init__(self):
        self.chroma_collection = None
        self.bm25_index = None
        self.kg_retriever = None
        self.cross_encoder = None
        self.st_model = None
        self.weights = list(DEFAULT_RETRIEVAL_WEIGHTS)

    def load(self):
        print("\nLoading retrieval components")

        if HAS_ST:
            try:
                self.st_model = SentenceTransformer(EMBEDDING_MODEL)
                print(f"Embedding model ({EMBEDDING_MODEL})")
            except Exception as e:
                print(f"Embedding model: {e}")
        else:
            print("sentence-transformers not installed")

        if HAS_CHROMA and os.path.exists(CHROMA_PERSIST_DIR):
            client = chromadb.PersistentClient(path=CHROMA_PERSIST_DIR)
            try:
                self.chroma_collection = client.get_collection(name=CHROMA_COLLECTION_NAME)
                print(f"ChromaDB ({self.chroma_collection.count()} chunks)")
            except Exception as e:
                print(f"ChromaDB: {e}")
        else:
            print("ChromaDB (not built)")

        if os.path.exists(BM25_INDEX_PATH):
            self.bm25_index = BM25Index.load(BM25_INDEX_PATH)
            print(f"BM25 ({self.bm25_index.N} documents)")
        else:
            print("BM25 (not built)")

        self.kg_retriever = KnowledgeGraphRetriever()
        if self.kg_retriever.load():
            print(f"Knowledge graph ({len(self.kg_retriever.nodes)} nodes)")
        else:
            self.kg_retriever = None

        if HAS_ST:
            try:
                self.cross_encoder = CrossEncoder(RERANKER_MODEL)
                print(f"Cross-encoder ({RERANKER_MODEL})")
            except Exception as e:
                print(f"Cross-encoder: {e}")
        else:
            print("Cross-encoder (sentence-transformers not installed)")

    def semantic_search(self, query, top_k=SEMANTIC_TOP_K):
        if self.chroma_collection is None or self.st_model is None:
            return []
        query_embedding = self.st_model.encode([query])[0].tolist()
        results = self.chroma_collection.query(
            query_embeddings=[query_embedding], n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )
        formatted = []
        if results and results["ids"] and len(results["ids"]) > 0:
            for i in range(len(results["ids"][0])):
                distance = results["distances"][0][i]
                similarity = 1.0 - (distance / 2.0)
                formatted.append({
                    "chunk_id": results["ids"][0][i],
                    "text": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i],
                    "score": similarity,
                    "source": "semantic",
                })
        return formatted

    def bm25_search(self, query, top_k=BM25_TOP_K):
        if self.bm25_index is None:
            return []
        results = self.bm25_index.search(query, top_k=top_k)
        for r in results:
            r["source"] = "bm25"
        return results

    def kg_search(self, query, top_k=KG_TOP_K):
        if self.kg_retriever is None:
            return []
        results = self.kg_retriever.search(query, top_k=top_k)
        for r in results:
            r["source"] = "knowledge_graph"
        return results

    def reciprocal_rank_fusion(self, result_lists, weights=None, k=60):
        if weights is None:
            weights = self.weights
        fused_scores = {}
        for list_idx, results in enumerate(result_lists):
            weight = weights[list_idx] if list_idx < len(weights) else 1.0
            for rank, result in enumerate(results):
                cid = result["chunk_id"]
                rrf_score = weight / (k + rank + 1)
                if cid in fused_scores:
                    fused_scores[cid] = (fused_scores[cid][0] + rrf_score, fused_scores[cid][1])
                else:
                    fused_scores[cid] = (rrf_score, result)

        sorted_results = sorted(fused_scores.values(), key=lambda x: x[0], reverse=True)
        output = []
        for score, result in sorted_results:
            result["fused_score"] = score
            output.append(result)
        return output

    def rerank(self, query, results, top_k=RERANKER_TOP_K):
        rerank_log = []

        if self.cross_encoder is None or len(results) == 0:
            for r in results[:top_k]:
                rerank_log.append({
                    "chunk_id": r["chunk_id"],
                    "fused_score": r.get("fused_score", 0),
                    "rerank_score": None,
                    "source": r.get("source", "unknown"),
                })
            return results[:top_k], rerank_log

        pairs = [(query, r["text"]) for r in results]
        scores = self.cross_encoder.predict(pairs)

        for i, score in enumerate(scores):
            results[i]["rerank_score"] = float(score)
            rerank_log.append({
                "chunk_id": results[i]["chunk_id"],
                "fused_score": results[i].get("fused_score", 0),
                "rerank_score": float(score),
                "source": results[i].get("source", "unknown"),
                "text_preview": results[i]["text"][:100],
            })

        results.sort(key=lambda x: x.get("rerank_score", 0), reverse=True)
        rerank_log.sort(key=lambda x: x.get("rerank_score", 0) or 0, reverse=True)

        return results[:top_k], rerank_log

    def retrieve(self, query, top_k=FINAL_TOP_K, weights=None):
        retrieval_log = {"query": query, "weights": weights or self.weights}
        t0 = time.time()

        semantic_results = self.semantic_search(query)
        bm25_results = self.bm25_search(query)
        kg_results = self.kg_search(query)

        retrieval_log["semantic_count"] = len(semantic_results)
        retrieval_log["bm25_count"] = len(bm25_results)
        retrieval_log["kg_count"] = len(kg_results)

        w = weights if weights else self.weights
        fused = self.reciprocal_rank_fusion(
            [semantic_results, bm25_results, kg_results], weights=w,
        )
        retrieval_log["fused_count"] = len(fused)

        candidates = fused[:top_k * 3]
        reranked, rerank_log = self.rerank(query, candidates, top_k=top_k)

        retrieval_log["rerank_log"] = rerank_log
        retrieval_log["final_count"] = len(reranked)
        retrieval_log["retrieval_time_ms"] = round((time.time() - t0) * 1000, 2)

        return reranked, retrieval_log

    def update_weights(self, new_weights):
        self.weights = list(new_weights)

def run():
    retriever = HybridRetriever()
    retriever.load()
    return retriever