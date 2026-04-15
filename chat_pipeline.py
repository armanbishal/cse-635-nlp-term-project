# chat pipeline - ties everything together for a conversational interface
# each turn: rewrite query -> hybrid retreival -> gpt-4o generation -> feedback -> bandit update

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openai import OpenAI
from dotenv import load_dotenv

from phase4_retriever import HybridRetriever, RetrievedDoc, build_retrieval_pipeline

load_dotenv()

log = logging.getLogger(__name__)


@dataclass
class Turn:
    role:    str
    content: str


@dataclass
class UserProfile:
    # facts we learn about the student for personalization
    program:             str       = ""
    courses_of_interest: list[str] = field(default_factory=list)
    faculty_of_interest: list[str] = field(default_factory=list)
    research_areas:      list[str] = field(default_factory=list)
    misc:                dict      = field(default_factory=dict)

    def summary(self) -> str:
        parts = []
        if self.program:
            parts.append(f"Program: {self.program}")
        if self.courses_of_interest:
            parts.append(f"Interested in courses: {', '.join(self.courses_of_interest)}")
        if self.faculty_of_interest:
            parts.append(f"Interested in faculty: {', '.join(self.faculty_of_interest)}")
        if self.research_areas:
            parts.append(f"Research areas of interest: {', '.join(self.research_areas)}")
        for k, v in self.misc.items():
            parts.append(f"{k}: {v}")
        return "; ".join(parts) if parts else ""


class DialogueMemory:
    WINDOW_SIZE = 6  # keep last N turns so we dont blow up the context

    def __init__(self, personalised: bool = False):
        self.turns:        list[Turn]  = []
        self.profile:      UserProfile = UserProfile()
        self.personalised: bool        = personalised

    def add_turn(self, role: str, content: str) -> None:
        self.turns.append(Turn(role=role, content=content))
        if len(self.turns) > self.WINDOW_SIZE * 2:
            self.turns = self.turns[-self.WINDOW_SIZE * 2:]

    def rewrite_query(self, raw_query: str, llm: "OpenAI", model: str) -> str:
        # resolves pronouns/coreferences like "what about his office hours?"
        if not self.turns:
            return raw_query
        history_text = "\n".join(
            f"{t.role.upper()}: {t.content}" for t in self.turns[-4:]
        )
        prompt = (
            "Given this conversation history:\n"
            f"{history_text}\n\n"
            f"Rewrite the user's follow-up question as a fully self-contained query "
            f"that can be answered without the history. "
            f"Return ONLY the rewritten query, no explanation.\n\n"
            f"Follow-up question: {raw_query}"
        )
        resp = llm.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=128,
            temperature=0.0,
        )
        rewritten = resp.choices[0].message.content.strip()
        log.info("Query rewritten: '%s' -> '%s'", raw_query, rewritten)
        return rewritten

    def openai_history(self) -> list[dict]:
        return [{"role": t.role, "content": t.content} for t in self.turns]

    def extract_profile_facts(self, text: str, llm: "OpenAI", model: str) -> None:
        # pull student facts out of the message, only called when personalisaton is on
        prompt = (
            "Extract any of the following facts about the student from this message "
            "(return JSON only, null for missing fields):\n"
            '{"program": null, "courses_of_interest": [], '
            '"faculty_of_interest": [], "research_areas": []}\n\n'
            f"Message: {text}"
        )
        try:
            resp = llm.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=200,
                temperature=0.0,
                response_format={"type": "json_object"},
            )
            facts = json.loads(resp.choices[0].message.content)
            if facts.get("program"):
                self.profile.program = facts["program"]
            for c in facts.get("courses_of_interest") or []:
                if c and c not in self.profile.courses_of_interest:
                    self.profile.courses_of_interest.append(c)
            for f in facts.get("faculty_of_interest") or []:
                if f and f not in self.profile.faculty_of_interest:
                    self.profile.faculty_of_interest.append(f)
            for r in facts.get("research_areas") or []:
                if r and r not in self.profile.research_areas:
                    self.profile.research_areas.append(r)
        except Exception as e:
            log.warning("Profile extraction failed: %s", e)


SYSTEM_BASE = """You are a helpful academic assistant for the Computer Science \
and Engineering (CSE) Department at the University at Buffalo (UB).

Answer questions about CSE courses, degree programs, faculty, research areas, \
and departmental policies using ONLY the provided context passages.

If the context does not contain enough information to answer, say so honestly \
rather than speculating. Do not fabricate course codes, credit requirements, \
or faculty details."""


def build_system_prompt(profile: UserProfile | None = None) -> str:
    prompt = SYSTEM_BASE
    if profile:
        summary = profile.summary()
        if summary:
            prompt += f"\n\nStudent profile (use to personalise answers): {summary}"
    return prompt


