import os
import json
import re

from utils import save_json, get_output_dir
from config import OUTPUT_BASE_DIR


MODULE_NAME = "knowledge_graph"

class GraphBuilder:

    def __init__(self):
        self.nodes = {}
        self.edges = []

    def add_node(self, node_id, node_type, properties):

        if node_id not in self.nodes:
            self.nodes[node_id] = {
                "id": node_id,
                "type": node_type,
                "properties": properties,
            }
        else:

            for key in properties:
                self.nodes[node_id]["properties"][key] = properties[key]

    def add_edge(self, source_id, target_id, relationship, properties=None):

        if properties is None:
            properties = {}

        edge = {
            "source": source_id,
            "target": target_id,
            "relationship": relationship,
            "properties": properties,
        }

        for existing in self.edges:
            if (existing["source"] == source_id and
                existing["target"] == target_id and
                existing["relationship"] == relationship):
                return

        self.edges.append(edge)

    def get_stats(self):
        """Get summary statistics of the graph."""
        node_types = {}
        for node in self.nodes.values():
            t = node["type"]
            if t not in node_types:
                node_types[t] = 0
            node_types[t] = node_types[t] + 1

        edge_types = {}
        for edge in self.edges:
            r = edge["relationship"]
            if r not in edge_types:
                edge_types[r] = 0
            edge_types[r] = edge_types[r] + 1

        return {
            "total_nodes": len(self.nodes),
            "total_edges": len(self.edges),
            "node_types": node_types,
            "edge_types": edge_types,
        }

    def to_dict(self):
        """Export the graph as a dict."""
        return {
            "nodes": list(self.nodes.values()),
            "edges": self.edges,
            "stats": self.get_stats(),
        }

def make_id(prefix, name):

    clean = name.lower().strip()
    clean = re.sub(r"[^a-z0-9]+", "_", clean)
    clean = clean.strip("_")
    return prefix + "_" + clean


def extract_course_code(text):

    match = re.search(r"(CSE\s*\d{3})", text, re.IGNORECASE)
    if match:
        code = match.group(1).upper().replace("  ", " ")
        return code
    return None

def build_faculty_nodes(graph, faculty_list):
    print("Adding faculty nodes")

    for faculty in faculty_list:
        name = faculty.get("name", "")
        if name == "" or name == "Unknown":
            continue

        node_id = make_id("faculty", name)

        properties = {
            "name": name,
            "title": faculty.get("title", ""),
            "email": faculty.get("email", ""),
            "office": faculty.get("office", ""),
            "department": faculty.get("department", ""),
            "profile_url": faculty.get("profile_url", ""),
        }

        graph.add_node(node_id, "faculty", properties)

        for interest in faculty.get("research_interests", []):
            interest_id = make_id("research_area", interest)
            graph.add_node(interest_id, "research_area", {"name": interest})
            graph.add_edge(node_id, interest_id, "RESEARCHES")

        for course_text in faculty.get("courses_taught", []):
            course_code = extract_course_code(course_text)

            if course_code is not None:
                course_id = make_id("course", course_code)
                graph.add_node(course_id, "course", {
                    "code": course_code,
                    "full_text": course_text,
                })
                graph.add_edge(node_id, course_id, "TEACHES")
            else:
                course_id = make_id("course", course_text[:50])
                graph.add_node(course_id, "course", {
                    "full_text": course_text,
                })
                graph.add_edge(node_id, course_id, "TEACHES")

    print(f"    Added {len(faculty_list)} faculty nodes")


def build_course_nodes(graph, courses_data):
    print("Adding course nodes from catalog")

    course_count = 0

    for page in courses_data:
        for item in page.get("course_items", []):
            course_code = extract_course_code(item)

            if course_code is not None:
                course_id = make_id("course", course_code)
                graph.add_node(course_id, "course", {
                    "code": course_code,
                    "full_text": item,
                })
                course_count = course_count + 1

        for table in page.get("tables", []):
            for row in table:
                row_text = " ".join(row)
                course_code = extract_course_code(row_text)

                if course_code is not None:
                    course_id = make_id("course", course_code)

                    properties = {
                        "code": course_code,
                        "full_text": row_text,
                    }

                    if len(row) >= 2:
                        properties["name"] = row[1] if row[1] != "" else row_text

                    graph.add_node(course_id, "course", properties)
                    course_count = course_count + 1

        text = page.get("text", "")
        if "prerequisite" in text.lower() or "prereq" in text.lower():
            all_codes = re.findall(r"CSE\s*\d{3}", text, re.IGNORECASE)
            unique_codes = []
            for code in all_codes:
                normalized = code.upper().replace("  ", " ")
                if normalized not in unique_codes:
                    unique_codes.append(normalized)

            for i in range(len(unique_codes)):
                for j in range(i + 1, len(unique_codes)):
                    source_id = make_id("course", unique_codes[j])
                    target_id = make_id("course", unique_codes[i])
                    graph.add_edge(source_id, target_id, "MAY_REQUIRE")

    print(f"Processed {course_count} course entries")


