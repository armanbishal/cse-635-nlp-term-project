import os
import json
import re

try:
    import networkx as nx
    HAS_NETWORKX = True
except ImportError:
    HAS_NETWORKX = False

from config import KG_GRAPH_PATH

class KnowledgeGraphRetriever:

    def __init__(self):
        self.graph = None
        self.nodes = {}
        self.node_index = {}

    def load(self, graph_path=KG_GRAPH_PATH):
        if not os.path.exists(graph_path):
            print(f"  [WARN] Knowledge graph not found: {graph_path}")
            return False
        with open(graph_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if HAS_NETWORKX:
            self.graph = nx.DiGraph()

        for node in data.get("nodes", []):
            node_id = node["id"]
            self.nodes[node_id] = node
            name = node.get("properties", {}).get("name", "")
            if name:
                self.node_index[name.lower()] = node_id
            code = node.get("properties", {}).get("code", "")
            if code:
                self.node_index[code.lower()] = node_id
            if HAS_NETWORKX:
                self.graph.add_node(node_id, **node)

        for edge in data.get("edges", []):
            if HAS_NETWORKX:
                self.graph.add_edge(
                    edge["source"], edge["target"],
                    relationship=edge["relationship"],
                    **edge.get("properties", {})
                )

        stats = data.get("stats", {})
        print(f"  Knowledge graph loaded: {stats.get('total_nodes', len(self.nodes))} nodes, "
              f"{stats.get('total_edges', 0)} edges")
        return True

    def find_node(self, query):
        query_lower = query.lower().strip()
        if query_lower in self.node_index:
            return self.nodes.get(self.node_index[query_lower])
        best_match, best_score = None, 0
        for name, node_id in self.node_index.items():
            if query_lower in name or name in query_lower:
                score = len(set(query_lower.split()) & set(name.split()))
                if score > best_score:
                    best_score = score
                    best_match = node_id
        return self.nodes.get(best_match) if best_match else None

    def get_neighbors(self, node_id, relationship=None, direction="both"):
        if not HAS_NETWORKX or self.graph is None:
            return []
        neighbors = []
        if direction in ("out", "both"):
            for _, target, data in self.graph.out_edges(node_id, data=True):
                if relationship is None or data.get("relationship") == relationship:
                    if target in self.nodes:
                        neighbors.append({
                            "node": self.nodes[target],
                            "relationship": data.get("relationship", ""),
                            "direction": "outgoing",
                        })
        if direction in ("in", "both"):
            for source, _, data in self.graph.in_edges(node_id, data=True):
                if relationship is None or data.get("relationship") == relationship:
                    if source in self.nodes:
                        neighbors.append({
                            "node": self.nodes[source],
                            "relationship": data.get("relationship", ""),
                            "direction": "incoming",
                        })
        return neighbors

    def get_faculty_info(self, faculty_name):
        node = self.find_node(faculty_name)
        if node is None or node.get("type") != "faculty":
            return None
        node_id = node["id"]
        info = dict(node.get("properties", {}))
        courses = self.get_neighbors(node_id, relationship="TEACHES", direction="out")
        info["courses_taught"] = [n["node"].get("properties", {}) for n in courses]
        research = self.get_neighbors(node_id, relationship="RESEARCHES", direction="out")
        info["research_areas"] = [n["node"].get("properties", {}).get("name", "") for n in research]
        return info

    def get_course_info(self, course_query):
        node = self.find_node(course_query)
        if node is None or node.get("type") != "course":
            return None
        node_id = node["id"]
        info = dict(node.get("properties", {}))
        teachers = self.get_neighbors(node_id, relationship="TEACHES", direction="in")
        info["taught_by"] = [n["node"].get("properties", {}).get("name", "") for n in teachers]
        prereqs = self.get_neighbors(node_id, relationship="MAY_REQUIRE", direction="out")
        info["prerequisites"] = [
            n["node"].get("properties", {}).get("code", "") or
            n["node"].get("properties", {}).get("full_text", "")
            for n in prereqs
        ]
        return info

    def search(self, query, top_k=5):
        results = []

        # Course codes
        for code in re.findall(r"CSE\s*\d{3}", query, re.IGNORECASE):
            code_norm = code.upper().replace("  ", " ")
            info = self.get_course_info(code_norm)
            if info:
                results.append({
                    "chunk_id": f"kg_course_{code_norm.replace(' ', '_')}",
                    "text": self._format_course_info(info),
                    "metadata": {"source_type": "knowledge_graph", "entity_type": "course"},
                    "score": 1.0,
                })

        # Faculty names
        query_lower = query.lower()
        for name, node_id in self.node_index.items():
            node = self.nodes.get(node_id, {})
            if node.get("type") == "faculty":
                name_parts = name.split()
                if any(part in query_lower for part in name_parts if len(part) > 2):
                    info = self.get_faculty_info(name)
                    if info:
                        results.append({
                            "chunk_id": f"kg_faculty_{node_id}",
                            "text": self._format_faculty_info(info),
                            "metadata": {"source_type": "knowledge_graph", "entity_type": "faculty"},
                            "score": 0.9,
                        })

        # Research areas
        for name, node_id in self.node_index.items():
            node = self.nodes.get(node_id, {})
            if node.get("type") in ("research_area", "research_topic"):
                if name in query_lower or any(w in query_lower for w in name.split() if len(w) > 3):
                    props = node.get("properties", {})
                    text = f"Research Area: {props.get('name', '')}"
                    if props.get("description"):
                        text += f"\n{props['description']}"
                    faculty_in_area = self.get_neighbors(node_id, relationship="RESEARCHES", direction="in")
                    if faculty_in_area:
                        names = [n["node"].get("properties", {}).get("name", "") for n in faculty_in_area]
                        text += f"\nFaculty: {', '.join(names)}"
                    results.append({
                        "chunk_id": f"kg_research_{node_id}",
                        "text": text,
                        "metadata": {"source_type": "knowledge_graph", "entity_type": "research_area"},
                        "score": 0.8,
                    })

        seen = set()
        unique = []
        for r in results:
            if r["chunk_id"] not in seen:
                seen.add(r["chunk_id"])
                unique.append(r)
        return unique[:top_k]

    def _format_faculty_info(self, info):
        parts = [f"Faculty: {info.get('name', '')}"]
        for key, label in [("title", "Title"), ("email", "Email"), ("office", "Office")]:
            if info.get(key):
                parts.append(f"{label}: {info[key]}")
        if info.get("research_areas"):
            parts.append(f"Research Areas: {', '.join(info['research_areas'])}")
        if info.get("courses_taught"):
            cs = [f"{c.get('code', '')} {c.get('name', c.get('full_text', ''))}".strip() for c in info["courses_taught"]]
            parts.append(f"Courses Taught: {', '.join(cs)}")
        if info.get("rmp_rating"):
            parts.append(f"RateMyProfessors Rating: {info['rmp_rating']}/5.0")
        if info.get("rmp_difficulty"):
            parts.append(f"Difficulty: {info['rmp_difficulty']}/5.0")
        if info.get("rmp_tags"):
            parts.append(f"Student Tags: {', '.join(info['rmp_tags'])}")
        return "\n".join(parts)

    def _format_course_info(self, info):
        parts = []
        if info.get("code"):
            parts.append(f"Course: {info['code']}")
        if info.get("name"):
            parts.append(f"Name: {info['name']}")
        if info.get("full_text"):
            parts.append(f"Description: {info['full_text']}")
        if info.get("taught_by"):
            parts.append(f"Taught By: {', '.join(info['taught_by'])}")
        if info.get("prerequisites"):
            parts.append(f"Prerequisites: {', '.join(info['prerequisites'])}")
        return "\n".join(parts)


def run():
    print("KG RETRIEVER: Loading knowledge graph")
    retriever = KnowledgeGraphRetriever()
    retriever.load()
    return retriever