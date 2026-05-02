import sys
import os
import json
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import random
from config import MODEL_ARTIFACTS_DIR, OUT_OF_SCOPE_RESPONSES, LOGS_DIR


def build_pipeline():
    print("\n" + "╔" + "═" * 58 + "╗")
    print("║   UB CSE RAG Pipeline — Build                            ║")
    print("╚" + "═" * 58 + "╝")

    from chunker import run as run_chunker
    chunks = run_chunker()
    if not chunks:
        print("\nERROR: No chunks. Run data_collection first.")
        return

    from embedder import run as run_embedder
    collection, bm25 = run_embedder(chunks)

    print("\nBUILD COMPLETE")
    print(f"Chunks: {len(chunks)}, ChromaDB: {collection.count()}, BM25: {bm25.N}")


def process_query(query, retriever, classifier, bandit, dialog_state, latency_tracker):
    from guardrails import get_small_talk_response
    from agents import run_planner, run_executor, run_critic
    from dialog_state import DialogState

    debug_log = {}
    t_start = latency_tracker.start()

    # ── Step 1: Guardrails ──
    intent, confidence, detail = classifier.classify(query)
    debug_log["intent"] = intent
    debug_log["confidence"] = confidence

    if intent == "small_talk":
        response = get_small_talk_response(detail)
        debug_log["response_type"] = "small_talk"
        latency_tracker.record(t_start, query, {"phase": "small_talk"})
        return response, debug_log

    if intent == "out_of_scope" and confidence > 0.7:
        debug_log["response_type"] = "out_of_scope"
        latency_tracker.record(t_start, query, {"phase": "out_of_scope"})
        return random.choice(OUT_OF_SCOPE_RESPONSES), debug_log

    # ── Step 2: Coreference resolution ──
    resolved_query = dialog_state.resolve_coreferences(query)
    dialog_state.update_from_query(resolved_query)
    debug_log["resolved_query"] = resolved_query

    # ── Step 3: PLANNER agent (Thought) ──
    t_plan = time.time()
    state_summary = dialog_state.get_state_summary()
    conv_history = dialog_state.get_conversation_history_text()
    plan = run_planner(resolved_query, state_summary, conv_history)
    debug_log["plan"] = plan
    debug_log["planner_ms"] = round((time.time() - t_plan) * 1000, 2)

    # ── Step 4: Retrieval (Action) ──
    t_ret = time.time()
    weights, context = bandit.get_weights(resolved_query)
    chunks, retrieval_log = retriever.retrieve(resolved_query, weights=weights)
    debug_log["weights"] = weights
    debug_log["bandit_context"] = context
    debug_log["retrieval_log"] = retrieval_log
    debug_log["retrieval_ms"] = round((time.time() - t_ret) * 1000, 2)

    if not chunks:
        response = "I couldn't find relevant information. Could you rephrase your question?"
        latency_tracker.record(t_start, query, {"retrieval_ms": debug_log["retrieval_ms"]})
        return response, debug_log

    # ── Step 5: EXECUTOR agent (Action) ──
    t_gen = time.time()
    response = run_executor(resolved_query, chunks, plan, state_summary, conv_history)
    debug_log["generation_ms"] = round((time.time() - t_gen) * 1000, 2)

    # ── Step 6: CRITIC agent (Observation) ──
    t_crit = time.time()
    context_texts = [c["text"] for c in chunks]
    approved, critique = run_critic(resolved_query, response, context_texts)
    debug_log["critic"] = critique
    debug_log["critic_ms"] = round((time.time() - t_crit) * 1000, 2)

    if not approved:
        plan["phase_instruction"] = f"Previous response was rejected. Issues: {critique.get('issues', [])}. Try again more carefully."
        response = run_executor(resolved_query, chunks, plan, state_summary, conv_history)
        debug_log["regenerated"] = True

    # ── Step 7: Update state ──
    dialog_state.update_from_response(response)

    # ── Step 8: Latency recording ──
    total_ms = round((time.time() - t_start) * 1000, 2)
    debug_log["total_ms"] = total_ms
    latency_tracker.record(t_start, query, {
        "planner_ms": debug_log.get("planner_ms", 0),
        "retrieval_ms": debug_log.get("retrieval_ms", 0),
        "generation_ms": debug_log.get("generation_ms", 0),
        "critic_ms": debug_log.get("critic_ms", 0),
    })

    debug_log["response_type"] = "rag_answer"
    return response, debug_log


