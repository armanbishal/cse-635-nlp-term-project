# chunks and embeds all scraped data into chromadb
# using a local sentence-transformers model so we dont burn openai quota on indexing
# api key only needed for gpt-4o generation in chat_pipeline.py

from __future__ import annotations

import json
import logging
import os
import re
import argparse
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Iterator

import chromadb
# NOTE: import from langchain_text_splitters not langchain.text_splitter
# the old path broke in langchain 0.2
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sentence_transformers import SentenceTransformer
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

EMBED_MODEL      = "all-MiniLM-L6-v2"  # local model, no API needed
EMBED_BATCH_SIZE = 100
CHUNK_SIZE       = 512
CHUNK_OVERLAP    = 64
COLLECTION_NAME  = "ub_cse_knowledge"


@dataclass
class Chunk:
    chunk_id:  str
    text:      str
    source:    str   # "faculty", "course", "pdf", etc.
    entity_id: str   # kg node id, empty if not linked
    metadata:  dict = field(default_factory=dict)

    def to_chroma_metadata(self) -> dict:
        # chromadb only takes flat str/int/float/bool - flatten lists
        flat: dict = {"source": self.source, "entity_id": self.entity_id}
        for k, v in self.metadata.items():
            if isinstance(v, (str, int, float, bool)):
                flat[k] = v
            elif isinstance(v, list):
                flat[k] = ", ".join(str(x) for x in v)
            else:
                flat[k] = str(v)
        return flat


def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"PhDPhD", "PhD", text, flags=re.IGNORECASE)
    text = re.sub(r"Research Topics?\s*", "", text, flags=re.IGNORECASE)
    return text.strip()


class ChunkFactory:
    def __init__(self, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP):
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    def _split(self, text: str, base_id: str, source: str,
               entity_id: str, meta: dict) -> list[Chunk]:
        text = clean_text(text)
        if not text:
            return []
        parts = self.splitter.split_text(text)
        return [
            Chunk(chunk_id=f"{base_id}::chunk{i}", text=part,
                  source=source, entity_id=entity_id, metadata=meta)
            for i, part in enumerate(parts)
        ]

    def from_faculty(self, records: list[dict]) -> Iterator[Chunk]:
        for rec in records:
            name   = rec.get("name", "")
            inter  = ", ".join(rec.get("research_interests", []))
            rating = rec.get("rmp_rating")
            diff   = rec.get("rmp_difficulty")
            text = (
                f"Faculty: {name}. "
                f"Email: {rec.get('email', '')}. "
                f"Office: {rec.get('office', '')}. "
                f"Research Interests: {inter}. "
                f"Bio: {rec.get('bio', '')}. "
            )
            if rating:
                text += f"RateMyProfessors Rating: {rating}/5. Difficulty: {diff}/5."
            e_id = f"faculty::{name.lower().replace(' ', '_')}"
            meta = {
                "name": name, "email": rec.get("email", ""),
                "office": rec.get("office", ""), "research_interests": inter,
                "rmp_rating": rating or "", "rmp_difficulty": diff or "",
                "profile_url": rec.get("profile_url", ""),
            }
            yield from self._split(text, e_id, "faculty", e_id, meta)

    def from_courses(self, records: list[dict]) -> Iterator[Chunk]:
        for rec in records:
            code    = rec.get("code", rec.get("course_id", ""))
            title   = rec.get("title", rec.get("name", ""))
            prereqs = ", ".join(str(p) for p in rec.get("prerequisites", []))
            instrs  = ", ".join(str(i) for i in rec.get("instructors", []))
            credits = rec.get("credits", "")
            text = (
                f"Course: {code} - {title}. "
                f"Credits: {credits}. "
                f"Prerequisites: {prereqs or 'None'}. "
                f"Instructors: {instrs or 'TBA'}. "
                f"Schedule: {rec.get('schedule', '')}. "
                f"Description: {rec.get('description', '')}"
            )
            e_id = f"course::{code.replace(' ', '_')}"
            meta = {
                "code": code, "title": title, "credits": str(credits),
                "prerequisites": prereqs, "instructors": instrs,
                "schedule": rec.get("schedule", ""),
            }
            yield from self._split(text, e_id, "course", e_id, meta)

    def from_research(self, records: list[dict]) -> Iterator[Chunk]:
        for rec in records:
            area = rec.get("area", rec.get("name", ""))
            labs = ", ".join(str(l) for l in rec.get("labs", []))
            facs = ", ".join(str(f) for f in rec.get("faculty", []))
            text = (
                f"Research Area: {area}. "
                f"Labs: {labs}. Faculty: {facs}. "
                f"Description: {rec.get('description', '')}"
            )
            e_id = f"area::{area.lower().replace(' ', '_')}"
            meta = {"area": area, "labs": labs, "faculty": facs, "url": rec.get("url", "")}
            yield from self._split(text, e_id, "research", e_id, meta)

    def from_pdfs(self, records: list[dict]) -> Iterator[Chunk]:
        for rec in records:
            filename = rec.get("filename", "")
            e_id = f"pdf::{filename}"
            meta = {"filename": filename, "course_code": rec.get("course_code", "")}
            yield from self._split(rec.get("text", ""), e_id, "pdf", e_id, meta)

    def from_pages(self, records: list[dict]) -> Iterator[Chunk]:
        for rec in records:
            url  = rec.get("url", "")
            text = rec.get("text", rec.get("content", ""))
            e_id = f"page::{url}"
            meta = {"url": url, "title": rec.get("title", "")}
            yield from self._split(text, e_id, "page", e_id, meta)

    def from_ratemyprof(self, records: list[dict]) -> Iterator[Chunk]:
        for rec in records:
            name  = rec.get("name", "")
            tags  = ", ".join(rec.get("tags", []))
            text  = (
                f"Student ratings for Professor {name}: "
                f"Overall rating {rec.get('rating', '')}/5, "
                f"difficulty {rec.get('difficulty', '')}/5. "
                f"Common tags: {tags}."
            )
            e_id = f"faculty::{name.lower().replace(' ', '_')}"
            meta = {
                "name": name, "rating": str(rec.get("rating", "")),
                "difficulty": str(rec.get("difficulty", "")), "tags": tags,
            }
            yield from self._split(text, e_id, "ratemyprof", e_id, meta)


