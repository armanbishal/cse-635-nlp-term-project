import sys
import time

from modules import faculty
from modules import pages
from modules import courses
from modules import research
from modules import pdfs
from modules import ratemyprof
from modules import knowledge_graph
from merge import run as run_merge


AVAILABLE_MODULES = [
    "faculty", "pages", "courses", "research",
    "pdfs", "ratemyprof", "knowledge_graph", "merge"
]


def print_banner():
    print("Start")

def run_all():

    start_time = time.time()
    print_banner()

    print("PHASE 1: Data Collection")

    general_pages, pdf_links = pages.run()
    faculty_data = faculty.run()
    course_data = courses.run()
    research_data = research.run()
    pdf_data = pdfs.run(pdf_links=pdf_links)
    rmp_data = ratemyprof.run(faculty_list=faculty_data)

    print("PHASE 2: Knowledge Graph Construction")

    graph_data = knowledge_graph.run()

    print("PHASE 3: Data Merging")

    merged = run_merge()

    elapsed = time.time() - start_time
    minutes = int(elapsed // 60)
    seconds = int(elapsed % 60)

    print("GG")
    print(f"\nTime elapsed: {minutes}m {seconds}s")
    print(f"Total documents: {merged['metadata']['total_documents']}")
    print(f"Knowledge graph nodes: {graph_data['stats']['total_nodes']}")
    print(f"Knowledge graph edges: {graph_data['stats']['total_edges']}")
    print()


def run_single_module(module_name):

    print_banner()
    print(f"Running module: {module_name}\n")

    if module_name == "faculty":
        faculty.run()

    elif module_name == "pages":
        pages.run()

    elif module_name == "courses":
        courses.run()

    elif module_name == "research":
        research.run()

    elif module_name == "pdfs":
        pdfs.run()

    elif module_name == "ratemyprof":
        ratemyprof.run()

    elif module_name == "knowledge_graph":
        knowledge_graph.run()

    elif module_name == "merge":
        run_merge()

    else:
        print(f"Unknown module: {module_name}")
        print(f"Available: {', '.join(AVAILABLE_MODULES)}")
        sys.exit(1)

    print("\GG.")


if __name__ == "__main__":

    if len(sys.argv) >= 3 and sys.argv[1] == "--module":
        module_name = sys.argv[2]
        run_single_module(module_name)

    elif len(sys.argv) == 1:
        run_all()

    else:
        print("Usage:")
        print("python main.py                          # run all modules")
        print("python main.py --module <module_name>   # run one module")
        print()
        print(f"Available modules: {', '.join(AVAILABLE_MODULES)}")