def start_chat():
    print("\n" + "╔" + "═" * 58 + "╗")
    print("║   UB CSE Department Chatbot (Multi-Agent)                ║")
    print("║   Type 'quit' to exit, 'feedback +/-' to rate           ║")
    print("║   Type 'stats' for latency/bandit stats                 ║")
    print("║   Type 'personalize' to enable personalization          ║")
    print("╚" + "═" * 58 + "╝\n")

    from retriever import run as run_retriever
    from guardrails import run as run_guardrails
    from bandit import run as run_bandit
    from dialog_state import DialogState
    from latency import LatencyTracker

    retriever = run_retriever()
    classifier = run_guardrails()
    bandit = run_bandit()
    dialog_state = DialogState(session_id="interactive")
    latency_tracker = LatencyTracker()

    last_query, last_weights, last_context = None, None, None

    print("\n  Ready! Ask me a question.\n")

    while True:
        try:
            query = input("y:").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n\nGG")
            break

        if query.lower() in ("quit", "exit", "q"):
            print("GG")
            break
        if query == "":
            continue

        # Feedback
        if query.lower().startswith("feedback"):
            if last_query and last_weights:
                reward = 1 if ("+" in query or "good" in query.lower()) else 0
                bandit.update(last_query, last_weights, reward=reward, context=last_context)
                bandit.save()
                print(f"Feedback recorded ({'positive' if reward else 'negative'}).")
            else:
                print("No previous query to rate.")
            continue

        # Stats
        if query.lower() == "stats":
            print(f"\n  Latency: {json.dumps(latency_tracker.get_stats(), indent=2)}")
            print(f"  Bandit: {json.dumps(bandit.get_stats(), indent=2)}\n")
            continue

        # Personalization toggle
        if query.lower() == "personalize":
            dialog_state.personalization_enabled = not dialog_state.personalization_enabled
            status = "enabled" if dialog_state.personalization_enabled else "disabled"
            print(f"  [System] Personalization {status}.")
            continue

        # Process query through multi-agent pipeline
        response, debug_log = process_query(
            query, retriever, classifier, bandit, dialog_state, latency_tracker
        )

        # Display
        print(f"\n  Bot: {response}")

        if debug_log.get("response_type") == "rag_answer":
            total = debug_log.get("total_ms", 0)
            print(f"\n  [{total:.0f}ms total | Plan:{debug_log.get('planner_ms',0):.0f}ms "
                  f"Retrieve:{debug_log.get('retrieval_ms',0):.0f}ms "
                  f"Generate:{debug_log.get('generation_ms',0):.0f}ms "
                  f"Critic:{debug_log.get('critic_ms',0):.0f}ms]")
            w = debug_log.get("weights", [0, 0, 0])
            print(f"  [Weights: sem={w[0]:.2f} bm25={w[1]:.2f} kg={w[2]:.2f}]")
            if debug_log.get("critic", {}).get("faithfulness_score"):
                print(f"  [Critic: faith={debug_log['critic'].get('faithfulness_score', '?')} "
                      f"rel={debug_log['critic'].get('relevance_score', '?')}]")
            print(f"  [Type 'feedback +' or 'feedback -' to rate]\n")

            last_query = query
            last_weights = debug_log.get("weights")
            last_context = debug_log.get("bandit_context")
        else:
            print()

    # Save
    bandit.save()
    dialog_state.save()
    latency_tracker.save()
    print(f"  Session saved. Latency stats: {json.dumps(latency_tracker.get_stats(), indent=2)}")


def ask_single_query(query):
    """Single query mode."""
    from retriever import run as run_retriever
    from guardrails import run as run_guardrails
    from bandit import run as run_bandit
    from dialog_state import DialogState
    from latency import LatencyTracker

    retriever = run_retriever()
    classifier = run_guardrails()
    bandit = run_bandit()
    dialog_state = DialogState(session_id="single")
    latency_tracker = LatencyTracker()

    response, debug_log = process_query(query, retriever, classifier, bandit, dialog_state, latency_tracker)
    print(response)
    print(f"\n[{debug_log.get('total_ms', 0):.0f}ms]")


def run_evaluation():
    from retriever import run as run_retriever
    from agents import run_executor
    from evaluator import evaluate

    retriever = run_retriever()

    def executor_fn(query, chunks):
        plan = {"phase_instruction": "Answer directly based on context."}
        return run_executor(query, chunks, plan, "", "")

    results = evaluate(retriever, executor_fn)
    if results:
        out_path = os.path.join(MODEL_ARTIFACTS_DIR, "evaluation_results.json")
        os.makedirs(MODEL_ARTIFACTS_DIR, exist_ok=True)
        with open(out_path, "w") as f:
            json.dump(results, f, indent=2)
        print(f"Evaluation results saved: {out_path}")
    return results


def run_robustness():
    from guardrails import run_robustness_test, ADVERSARIAL_TEST_SET, IntentClassifier
    rate = run_robustness_test()
    classifier = IntentClassifier()
    results = []
    for test in ADVERSARIAL_TEST_SET:
        intent, confidence, _ = classifier.classify(test["query"])
        results.append({
            "query": test["query"],
            "expected": test["expected_intent"],
            "intent": intent,
            "confidence": confidence,
            "match": intent == test["expected_intent"],
        })
    passed = sum(1 for r in results if r["match"])
    rob_data = {"pass_rate": rate, "passed": passed, "total": len(results), "results": results}
    out_path = os.path.join(MODEL_ARTIFACTS_DIR, "robustness_results.json")
    os.makedirs(MODEL_ARTIFACTS_DIR, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(rob_data, f, indent=2)
    print(f"Robustness results saved: {out_path}")
    return rate

if __name__ == "__main__":
    os.makedirs(LOGS_DIR, exist_ok=True)

    if len(sys.argv) < 2:
        print("Usage:")
        print("  python pipeline.py --build          Build indexes")
        print("  python pipeline.py --chat           Interactive chat")
        print("  python pipeline.py --evaluate       Run evaluation")
        print("  python pipeline.py --robustness     Adversarial test")
        print('  python pipeline.py --query "..."    Single query')
        sys.exit(0)

    cmd = sys.argv[1]
    if cmd == "--build":
        build_pipeline()
    elif cmd == "--chat":
        start_chat()
    elif cmd == "--evaluate":
        run_evaluation()
    elif cmd == "--robustness":
        run_robustness()
    elif cmd == "--query":
        ask_single_query(" ".join(sys.argv[2:]) if len(sys.argv) > 2 else "")
    else:
        print(f"Unknown: {cmd}")