def build_user_prompt(query: str, passages: list[RetrievedDoc]) -> str:
    context_block = "\n\n".join(
        f"[Source {i+1} | {p.arm}]\n{p.text}"
        for i, p in enumerate(passages)
    )
    return (
        f"Context passages:\n{context_block}\n\n"
        f"Question: {query}\n\n"
        "Answer (cite source numbers where relevant):"
    )


class ChatSession:

    INTRO_MSG = (
        "Hi! I'm the UB CSE assistant. I can help you with courses, programs, "
        "faculty, and research areas.\n\n"
        "Would you like to personalise your experience? "
        "If yes, I'll remember your program and interests to answer faster. (yes/no)"
    )

    def __init__(self, retriever: HybridRetriever, openai_key: str,
                 model: str = "gpt-4o", bandit_save_path: str | None = None):
        self.retriever  = retriever
        self.llm        = OpenAI(api_key=openai_key)
        self.model      = model
        self.memory     = DialogueMemory()
        self.last_docs:  list[RetrievedDoc] = []
        self.last_debug: dict[str, Any]     = {}
        self._awaiting_personalisation = True
        self.bandit_save_path = bandit_save_path

    def start(self) -> str:
        return self.INTRO_MSG

    def chat(self, user_input: str) -> tuple[str, dict]:
        user_input = user_input.strip()

        if self._awaiting_personalisation:
            self._awaiting_personalisation = False
            if user_input.lower().startswith("y"):
                self.memory.personalised = True
                reply = "Great! I'll personalise your experience as we chat. What would you like to know?"
            else:
                reply = "No problem! What would you like to know about UB CSE?"
            self.memory.add_turn("assistant", reply)
            return reply, {}

        if self.memory.personalised:
            self.memory.extract_profile_facts(user_input, self.llm, self.model)

        self.memory.add_turn("user", user_input)
        rewritten_query = self.memory.rewrite_query(user_input, self.llm, self.model)

        docs, debug = self.retriever.retrieve(rewritten_query, log_steps=True)
        self.last_docs  = docs
        self.last_debug = debug

        system_prompt = build_system_prompt(self.memory.profile if self.memory.personalised else None)
        user_prompt   = build_user_prompt(rewritten_query, docs)

        messages = (
            [{"role": "system", "content": system_prompt}]
            + self.memory.openai_history()[:-1]
            + [{"role": "user", "content": user_prompt}]
        )

        resp = self.llm.chat.completions.create(
            model=self.model, messages=messages, max_tokens=800, temperature=0.2,
        )
        reply = resp.choices[0].message.content.strip()
        self.memory.add_turn("assistant", reply)

        debug["rewritten_query"] = rewritten_query
        debug["personalised"]    = self.memory.personalised
        debug["profile"]         = self.memory.profile.summary()

        return reply, debug

    def feedback(self, liked: bool | None) -> None:
        if self.last_docs:
            self.retriever.record_feedback(self.last_docs, liked)
            if self.bandit_save_path:
                self.retriever.bandit.save(self.bandit_save_path)
            log.info("Feedback recorded: %s", liked)


def run_cli(
    chroma_dir:  str = "output/chroma_db",
    graph_path:  str = "output/knowledge_graph/graph.json",
    bandit_path: str = "output/bandit.pkl",
    openai_key:  str = "",
):
    logging.basicConfig(level=logging.INFO)
    openai_key = openai_key or os.environ.get("API_KEY", os.environ.get("OPENAI_API_KEY", ""))
    if not openai_key:
        raise ValueError("Set OPENAI_API_KEY or API_KEY in your .env file")

    retriever = build_retrieval_pipeline(
        chroma_dir=chroma_dir, graph_path=graph_path,
        openai_key=openai_key, bandit_path=bandit_path,
    )
    session = ChatSession(retriever=retriever, openai_key=openai_key,
                          bandit_save_path=bandit_path)

    print("\n" + "=" * 60)
    print(session.start())
    print("=" * 60 + "\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            break

        reply, debug = session.chat(user_input)
        print(f"\nAssistant: {reply}\n")

        if debug:
            print("-- Debug panel --")
            print(f"  Rewritten query : {debug.get('rewritten_query', '')}")
            print(f"  Arm counts      : {debug.get('arm_counts', {})}")
            print(f"  Bandit weights  : {debug.get('bandit_weights', {})}")
            print(f"  Top-3 after CE  :")
            for entry in debug.get("reranked_order", [])[:3]:
                print(f"    [{entry['arm']}|{entry['ce_score']}] {entry['snippet']}...")
            print("-" * 45 + "\n")

        fb = input("Feedback? (y/n/skip): ").strip().lower()
        if fb == "y":
            session.feedback(True)
        elif fb == "n":
            session.feedback(False)
        else:
            session.feedback(None)


if __name__ == "__main__":
    run_cli()
