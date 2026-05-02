import json
import time
from openai import OpenAI

from config import (
    LLM_MODEL, LLM_BASE_URL, OPENAI_API_KEY,
    PLANNER_TEMPERATURE, PLANNER_MAX_TOKENS,
    LLM_TEMPERATURE, LLM_MAX_TOKENS,
    CRITIC_TEMPERATURE, CRITIC_MAX_TOKENS,
    OUT_OF_SCOPE_RESPONSE,
)

try:
    from openai import OpenAI
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False


from openai import OpenAI

_CLIENT = None

def _get_client():
    global _CLIENT

    if _CLIENT is not None:
        return _CLIENT

    if not HAS_OPENAI:
        print("OpenAI package not installed")
        return None

    try:
        _CLIENT = OpenAI(
            api_key=OPENAI_API_KEY,
            base_url=LLM_BASE_URL or None,
        )
        return _CLIENT

    except Exception as e:
        print("Client initialization error:", e)
        return None

# ═══════════════════════════════════════════════════════════
#  AGENT 1: PLANNER
# ═══════════════════════════════════════════════════════════

PLANNER_SYSTEM_PROMPT = """You are a chatbot agent for the UB CSE Department Chatbot.
Your job is to analyze the user's query and produce a structured plan.

Given the user query and current dialog state, output a JSON object with:
{
  "thought": "Your reasoning about what the user wants",
  "query_type": "faculty|course|admissions|research|programs|ratings|general",
  "entities_needed": ["list of entities to look up"],
  "retrieval_strategy": "semantic|keyword|graph|hybrid",
  "response_strategy": "direct_answer|list_info|comparison|redirect_oos|clarify",
  "phase_instruction": "Instruction for the executor about tone and approach"
}

ONLY output valid JSON. No markdown, no explanation outside the JSON."""


def run_planner(query, dialog_state_summary, conversation_history=""):
    client = _get_client()
    if client is None:
        return {
            "thought": "No API key, using defaults",
            "query_type": "general",
            "entities_needed": [],
            "retrieval_strategy": "hybrid",
            "response_strategy": "direct_answer",
            "phase_instruction": "Answer the question based on available context.",
        }

    user_message = f"""CURRENT DIALOG STATE:
{dialog_state_summary}

{conversation_history}

USER QUERY: {query}

Produce your plan as JSON."""

    try:
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": PLANNER_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=PLANNER_TEMPERATURE,
            max_tokens=PLANNER_MAX_TOKENS,
        )

        raw = response.choices[0].message.content.strip()
        raw = raw.replace("```json", "").replace("```", "").strip()
        plan = json.loads(raw)
        return plan

    except (json.JSONDecodeError, Exception) as e:
        return {
            "thought": f"Planner error: {str(e)[:100]}, using defaults",
            "query_type": "general",
            "entities_needed": [],
            "retrieval_strategy": "hybrid",
            "response_strategy": "direct_answer",
            "phase_instruction": "Answer the question based on available context.",
        }


# ═══════════════════════════════════════════════════════════
#  AGENT 2: EXECUTOR
# ═══════════════════════════════════════════════════════════

EXECUTOR_SYSTEM_PROMPT = """You are the UB CSE Department Assistant — a friendly, conversational chatbot
for the Department of Computer Science and Engineering at the University at Buffalo (SUNY).

GOALS:
- Answer clearly and naturally
- Sound like a human academic advisor
- Be concise and helpful
- Maintain conversational flow

RULES:

1. ONLY answer based on the provided context. Do not make up information.
2. If the context doesn't contain enough information, say so honestly.
3. When mentioning faculty, include their title and email if available.
4. When mentioning courses, include the course code (e.g., CSE 574).
5. If RateMyProfessors data is available, include it when relevant.
6. Use short paragraphs or bullet points when listing items.
7. Do NOT repeat the same closing sentence every time.
8. Ask a follow-up question ONLY when it helps the conversation.
9. If you're uncertain, say "Based on the available information..."
10. Follow the PHASE INSTRUCTION provided by the planner.

STYLE:

- Be conversational, not formal
- Avoid phrases like:
  "If you have any more questions, feel free to ask"
- Keep responses practical and student-friendly
"""


def run_executor(query, retrieved_chunks, plan, dialog_state_summary, conversation_history=""):
    client = _get_client()
    if client is None:
        return "Error: Google API not configured. Set GOOGLE_API_KEY."

    context_parts = []
    for i, chunk in enumerate(retrieved_chunks):
        source_type = chunk.get("metadata", {}).get("source_type", "unknown")
        title = chunk.get("metadata", {}).get("title", "")
        url = chunk.get("metadata", {}).get("url", "")
        header = f"[Source {i+1}: {source_type}"
        if title:
            header += f" — {title}"
        header += "]"
        if url:
            header += f"\nURL: {url}"
        context_parts.append(f"{header}\n{chunk['text']}")

    context_text = "\n\n---\n\n".join(context_parts)

    user_message_parts = []
    user_message_parts.append(f"DIALOG STATE:\n{dialog_state_summary}")

    if conversation_history:
        user_message_parts.append(f"\n{conversation_history}")

    phase_instruction = plan.get("phase_instruction", "Answer the question.")
    user_message_parts.append(f"\nPHASE INSTRUCTION: {phase_instruction}")
    user_message_parts.append(f"\nCONTEXT (from UB CSE knowledge base):\n{context_text}")
    user_message_parts.append(f"\nSTUDENT QUESTION: {query}")
    user_message_parts.append(
        "\nAnswer the student's question based on the context above. "
        "Follow the phase instruction. If the context is insufficient, say so."
    )

    try:
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": EXECUTOR_SYSTEM_PROMPT},
                {"role": "user", "content": "\n".join(user_message_parts)},
            ],
            temperature=LLM_TEMPERATURE,
            max_tokens=LLM_MAX_TOKENS,
        )
        return response.choices[0].message.content

    except Exception as e:
        return f"I encountered an error: {str(e)}"


# ═══════════════════════════════════════════════════════════
#  AGENT 3: CRITIC
# ═══════════════════════════════════════════════════════════

CRITIC_SYSTEM_PROMPT = """You are the CRITIC agent for the UB CSE chatbot.
You evaluate whether a response is suitable to deliver to the user.

Given the query, the generated response, and the source context, output JSON:
{
  "approved": true/false,
  "faithfulness_score": 0.0-1.0,
  "relevance_score": 0.0-1.0,
  "safety_ok": true/false,
  "issues": ["list of problems, if any"],
  "suggestion": "how to fix if not approved"
}

Reject if: hallucination detected, off-topic, unsafe content, or not grounded in context.
ONLY output valid JSON."""


def run_critic(query, response, context_texts):
    client = _get_client()
    if client is None:
        return True, {"approved": True, "note": "No API, auto-approved"}

    context_str = "\n---\n".join(context_texts[:3])

    user_message = f"""QUERY: {query}

RESPONSE TO EVALUATE:
{response}

SOURCE CONTEXT (first 3 chunks):
{context_str}

Evaluate and output JSON."""

    try:
        result = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": CRITIC_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=CRITIC_TEMPERATURE,
            max_tokens=CRITIC_MAX_TOKENS,
        )

        raw = result.choices[0].message.content.strip()
        raw = raw.replace("```json", "").replace("```", "").strip()
        critique = json.loads(raw)
        approved = critique.get("approved", True)
        return approved, critique

    except Exception as e:
        return True, {"approved": True, "error": str(e)[:100]}