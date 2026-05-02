import sys
import os
import time
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import streamlit as st
    HAS_STREAMLIT = True
except ImportError:
    HAS_STREAMLIT = False

from config import OUT_OF_SCOPE_RESPONSE, LOGS_DIR


def init_session():
    if "initialized" not in st.session_state:
        from retriever import run as run_retriever
        from guardrails import run as run_guardrails
        from bandit import run as run_bandit
        from dialog_state import DialogState
        from latency import LatencyTracker

        st.session_state.retriever = run_retriever()
        st.session_state.classifier = run_guardrails()
        st.session_state.bandit = run_bandit()
        st.session_state.dialog_state = DialogState(session_id="streamlit")
        st.session_state.latency_tracker = LatencyTracker()
        st.session_state.messages = []
        st.session_state.last_debug = None
        st.session_state.initialized = True


def main():
    if not HAS_STREAMLIT:
        print("Install streamlit: pip install streamlit")
        return

    st.set_page_config(page_title="UB CSE Chatbot", page_icon="🎓", layout="wide")
    st.title("🎓 UB CSE Department Chatbot")
    st.caption("Multi-Agent RAG with Hybrid Retrieval, Re-ranking, and Adaptive Feedback")

    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        api_key = st.text_input("Enter OpenAI API key:", type="password")
        if api_key:
            os.environ["OPENAI_API_KEY"] = api_key
        else:
            st.warning("Set OPENAI_API_KEY to continue. Get it from https://aistudio.google.com/apikey")
            return

    os.makedirs(LOGS_DIR, exist_ok=True)
    init_session()

    with st.sidebar:
        st.header("Controls")

        show_rerank = st.checkbox("Show Re-ranking Logs", value=True)
        show_planner = st.checkbox("Show Planner Output", value=False)
        show_critic = st.checkbox("Show Critic Output", value=False)
        show_latency = st.checkbox("Show Latency Breakdown", value=True)

        st.divider()
        personalize = st.checkbox("Enable Personalization",
                                  value=st.session_state.dialog_state.personalization_enabled)
        st.session_state.dialog_state.personalization_enabled = personalize

        st.divider()
        st.header("Adaptive Bandit")
        st.json(st.session_state.bandit.get_stats())

        st.divider()
        st.header("Latency Stats")
        st.json(st.session_state.latency_tracker.get_stats())

        st.divider()
        if st.button("Clear Chat"):
            st.session_state.messages = []
            st.session_state.dialog_state = __import__("dialog_state").DialogState(session_id="streamlit")
            st.session_state.last_debug = None
            st.rerun()

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if query := st.chat_input("Ask me about UB CSE..."):
        st.session_state.messages.append({"role": "user", "content": query})
        with st.chat_message("user"):
            st.markdown(query)

        with st.chat_message("assistant"):
            from pipeline import process_query

            with st.spinner("Processing..."):
                response, debug_log = process_query(
                    query,
                    st.session_state.retriever,
                    st.session_state.classifier,
                    st.session_state.bandit,
                    st.session_state.dialog_state,
                    st.session_state.latency_tracker,
                )

            st.markdown(response)
            st.session_state.messages.append({"role": "assistant", "content": response})
            st.session_state.last_debug = debug_log

            if debug_log.get("response_type") == "rag_answer":

                if show_latency:
                    with st.expander("⏱️ Latency Breakdown"):
                        cols = st.columns(5)
                        cols[0].metric("Total", f"{debug_log.get('total_ms', 0):.0f}ms")
                        cols[1].metric("Planner", f"{debug_log.get('planner_ms', 0):.0f}ms")
                        cols[2].metric("Retrieval", f"{debug_log.get('retrieval_ms', 0):.0f}ms")
                        cols[3].metric("Generation", f"{debug_log.get('generation_ms', 0):.0f}ms")
                        cols[4].metric("Critic", f"{debug_log.get('critic_ms', 0):.0f}ms")

                if show_rerank and debug_log.get("retrieval_log", {}).get("rerank_log"):
                    with st.expander("🔄 Re-ranking Log (Backend Panel)"):
                        rerank_log = debug_log["retrieval_log"]["rerank_log"]
                        st.write(f"**{len(rerank_log)} chunks scored by cross-encoder:**")
                        for i, entry in enumerate(rerank_log):
                            source = entry.get("source", "?")
                            fused = entry.get("fused_score", 0)
                            rerank = entry.get("rerank_score")
                            preview = entry.get("text_preview", "")[:80]
                            rerank_str = f"{rerank:.4f}" if rerank is not None else "N/A"
                            rank_change = ""
                            st.write(f"**#{i+1}** [{source}] Fused: {fused:.4f} → Rerank: {rerank_str}")
                            st.caption(f"  {preview}...")

                        w = debug_log.get("weights", [0, 0, 0])
                        st.write(f"\n**Weights:** Semantic={w[0]:.3f} BM25={w[1]:.3f} KG={w[2]:.3f}")
                        rl = debug_log.get("retrieval_log", {})
                        st.write(f"**Counts:** Semantic={rl.get('semantic_count',0)} "
                                 f"BM25={rl.get('bm25_count',0)} KG={rl.get('kg_count',0)} "
                                 f"→ Fused={rl.get('fused_count',0)} → Final={rl.get('final_count',0)}")

                if show_planner and debug_log.get("plan"):
                    with st.expander("🧠 Planner Agent Output"):
                        st.json(debug_log["plan"])

                if show_critic and debug_log.get("critic"):
                    with st.expander("🔍 Critic Agent Output"):
                        st.json(debug_log["critic"])
                        if debug_log.get("regenerated"):
                            st.warning("Response was regenerated after critic rejection.")

                col1, col2, col3 = st.columns([1, 1, 10])
                with col1:
                    if st.button("👍", key=f"up_{len(st.session_state.messages)}"):
                        w = debug_log.get("weights", [0.33, 0.33, 0.33])
                        ctx = debug_log.get("bandit_context", "general")
                        st.session_state.bandit.update(query, w, reward=1, context=ctx)
                        st.session_state.bandit.save()
                        st.toast("Thanks for positive feedback!")
                with col2:
                    if st.button("👎", key=f"down_{len(st.session_state.messages)}"):
                        w = debug_log.get("weights", [0.33, 0.33, 0.33])
                        ctx = debug_log.get("bandit_context", "general")
                        st.session_state.bandit.update(query, w, reward=0, context=ctx)
                        st.session_state.bandit.save()
                        st.toast("Thanks, I'll improve!")

if __name__ == "__main__":
    main()