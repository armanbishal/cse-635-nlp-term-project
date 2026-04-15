# builds a networkx graph from the scraped JSON output
# nodes = faculty, courses, research areas, labs
# edges = TEACHES, HAS_PREREQ, RESEARCHES, etc.

import json
import re
import argparse
import logging
from pathlib import Path
from typing import Any

import networkx as nx
from networkx.readwrite import json_graph

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


# string constants so we dont mistype node/edge types later
class NodeType:
    FACULTY       = "Faculty"
    COURSE        = "Course"
    RESEARCH_AREA = "ResearchArea"
    LAB           = "Lab"


class EdgeType:
    TEACHES         = "TEACHES"
    HAS_PREREQ      = "HAS_PREREQ"
    BELONGS_TO_AREA = "BELONGS_TO_AREA"
    AFFILIATED_WITH = "AFFILIATED_WITH"
    RELATED_COURSE  = "RELATED_COURSE"
    RESEARCHES      = "RESEARCHES"


COURSE_CODE_RE = re.compile(r"\b(CSE|EE|MTH|MGS|IE)\s?\d{3,4}\b", re.IGNORECASE)


def normalize_course_code(raw: str) -> str:
    # "cse574" or "CSE574" -> "CSE 574"
    raw = raw.upper().strip()
    m = COURSE_CODE_RE.search(raw)
    if m:
        code = m.group(0).upper()
        code = re.sub(r"([A-Z]+)(\d)", r"\1 \2", code)
        return code
    return raw


def clean_name(raw: str) -> str:
    # scraper sometimes produces "PhDPhD Bina Ramamurthy" - strip that
    raw = re.sub(r"PhD\s*PhD", "", raw, flags=re.IGNORECASE).strip()
    raw = re.sub(r"^PhD\s*", "", raw, flags=re.IGNORECASE).strip()
    return raw


def clean_research_interests(interests: list[str]) -> list[str]:
    # some entries come in as "Research Topics Machine Learning" etc.
    cleaned = []
    for item in interests:
        item = re.sub(r"^Research\s*Topics?\s*", "", item, flags=re.IGNORECASE).strip()
        if item:
            cleaned.append(item)
    return cleaned


# consistent node ID format for each type
def faculty_node_id(name: str) -> str:
    return f"faculty::{clean_name(name).lower().replace(' ', '_')}"

def course_node_id(code: str) -> str:
    return f"course::{normalize_course_code(code).replace(' ', '_')}"

def area_node_id(area: str) -> str:
    return f"area::{area.lower().strip().replace(' ', '_')}"

def lab_node_id(lab: str) -> str:
    return f"lab::{lab.lower().strip().replace(' ', '_')}"


