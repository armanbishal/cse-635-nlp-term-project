import os
import json
import re
from datetime import datetime

from config import DIALOG_STATE_DIR


class DialogState:

    def __init__(self, session_id="default"):
        self.session_id = session_id
        self.turn_count = 0

        self.history = []

        self.entities = {
            "faculty_mentioned": [],
            "courses_mentioned": [],
            "programs_mentioned": [],
            "topics": [],
        }

        self.last_faculty = None
        self.last_course = None
        self.last_program = None

        self.phase = "greeting" 
        self.confirmed_facts = []
        self.personalization_enabled = False
        self.user_profile = {} 

    def update_from_query(self, query):
        self.turn_count += 1
        self.history.append({"role": "user", "content": query})

        courses = re.findall(r"CSE\s*\d{3}", query, re.IGNORECASE)
        for c in courses:
            c_norm = c.upper().replace("  ", " ")
            if c_norm not in self.entities["courses_mentioned"]:
                self.entities["courses_mentioned"].append(c_norm)
            self.last_course = c_norm

        topic_map = {
            "admissions": ["admission", "apply", "application", "gpa", "gre", "toefl", "deadline"],
            "courses": ["course", "class", "schedule", "prerequisite", "credit", "syllabus"],
            "faculty": ["professor", "faculty", "instructor", "teach", "office hours", "research interest"],
            "research": ["research", "lab", "publication", "paper"],
            "programs": ["program", "degree", "ms", "phd", "bs", "ba", "minor", "specialization"],
            "ratings": ["rating", "rate my professor", "difficulty", "review"],
        }
        query_lower = query.lower()
        for topic, keywords in topic_map.items():
            if any(kw in query_lower for kw in keywords):
                if topic not in self.entities["topics"]:
                    self.entities["topics"].append(topic)

        # Update phase
        if self.turn_count <= 1:
            self.phase = "information_gathering"
        elif self.turn_count > 1:
            self.phase = "follow_up"

    def update_from_response(self, response):
        """Track what the assistant said."""
        self.history.append({"role": "assistant", "content": response})

        # Extract any faculty names or courses mentioned in the response
        # (so we can resolve coreferences in follow-ups)
        courses_in_response = re.findall(r"CSE\s*\d{3}", response, re.IGNORECASE)
        for c in courses_in_response:
            c_norm = c.upper().replace("  ", " ")
            if c_norm not in self.entities["courses_mentioned"]:
                self.entities["courses_mentioned"].append(c_norm)
            self.last_course = c_norm

    def resolve_coreferences(self, query):
        query_lower = query.lower()

        pronouns = ["their", "his", "her", "them", "the professor", "that professor", "that faculty"]
        if self.last_faculty and any(p in query_lower for p in pronouns):
            for p in pronouns:
                if p in query_lower:
                    query = query.replace(p, self.last_faculty)
                    query = query.replace(p.capitalize(), self.last_faculty)
                    break

        course_refs = ["that course", "the course", "this course"]
        if self.last_course and any(r in query_lower for r in course_refs):
            for r in course_refs:
                if r in query_lower:
                    query = query.replace(r, self.last_course)
                    break

        program_refs = ["that program", "the program", "this program"]
        if self.last_program and any(r in query_lower for r in program_refs):
            for r in program_refs:
                if r in query_lower:
                    query = query.replace(r, self.last_program)
                    break

        return query

    def get_state_summary(self):
        parts = []
        parts.append(f"[DIALOG STATE — Turn {self.turn_count}, Phase: {self.phase}]")

        if self.entities["courses_mentioned"]:
            parts.append(f"Courses discussed: {', '.join(self.entities['courses_mentioned'])}")
        if self.entities["faculty_mentioned"]:
            parts.append(f"Faculty discussed: {', '.join(self.entities['faculty_mentioned'])}")
        if self.entities["programs_mentioned"]:
            parts.append(f"Programs discussed: {', '.join(self.entities['programs_mentioned'])}")
        if self.entities["topics"]:
            parts.append(f"Topics covered: {', '.join(self.entities['topics'])}")
        if self.confirmed_facts:
            parts.append(f"Confirmed facts: {'; '.join(self.confirmed_facts[-5:])}")
        if self.personalization_enabled and self.user_profile:
            parts.append(f"User profile: {json.dumps(self.user_profile)}")

        return "\n".join(parts)

    def get_conversation_history_text(self, max_turns=5):
        recent = self.history[-(max_turns * 2):]
        if not recent:
            return ""
        parts = ["Previous conversation:"]
        for msg in recent:
            role = "Student" if msg["role"] == "user" else "Assistant"
            parts.append(f"{role}: {msg['content']}")
        return "\n".join(parts)

    def to_json(self):
        return {
            "turn_count": self.turn_count,
            "phase": self.phase,
            "entities": self.entities,
            "last_faculty": self.last_faculty,
            "last_course": self.last_course,
            "last_program": self.last_program,
            "confirmed_facts": self.confirmed_facts,
            "personalization_enabled": self.personalization_enabled,
            "user_profile": self.user_profile,
        }

    def save(self):
        os.makedirs(DIALOG_STATE_DIR, exist_ok=True)
        path = os.path.join(DIALOG_STATE_DIR, f"state_{self.session_id}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({
                "session_id": self.session_id,
                "history": self.history,
                "state": self.to_json(),
                "saved_at": datetime.now().isoformat(),
            }, f, indent=2)

    def load(self):
        path = os.path.join(DIALOG_STATE_DIR, f"state_{self.session_id}.json")
        if not os.path.exists(path):
            return False
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.history = data.get("history", [])
        state = data.get("state", {})
        self.turn_count = state.get("turn_count", 0)
        self.phase = state.get("phase", "greeting")
        self.entities = state.get("entities", self.entities)
        self.last_faculty = state.get("last_faculty")
        self.last_course = state.get("last_course")
        self.last_program = state.get("last_program")
        self.confirmed_facts = state.get("confirmed_facts", [])
        self.personalization_enabled = state.get("personalization_enabled", False)
        self.user_profile = state.get("user_profile", {})
        return True