class EmbeddingClient:
    # wraps a local sentence-transformers model
    # api_key param kept so phase4 can call this with the same interface
    def __init__(self, model: str = EMBED_MODEL, api_key: str = ""):
        log.info("Loading local embedding model: %s", model)
        self._model = SentenceTransformer(model)

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        texts = [t.replace("\n", " ") for t in texts]
        return self._model.encode(texts, show_progress_bar=False).tolist()

    def embed_query(self, query: str) -> list[float]:
        return self.embed_batch([query])[0]


class VectorStore:
    def __init__(self, persist_dir: str, collection_name: str = COLLECTION_NAME):
        self.client = chromadb.PersistentClient(path=persist_dir)
        self.col = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        log.info("ChromaDB collection '%s' -- %d docs", collection_name, self.col.count())

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        # upsert so re-running doesnt duplicate things
        self.col.upsert(
            ids        = [c.chunk_id for c in chunks],
            documents  = [c.text for c in chunks],
            embeddings = embeddings,
            metadatas  = [c.to_chroma_metadata() for c in chunks],
        )

    def query(self, embedding: list[float], n_results: int = 10,
              where: dict | None = None) -> list[dict]:
        kwargs: dict = {
            "query_embeddings": [embedding],
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where
        res = self.col.query(**kwargs)
        results = []
        for doc, meta, dist in zip(
            res["documents"][0], res["metadatas"][0], res["distances"][0]
        ):
            results.append({
                "text": doc, "metadata": meta,
                "score": 1 - dist,  # convert distance to similarity
            })
        return results

    def count(self) -> int:
        return self.col.count()


class Indexer:
    def __init__(self, embed_client: EmbeddingClient, vector_store: VectorStore,
                 batch_size: int = EMBED_BATCH_SIZE):
        self.embed   = embed_client
        self.store   = vector_store
        self.bsize   = batch_size
        self.factory = ChunkFactory()

    def _index_chunks(self, chunks: list[Chunk]) -> None:
        for i in range(0, len(chunks), self.bsize):
            batch = chunks[i : i + self.bsize]
            try:
                embeddings = self.embed.embed_batch([c.text for c in batch])
                self.store.upsert(batch, embeddings)
                log.info("  indexed %d/%d chunks", i + len(batch), len(chunks))
            except Exception as e:
                log.error("Embedding batch failed: %s", e)

    def run(self, data_dir: str) -> None:
        data_dir = Path(data_dir)
        sources = [
            ("faculty",    "faculty/faculty.json",      self.factory.from_faculty),
            ("courses",    "courses/courses.json",       self.factory.from_courses),
            ("research",   "research/research.json",     self.factory.from_research),
            ("pdfs",       "pdfs/pdfs.json",             self.factory.from_pdfs),
            ("pages",      "pages/pages.json",           self.factory.from_pages),
            ("ratemyprof", "ratemyprof/ratemyprof.json", self.factory.from_ratemyprof),
        ]
        total = 0
        for label, rel_path, gen_fn in sources:
            path = data_dir / rel_path
            if not path.exists():
                log.warning("Skipping missing file: %s", path)
                continue
            with open(path) as f:
                records = json.load(f)
            if not isinstance(records, list):
                records = list(records.values())
            log.info("[%s] Generating chunks from %d records ...", label, len(records))
            chunks = list(gen_fn(records))
            log.info("[%s] %d chunks generated", label, len(chunks))
            self._index_chunks(chunks)
            total += len(chunks)

        log.info("Indexing complete. Total chunks: %d | ChromaDB docs: %d",
                 total, self.store.count())


def main():
    parser = argparse.ArgumentParser(description="Index UB-CSE data into ChromaDB")
    parser.add_argument("--data-dir",   default="output/")
    parser.add_argument("--graph",      default="output/knowledge_graph/graph.json")
    parser.add_argument("--chroma",     default="output/chroma_db")
    parser.add_argument("--batch-size", type=int, default=EMBED_BATCH_SIZE)
    args = parser.parse_args()

    embed_client = EmbeddingClient()
    vector_store = VectorStore(persist_dir=args.chroma)
    indexer      = Indexer(embed_client, vector_store, batch_size=args.batch_size)
    indexer.run(args.data_dir)


if __name__ == "__main__":
    main()
