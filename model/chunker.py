import os
import json
import re
from config import DATA_DIR, CHUNK_SIZE, CHUNK_OVERLAP, MIN_CHUNK_SIZE


class RecursiveTextSplitter:

    def __init__(self, chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = ["\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " ", ""]

    def split_text(self, text):
        if len(text) <= self.chunk_size:
            return [text] if len(text.strip()) >= MIN_CHUNK_SIZE else []

        chunks = []
        self._split_recursive(text, self.separators, chunks)
        return chunks

    def _split_recursive(self, text, separators, chunks):
        if len(text) <= self.chunk_size:
            if len(text.strip()) >= MIN_CHUNK_SIZE:
                chunks.append(text.strip())
            return

        separator = separators[-1]
        for sep in separators:
            if sep == "":
                separator = sep
                break
            if sep in text:
                separator = sep
                break

        if separator == "":
            parts = [text[i:i + self.chunk_size] for i in range(0, len(text), self.chunk_size)]
        else:
            parts = text.split(separator)

        current_chunk = ""
        for part in parts:
            candidate = current_chunk + separator + part if current_chunk else part
            if len(candidate) <= self.chunk_size:
                current_chunk = candidate
            else:
                if len(current_chunk.strip()) >= MIN_CHUNK_SIZE:
                    chunks.append(current_chunk.strip())
                if self.chunk_overlap > 0 and len(current_chunk) > self.chunk_overlap:
                    overlap_text = current_chunk[-self.chunk_overlap:]
                    clean_break = overlap_text.find(" ")
                    if clean_break > 0:
                        overlap_text = overlap_text[clean_break + 1:]
                    current_chunk = overlap_text + separator + part
                else:
                    current_chunk = part

        if len(current_chunk.strip()) >= MIN_CHUNK_SIZE:
            chunks.append(current_chunk.strip())


def load_merged_data():
    merged_path = os.path.join(DATA_DIR, "merged", "all_data.json")
    if not os.path.exists(merged_path):
        print(f"  ERROR: {merged_path} not found.")
        print("  Run the data collection pipeline first.")
        return None
    with open(merged_path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_documents_from_merged(data):
    documents = []

    # Faculty profiles
    for fac in data.get("faculty", []):
        name = fac.get("name", "Unknown")
        parts = [f"Faculty: {name}"]
        if fac.get("title"):
            parts.append(f"Title: {fac['title']}")
        if fac.get("email"):
            parts.append(f"Email: {fac['email']}")
        if fac.get("department"):
            parts.append(f"Department: {fac['department']}")
        if fac.get("office"):
            parts.append(f"Office: {fac['office']}")
        if fac.get("phone"):
            parts.append(f"Phone: {fac['phone']}")
        if fac.get("research_interests"):
            parts.append(f"Research Interests: {'; '.join(fac['research_interests'])}")
        if fac.get("courses_taught"):
            parts.append(f"Courses Taught: {'; '.join(fac['courses_taught'])}")
        if fac.get("awards"):
            parts.append(f"Awards and Honors: {'; '.join(fac['awards'])}")
        if fac.get("education"):
            parts.append(f"Education: {'; '.join(fac['education'])}")
        if fac.get("bio"):
            parts.append(f"Bio: {fac['bio']}")
        if fac.get("websites"):
            parts.append(f"Websites: {'; '.join(fac['websites'])}")
        documents.append({
            "text": "\n".join(parts),
            "metadata": {
                "source_type": "faculty_profile",
                "title": f"Faculty Profile: {name}",
                "url": fac.get("profile_url", ""),
                "faculty_name": name,
                "email": fac.get("email", ""),
            }
        })

    for page in data.get("general_pages", []):
        text = page.get("text", "")
        if len(text) < MIN_CHUNK_SIZE:
            continue
        documents.append({
            "text": text,
            "metadata": {
                "source_type": "web_page",
                "title": page.get("title", ""),
                "url": page.get("url", ""),
            }
        })

    for page in data.get("courses", []):
        text = page.get("text", "")
        for table in page.get("tables", []):
            for row in table:
                text += "\n" + " | ".join(row)
        for item in page.get("course_items", []):
            text += "\n" + item
        if len(text) < MIN_CHUNK_SIZE:
            continue
        documents.append({
            "text": text,
            "metadata": {
                "source_type": "course_page",
                "title": page.get("title", ""),
                "url": page.get("url", ""),
            }
        })

    for page in data.get("research", []):
        text = page.get("text", "")
        if len(text) < MIN_CHUNK_SIZE:
            continue
        documents.append({
            "text": text,
            "metadata": {
                "source_type": "research_page",
                "title": page.get("title", ""),
                "url": page.get("url", ""),
            }
        })

    # PDF documents
    for pdf in data.get("pdf_documents", []):
        text = pdf.get("text", "")
        if len(text) < MIN_CHUNK_SIZE:
            continue
        documents.append({
            "text": text,
            "metadata": {
                "source_type": "pdf_document",
                "title": pdf.get("filename", ""),
                "url": pdf.get("url", ""),
            }
        })

    return documents

def chunk_documents(documents):
    splitter = RecursiveTextSplitter()
    all_chunks = []
    chunk_id = 0
    for doc in documents:
        chunks = splitter.split_text(doc["text"])
        for i, chunk_text in enumerate(chunks):
            all_chunks.append({
                "chunk_id": f"chunk_{chunk_id:05d}",
                "text": chunk_text,
                "metadata": {
                    **doc["metadata"],
                    "chunk_index": i,
                    "total_chunks": len(chunks),
                }
            })
            chunk_id += 1
    return all_chunks


def run():
    print("CHUNKER: Splitting documents")

    data = load_merged_data()
    if data is None:
        return []

    documents = build_documents_from_merged(data)
    print(f"Documents loaded: {len(documents)}")

    chunks = chunk_documents(documents)
    print(f"Total chunks:     {len(chunks)}")

    type_counts = {}
    for chunk in chunks:
        st = chunk["metadata"]["source_type"]
        type_counts[st] = type_counts.get(st, 0) + 1
    print(f"\n  Chunks by source type:")
    for st, count in sorted(type_counts.items()):
        print(f" {st:25s} {count}")

    return chunks

if __name__ == "__main__":
    chunks = run()
    if chunks:
        print(f"\nSample chunk:\n{json.dumps(chunks[0], indent=2)}")