class KnowledgeGraphBuilder:
    def __init__(self):
        self.G = nx.DiGraph()
        self._course_title_map: dict[str, str] = {}

    def add_faculty(self, faculty_records: list[dict]) -> None:
        log.info("Adding %d faculty nodes ...", len(faculty_records))
        for rec in faculty_records:
            name = clean_name(rec.get("name", rec.get("name_raw", "")))
            node_id = faculty_node_id(name)
            interests = clean_research_interests(rec.get("research_interests", []))
            rmp_rating = rec.get("rmp_rating", None)  # None if RMP not scraped yet
            rmp_diff = rec.get("rmp_difficulty", None)

            self.G.add_node(
                node_id,
                type=NodeType.FACULTY,
                name=name,
                email=rec.get("email", ""),
                office=rec.get("office", ""),
                profile_url=rec.get("profile_url", ""),
                research_interests=interests,
                rmp_rating=rmp_rating,
                rmp_difficulty=rmp_diff,
                websites=rec.get("websites", []),
            )

            for interest in interests:
                a_id = area_node_id(interest)
                if not self.G.has_node(a_id):
                    self.G.add_node(a_id, type=NodeType.RESEARCH_AREA, name=interest)
                self.G.add_edge(node_id, a_id, relation=EdgeType.RESEARCHES)

    def add_courses(self, course_records: list[dict]) -> None:
        log.info("Adding %d course nodes ...", len(course_records))
        for rec in course_records:
            raw_code = rec.get("code", rec.get("course_id", ""))
            if not raw_code:
                continue
            code = normalize_course_code(raw_code)
            node_id = course_node_id(code)
            title = rec.get("title", rec.get("name", ""))
            prereqs = rec.get("prerequisites", [])
            areas = rec.get("research_areas", rec.get("areas", []))
            instructors = rec.get("instructors", rec.get("faculty", []))

            self._course_title_map[code] = title
            self.G.add_node(
                node_id,
                type=NodeType.COURSE,
                code=code,
                title=title,
                credits=rec.get("credits", None),
                description=rec.get("description", ""),
                raw_prerequisites=prereqs,
            )

            for prereq_raw in prereqs:
                prereq_code = normalize_course_code(str(prereq_raw))
                p_id = course_node_id(prereq_code)
                if not self.G.has_node(p_id):
                    # stub node, will get filled in when we process that course
                    self.G.add_node(p_id, type=NodeType.COURSE, code=prereq_code,
                                    title="", credits=None, description="")
                self.G.add_edge(node_id, p_id, relation=EdgeType.HAS_PREREQ)

            for area in areas:
                a_id = area_node_id(area)
                if not self.G.has_node(a_id):
                    self.G.add_node(a_id, type=NodeType.RESEARCH_AREA, name=area)
                self.G.add_edge(node_id, a_id, relation=EdgeType.BELONGS_TO_AREA)

            for instr in instructors:
                f_id = faculty_node_id(str(instr))
                if not self.G.has_node(f_id):
                    self.G.add_node(f_id, type=NodeType.FACULTY, name=str(instr))
                self.G.add_edge(f_id, node_id, relation=EdgeType.TEACHES)

    def link_faculty_courses(self, faculty_records: list[dict]) -> None:
        # faculty.json has its own courses_taught list, handle that separately
        # from the instructor field in courses.json - both give TEACHES edges
        log.info("Linking faculty -> courses ...")
        for rec in faculty_records:
            name = clean_name(rec.get("name", rec.get("name_raw", "")))
            f_id = faculty_node_id(name)
            for raw in rec.get("courses_taught", []):
                for raw_code in COURSE_CODE_RE.findall(str(raw)):
                    code = normalize_course_code(raw_code)
                    c_id = course_node_id(code)
                    if not self.G.has_node(c_id):
                        self.G.add_node(c_id, type=NodeType.COURSE, code=code,
                                        title="", credits=None, description="")
                    if self.G.has_node(f_id):
                        self.G.add_edge(f_id, c_id, relation=EdgeType.TEACHES)

    def add_research(self, research_records: list[dict]) -> None:
        log.info("Adding %d research area / lab nodes ...", len(research_records))
        for rec in research_records:
            area_name = rec.get("area", rec.get("name", ""))
            a_id = area_node_id(area_name)
            if not self.G.has_node(a_id):
                self.G.add_node(a_id, type=NodeType.RESEARCH_AREA, name=area_name,
                                description=rec.get("description", ""),
                                url=rec.get("url", ""))
            else:
                # already created from faculty step, just fill in missing fields
                self.G.nodes[a_id].update(
                    description=rec.get("description", ""),
                    url=rec.get("url", ""),
                )

            for lab in rec.get("labs", []):
                lab_name = lab if isinstance(lab, str) else lab.get("name", "")
                l_id = lab_node_id(lab_name)
                if not self.G.has_node(l_id):
                    self.G.add_node(l_id, type=NodeType.LAB, name=lab_name)
                self.G.add_edge(l_id, a_id, relation=EdgeType.BELONGS_TO_AREA)

            for fac in rec.get("faculty", []):
                f_id = faculty_node_id(str(fac))
                if self.G.has_node(f_id):
                    self.G.add_edge(f_id, a_id, relation=EdgeType.RESEARCHES)

            for raw_code in rec.get("related_courses", []):
                c_id = course_node_id(normalize_course_code(str(raw_code)))
                if self.G.has_node(c_id):
                    self.G.add_edge(c_id, a_id, relation=EdgeType.BELONGS_TO_AREA)

    def build(self) -> nx.DiGraph:
        log.info("Graph built: %d nodes, %d edges",
                 self.G.number_of_nodes(), self.G.number_of_edges())
        return self.G

    def save(self, path: str) -> None:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        # edges="links" keeps it compatible with networkx 3.3+, default changed in 3.4
        data = json_graph.node_link_data(self.G, edges="links")
        with open(out, "w") as f:
            json.dump(data, f, indent=2)
        log.info("Graph saved -> %s", out)


