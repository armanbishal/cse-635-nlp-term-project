import os
import json
import pickle
import math
import re
from collections import Counter

from config import (
    EMBEDDING_MODEL,
    CHROMA_PERSIST_DIR, CHROMA_COLLECTION_NAME,
    BM25_INDEX_PATH, MODEL_ARTIFACTS_DIR,
)

try:
    from sentence_transformers import SentenceTransformer
    HAS_ST = True
except ImportError:
    HAS_ST = False

try:
    import chromadb
    HAS_CHROMA = True
except ImportError:
    HAS_CHROMA = False

_st_model = None

def get_st_model():
    global _st_model
    if _st_model is None:
        if not HAS_ST:
            raise ImportError("sentence-transformers not installed. Run: pip install sentence-transformers")
        print(f"    Loading embedding model: {EMBEDDING_MODEL}...")
        _st_model = SentenceTransformer(EMBEDDING_MODEL)
    return _st_model


def embed_texts(texts, batch_size=256):
    model = get_st_model()
    all_embeddings = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        print(f"    Embedding batch {i // batch_size + 1}/{math.ceil(len(texts) / batch_size)}...")
        embeddings = model.encode(batch, show_progress_bar=False)
        all_embeddings.extend(embeddings.tolist())
    return all_embeddings


def get_chroma_client():
    if not HAS_CHROMA:
        raise ImportError("chromadb not installed. Run: pip install chromadb")
    os.makedirs(CHROMA_PERSIST_DIR, exist_ok=True)
    return chromadb.PersistentClient(path=CHROMA_PERSIST_DIR)


def build_vector_store(chunks):
    print("\n  Building vector store (ChromaDB)...")
    client = get_chroma_client()
    try:
        client.delete_collection(name=CHROMA_COLLECTION_NAME)
    except Exception:
        pass

    collection = client.create_collection(
        name=CHROMA_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    ids = [c["chunk_id"] for c in chunks]
    texts = [c["text"] for c in chunks]
    metadatas = [c["metadata"] for c in chunks]

    print(f"Embedding {len(texts)} chunks...")
    embeddings = embed_texts(texts)

    batch_size = 500
    for i in range(0, len(ids), batch_size):
        end = min(i + batch_size, len(ids))
        collection.add(
            ids=ids[i:end],
            embeddings=embeddings[i:end],
            documents=texts[i:end],
            metadatas=metadatas[i:end],
        )
        print(f"Added {end}/{len(ids)} to ChromaDB")

    print(f"Vector store built: {collection.count()} chunks indexed")
    return collection

class BM25Index:

    def __init__(self, k1=1.5, b=0.75):
        self.k1 = k1
        self.b = b
        self.corpus = []
        self.doc_texts = []
        self.doc_metadata = []
        self.doc_ids = []
        self.avgdl = 0
        self.doc_freqs = {}
        self.idf = {}
        self.N = 0

    def tokenize(self, text):
        text = text.lower()
        text = re.sub(r"[^a-z0-9\s]", " ", text)
        return [t for t in text.split() if len(t) > 1]

    def fit(self, chunks):
        self.N = len(chunks)
        self.corpus, self.doc_texts, self.doc_metadata, self.doc_ids = [], [], [], []
        total_len = 0
        for chunk in chunks:
            tokens = self.tokenize(chunk["text"])
            self.corpus.append(tokens)
            self.doc_texts.append(chunk["text"])
            self.doc_metadata.append(chunk["metadata"])
            self.doc_ids.append(chunk["chunk_id"])
            total_len += len(tokens)
        self.avgdl = total_len / self.N if self.N > 0 else 0
        self.doc_freqs = {}
        for tokens in self.corpus:
            for token in set(tokens):
                self.doc_freqs[token] = self.doc_freqs.get(token, 0) + 1
        self.idf = {}
        for term, df in self.doc_freqs.items():
            self.idf[term] = math.log((self.N - df + 0.5) / (df + 0.5) + 1.0)

    def score(self, query_tokens, doc_index):
        doc_tokens = self.corpus[doc_index]
        doc_len = len(doc_tokens)
        tf = Counter(doc_tokens)
        s = 0.0
        for term in query_tokens:
            if term not in self.idf:
                continue
            term_freq = tf.get(term, 0)
            numerator = self.idf[term] * term_freq * (self.k1 + 1)
            denominator = term_freq + self.k1 * (1 - self.b + self.b * doc_len / self.avgdl)
            s += numerator / denominator
        return s

    def search(self, query, top_k=10):
        query_tokens = self.tokenize(query)
        scores = [(i, self.score(query_tokens, i)) for i in range(self.N)]
        scores = [(i, s) for i, s in scores if s > 0]
        scores.sort(key=lambda x: x[1], reverse=True)
        return [{
            "chunk_id": self.doc_ids[i],
            "text": self.doc_texts[i],
            "metadata": self.doc_metadata[i],
            "score": s,
        } for i, s in scores[:top_k]]

    def save(self, path):
        with open(path, "wb") as f:
            pickle.dump(self, f)

    @staticmethod
    def load(path):
        with open(path, "rb") as f:
            return pickle.load(f)


def build_bm25_index(chunks):
    print("\n  Building BM25 index...")
    index = BM25Index()
    index.fit(chunks)
    os.makedirs(os.path.dirname(BM25_INDEX_PATH), exist_ok=True)
    index.save(BM25_INDEX_PATH)
    print(f"    BM25 index built: {index.N} documents, {len(index.doc_freqs)} unique terms")
    return index


def run(chunks):
    print("  EMBEDDER: Building indexes")
    os.makedirs(MODEL_ARTIFACTS_DIR, exist_ok=True)
    collection = build_vector_store(chunks)
    bm25 = build_bm25_index(chunks)
    chunks_path = os.path.join(MODEL_ARTIFACTS_DIR, "chunks.json")
    with open(chunks_path, "w", encoding="utf-8") as f:
        json.dump(chunks, f, indent=2, ensure_ascii=False)
    print(f"  Chunks saved: {chunks_path}")
    return collection, bm25