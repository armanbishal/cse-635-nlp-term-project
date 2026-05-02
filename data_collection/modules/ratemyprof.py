import time
import json
import requests
from config import DELAY_BETWEEN_REQUESTS
from utils import save_json, save_csv, get_output_dir

MODULE_NAME = "ratemyprof"

UB_SCHOOL_ID = "U2Nob29sLTE0NTk=" 

# RateMyProfessors GraphQL endpoint
RMP_GRAPHQL_URL = "https://www.ratemyprofessors.com/graphql"

RMP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Authorization": "Basic dGVzdDp0ZXN0",
    "Content-Type": "application/json",
}

def search_professor(name, school_id=UB_SCHOOL_ID):

    query = """
    query NewSearchTeachersQuery($text: String!, $schoolID: ID!) {
        newSearch {
            teachers(query: {text: $text, schoolID: $schoolID}) {
                edges {
                    node {
                        id
                        firstName
                        lastName
                        school {
                            name
                            id
                        }
                        department
                        avgRating
                        avgDifficulty
                        wouldTakeAgainPercent
                        numRatings
                        teacherRatingTags {
                            tagName
                            tagCount
                        }
                    }
                }
            }
        }
    }
    """

    variables = {
        "text": name,
        "schoolID": school_id,
    }

    payload = {
        "query": query,
        "variables": variables,
    }

    try:
        response = requests.post(
            RMP_GRAPHQL_URL,
            headers=RMP_HEADERS,
            json=payload,
            timeout=10,
        )

        if response.status_code != 200:
            print(f"      [WARN] RMP returned status {response.status_code}")
            return None

        data = response.json()

        edges = data.get("data", {}).get("newSearch", {}).get("teachers", {}).get("edges", [])

        if len(edges) == 0:
            return None

        return edges[0]["node"]

    except requests.exceptions.Timeout:
        print(f"RMP timeout for {name}")
        return None

    except Exception as e:
        print(f"RMP error: {str(e)[:40]}")
        return None

def get_rating_for_faculty(faculty_name):

    result = {
        "name": faculty_name,
        "found_on_rmp": False,
        "rmp_name": "",
        "overall_rating": None,
        "difficulty": None,
        "would_take_again_pct": None,
        "num_ratings": 0,
        "department": "",
        "top_tags": [],
    }

    prof_data = search_professor(faculty_name)

    if prof_data is None:
        return result

    result["found_on_rmp"] = True
    result["rmp_name"] = prof_data.get("firstName", "") + " " + prof_data.get("lastName", "")
    result["overall_rating"] = prof_data.get("avgRating", None)
    result["difficulty"] = prof_data.get("avgDifficulty", None)
    result["num_ratings"] = prof_data.get("numRatings", 0)
    result["department"] = prof_data.get("department", "")

    wta = prof_data.get("wouldTakeAgainPercent", -1)
    if wta >= 0:
        result["would_take_again_pct"] = round(wta, 1)

    tags = prof_data.get("teacherRatingTags", [])
    if tags is not None:
        sorted_tags = sorted(tags, key=lambda t: t.get("tagCount", 0), reverse=True)
        top_tags = []
        for tag in sorted_tags[:5]:
            tag_name = tag.get("tagName", "")
            if tag_name != "":
                top_tags.append(tag_name)
        result["top_tags"] = top_tags

    return result


def run(faculty_list=None):

    print("MODULE: RateMyProfessors Ratings")

    if faculty_list is None:
        import os
        faculty_file = os.path.join("output", "faculty", "faculty.json")

        if not os.path.exists(faculty_file):
            print("  ERROR: No faculty data found.")
            print("  Run the faculty module first: python main.py --module faculty")
            return []

        with open(faculty_file, "r", encoding="utf-8") as f:
            faculty_list = json.load(f)

    print(f"Looking up {len(faculty_list)} faculty members on RateMyProfessors...")

    ratings = []
    found_count = 0

    for i, faculty in enumerate(faculty_list):
        name = faculty.get("name", "")

        if name == "" or name == "Unknown":
            continue

        print(f"  [{i+1:2d}/{len(faculty_list)}] {name:30s}", end="")

        rating = get_rating_for_faculty(name)
        ratings.append(rating)

        if rating["found_on_rmp"]:
            found_count = found_count + 1
            overall = rating["overall_rating"]
            num = rating["num_ratings"]
            print(f" → {overall}/5.0 ({num} ratings)")
        else:
            print(f" → not found")

        time.sleep(DELAY_BETWEEN_REQUESTS)

    save_json(ratings, MODULE_NAME, "ratings.json")

    csv_rows = []
    columns = [
        "name", "found_on_rmp", "rmp_name", "overall_rating",
        "difficulty", "would_take_again_pct", "num_ratings",
        "department", "top_tags"
    ]

    for r in ratings:
        row = {}
        for col in columns:
            value = r.get(col, "")
            if isinstance(value, list):
                row[col] = "; ".join(value)
            elif isinstance(value, bool):
                row[col] = str(value)
            elif value is None:
                row[col] = ""
            else:
                row[col] = value
        csv_rows.append(row)

    save_csv(csv_rows, columns, MODULE_NAME, "ratings.csv")

    print(f"\nResults:")
    print(f"Faculty searched:   {len(ratings)}")
    print(f"Found on RMP:       {found_count}")
    print(f"Not found:          {len(ratings) - found_count}")

    return ratings