class KnowledgeGraphQuerier:
    # used by phase4 for structured lookups without touching networkx directly

    def __init__(self, graph_path: str):
        with open(graph_path) as f:
            data = json.load(f)
        self.G: nx.DiGraph = json_graph.node_link_graph(data, edges="links")
        log.info("KG loaded: %d nodes, %d edges", self.G.number_of_nodes(), self.G.number_of_edges())

    def get_node(self, node_id: str) -> dict | None:
        return dict(self.G.nodes[node_id]) if self.G.has_node(node_id) else None

    def get_course_info(self, code: str) -> dict | None:
        return self.get_node(course_node_id(code))

    def get_faculty_info(self, name: str) -> dict | None:
        return self.get_node(faculty_node_id(name))

    def who_teaches(self, code: str) -> list[dict]:
        c_id = course_node_id(code)
        return [
            dict(self.G.nodes[src])
            for src, _, data in self.G.in_edges(c_id, data=True)
            if data.get("relation") == EdgeType.TEACHES
            and self.G.nodes[src].get("type") == NodeType.FACULTY
        ]

    def courses_by_faculty(self, name: str) -> list[dict]:
        f_id = faculty_node_id(name)
        return [
            dict(self.G.nodes[tgt])
            for _, tgt, data in self.G.out_edges(f_id, data=True)
            if data.get("relation") == EdgeType.TEACHES
        ]

    def prerequisites(self, code: str) -> list[dict]:
        c_id = course_node_id(code)
        return [
            dict(self.G.nodes[tgt])
            for _, tgt, data in self.G.out_edges(c_id, data=True)
            if data.get("relation") == EdgeType.HAS_PREREQ
        ]

    def research_areas_for_faculty(self, name: str) -> list[dict]:
        f_id = faculty_node_id(name)
        return [
            dict(self.G.nodes[tgt])
            for _, tgt, data in self.G.out_edges(f_id, data=True)
            if data.get("relation") == EdgeType.RESEARCHES
        ]

    def faculty_for_area(self, area: str) -> list[dict]:
        a_id = area_node_id(area)
        return [
            dict(self.G.nodes[src])
            for src, _, data in self.G.in_edges(a_id, data=True)
            if data.get("relation") == EdgeType.RESEARCHES
            and self.G.nodes[src].get("type") == NodeType.FACULTY
        ]

    def related_courses_for_faculty(self, name: str) -> list[dict]:
        # two hops: faculty -> area -> courses in that area
        areas = self.research_areas_for_faculty(name)
        related: list[dict] = []
        for area in areas:
            a_id = area_node_id(area.get("name", ""))
            for src, _, data in self.G.in_edges(a_id, data=True):
                if self.G.nodes[src].get("type") == NodeType.COURSE:
                    related.append(dict(self.G.nodes[src]))
        return related

    def subgraph_context(self, code: str) -> dict:
        course = self.get_course_info(code) or {}
        return {
            "course":      course,
            "instructors": self.who_teaches(code),
            "prereqs":     self.prerequisites(code),
            "areas": [
                dict(self.G.nodes[tgt])
                for _, tgt, d in self.G.out_edges(course_node_id(code), data=True)
                if d.get("relation") == EdgeType.BELONGS_TO_AREA
            ],
        }

    def keyword_search_nodes(self, keyword: str, node_type: str | None = None) -> list[dict]:
        # fallback when vector search misses something - just substring match
        kw = keyword.lower()
        results = []
        for nid, attrs in self.G.nodes(data=True):
            if node_type and attrs.get("type") != node_type:
                continue
            combined = " ".join(str(v) for v in attrs.values()).lower()
            if kw in combined:
                results.append({"id": nid, **attrs})
        return results


def load_json(path: str | None) -> list[dict]:
    if not path or not Path(path).exists():
        return []
    with open(path) as f:
        data = json.load(f)
    return data if isinstance(data, list) else list(data.values())


def main():
    parser = argparse.ArgumentParser(description="Build the UB-CSE Knowledge Graph")
    parser.add_argument("--faculty",  default="output/faculty/faculty.json")
    parser.add_argument("--courses",  default="output/courses/courses.json")
    parser.add_argument("--research", default="output/research/research.json")
    parser.add_argument("--out",      default="output/knowledge_graph/graph.json")
    args = parser.parse_args()

    faculty_records  = load_json(args.faculty)
    course_records   = load_json(args.courses)
    research_records = load_json(args.research)

    builder = KnowledgeGraphBuilder()
    builder.add_faculty(faculty_records)
    builder.add_courses(course_records)
    builder.link_faculty_courses(faculty_records)
    builder.add_research(research_records)

    G = builder.build()
    builder.save(args.out)

    type_counts: dict[str, int] = {}
    for _, attrs in G.nodes(data=True):
        t = attrs.get("type", "Unknown")
        type_counts[t] = type_counts.get(t, 0) + 1
    log.info("Node type distribution: %s", type_counts)


if __name__ == "__main__":
    main()