def build_research_nodes(graph, research_data):
    print("Adding research area nodes...")

    for page in research_data:
        title = page.get("title", "")
        url = page.get("url", "")

        if title == "":
            continue

        node_id = make_id("research_topic", title)
        graph.add_node(node_id, "research_topic", {
            "name": title,
            "url": url,
            "description": page.get("text", "")[:500],
        })

        for link in page.get("related_links", []):
            link_text = link.get("text", "")
            link_url = link.get("url", "")

            if link_text != "":
                sub_id = make_id("research_topic", link_text)
                graph.add_node(sub_id, "research_topic", {
                    "name": link_text,
                    "url": link_url,
                })
                graph.add_edge(node_id, sub_id, "HAS_SUBTOPIC")

    print(f"Added research nodes from {len(research_data)} pages")


def build_rmp_edges(graph, ratings_data):
    print("Adding RMP ratings to faculty nodes...")

    updated = 0

    for rating in ratings_data:
        if not rating.get("found_on_rmp", False):
            continue

        name = rating.get("name", "")
        node_id = make_id("faculty", name)

        if node_id in graph.nodes:
            graph.nodes[node_id]["properties"]["rmp_rating"] = rating.get("overall_rating")
            graph.nodes[node_id]["properties"]["rmp_difficulty"] = rating.get("difficulty")
            graph.nodes[node_id]["properties"]["rmp_would_take_again"] = rating.get("would_take_again_pct")
            graph.nodes[node_id]["properties"]["rmp_num_ratings"] = rating.get("num_ratings")
            graph.nodes[node_id]["properties"]["rmp_tags"] = rating.get("top_tags", [])
            updated = updated + 1

    print(f"Updated {updated} faculty nodes with RMP data")

def run():
    print("MODULE: Knowledge Graph Builder")

    graph = GraphBuilder()

    faculty_file = os.path.join(OUTPUT_BASE_DIR, "faculty", "faculty.json")
    if os.path.exists(faculty_file):
        with open(faculty_file, "r", encoding="utf-8") as f:
            faculty_data = json.load(f)
        build_faculty_nodes(graph, faculty_data)
    else:
        print("No faculty data found")

    courses_file = os.path.join(OUTPUT_BASE_DIR, "courses", "courses.json")
    if os.path.exists(courses_file):
        with open(courses_file, "r", encoding="utf-8") as f:
            courses_data = json.load(f)
        build_course_nodes(graph, courses_data.get("pages", []))
    else:
        print("No course data found")

    research_file = os.path.join(OUTPUT_BASE_DIR, "research", "research.json")
    if os.path.exists(research_file):
        with open(research_file, "r", encoding="utf-8") as f:
            research_data = json.load(f)
        build_research_nodes(graph, research_data.get("pages", []))
    else:
        print("No research data found")

    rmp_file = os.path.join(OUTPUT_BASE_DIR, "ratemyprof", "ratings.json")
    if os.path.exists(rmp_file):
        with open(rmp_file, "r", encoding="utf-8") as f:
            rmp_data = json.load(f)
        build_rmp_edges(graph, rmp_data)
    else:
        print("No RMP data found")

    graph_data = graph.to_dict()

    save_json(list(graph.nodes.values()), MODULE_NAME, "nodes.json")
    save_json(graph.edges, MODULE_NAME, "edges.json")
    save_json(graph_data, MODULE_NAME, "graph.json")
    stats = graph.get_stats()

    print(f"\nGraph Statistics:")
    print(f"Total nodes: {stats['total_nodes']}")
    print(f"Total edges: {stats['total_edges']}")

    print(f"\nNode types:")
    for node_type, count in stats["node_types"].items():
        print(f"{node_type:20s} {count}")

    print(f"\nEdge types:")
    for edge_type, count in stats["edge_types"].items():
        print(f"{edge_type:20s} {count}")

    return graph_data
