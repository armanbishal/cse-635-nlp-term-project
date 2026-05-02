import os
import json
import time

from config import MODEL_ARTIFACTS_DIR, OPENAI_API_KEY, LLM_MODEL, LLM_BASE_URL

try:
    from openai import OpenAI
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False

EVAL_OUTPUT_DIR = os.path.join(MODEL_ARTIFACTS_DIR, "evaluation")


def _get_client():
    if not HAS_OPENAI:
        print("Evaluator: OpenAI package not installed")
        return None

    if OPENAI_API_KEY is None:
        print("Evaluator: OPENAI_API_KEY is None")
        return None

    key = str(OPENAI_API_KEY).strip()

    if key == "":
        print("Evaluator: OPENAI_API_KEY is empty")
        return None

    try:
        client = OpenAI(
            api_key=OPENAI_API_KEY,
            base_url=LLM_BASE_URL,
        )
        return client

    except Exception as e:
        print("Evaluator: client init failed:", e)
        return None

def load_test_set(split="test"):
    path = os.path.join(EVAL_OUTPUT_DIR, f"qa_{split}_set.json")
    if os.path.exists(path):
        with open(path, "r") as f:
            data = json.load(f)
        print(f"Loaded {len(data)} queries from {path}")
        return data

    print(f"{path} not found. Run: python3 generate_testset.py --mode manual")
    return [
        {"query": "Who teaches CSE 574?", "ground_truth": "Check faculty profiles", "category": "faculty", "relevant_source_types": ["faculty_profile", "knowledge_graph"]},
        {"query": "What are the prerequisites for CSE 220?", "ground_truth": "CSE 116", "category": "course", "relevant_source_types": ["course_page", "knowledge_graph"]},
        {"query": "What are the admission requirements for the MS program?", "ground_truth": "GPA, GRE, TOEFL", "category": "admissions", "relevant_source_types": ["web_page"]},
        {"query": "What research areas does the CSE department focus on?", "ground_truth": "AI, systems, theory", "category": "research", "relevant_source_types": ["research_page"]},
        {"query": "What is the meaning of life?", "ground_truth": "[OUT_OF_SCOPE]", "category": "out_of_scope", "relevant_source_types": []},
    ]

def compute_hit_rate(retrieved_chunks, relevant_source_types, k=5):
    """Is at least one correct source type in top-k?"""
    if not relevant_source_types:
        return 1.0
    for chunk in retrieved_chunks[:k]:
        if chunk.get("metadata", {}).get("source_type", "") in relevant_source_types:
            return 1.0
    return 0.0


def compute_mrr(retrieved_chunks, relevant_source_types):
    if not relevant_source_types:
        return 1.0
    for i, chunk in enumerate(retrieved_chunks):
        if chunk.get("metadata", {}).get("source_type", "") in relevant_source_types:
            return 1.0 / (i + 1)
    return 0.0

def compute_faithfulness(answer, context_texts):
    client = _get_client()
    if client is None:
        return None
    context_str = "\n\n".join(context_texts[:3])
    prompt = f"""Rate how faithful this answer is to the provided context (0.0–1.0).
1.0 = every single claim is directly supported by the context.
0.0 = the answer contains mostly unsupported or fabricated information.

CONTEXT:
{context_str}

ANSWER:
{answer}

Respond with ONLY a decimal number between 0.0 and 1.0."""
    try:
        r = client.chat.completions.create(model=LLM_MODEL, messages=[{"role": "user", "content": prompt}], temperature=0.0, max_tokens=10)
        return min(1.0, max(0.0, float(r.choices[0].message.content.strip())))
    except Exception:
        return None


def compute_answer_relevance(query, answer):
    client = _get_client()
    if client is None:
        return None
    prompt = f"""Rate how relevant this answer is to the question (0.0–1.0).
1.0 = the answer directly and completely addresses the question.
0.0 = the answer is completely off-topic or unrelated.

QUESTION: {query}

ANSWER: {answer}

Respond with ONLY a decimal number between 0.0 and 1.0."""
    try:
        r = client.chat.completions.create(model=LLM_MODEL, messages=[{"role": "user", "content": prompt}], temperature=0.0, max_tokens=10)
        return min(1.0, max(0.0, float(r.choices[0].message.content.strip())))
    except Exception:
        return None


def compute_context_precision(query, retrieved_chunks, ground_truth):
    client = _get_client()
    if client is None:
        return None
    contexts = "\n---\n".join([c["text"][:300] for c in retrieved_chunks[:5]])
    prompt = f"""Given this question and its correct answer, rate what fraction of the top-5 retrieved contexts are actually useful for answering (0.0–1.0).
1.0 = all 5 contexts are relevant and useful.
0.0 = none of the contexts help answer the question.

QUESTION: {query}
CORRECT ANSWER: {ground_truth}

TOP-5 RETRIEVED CONTEXTS:
{contexts}

Respond with ONLY a decimal number between 0.0 and 1.0."""
    try:
        r = client.chat.completions.create(model=LLM_MODEL, messages=[{"role": "user", "content": prompt}], temperature=0.0, max_tokens=10)
        return min(1.0, max(0.0, float(r.choices[0].message.content.strip())))
    except Exception:
        return None


def compute_answer_correctness(query, answer, ground_truth):
    client = _get_client()
    if client is None:
        return None
    prompt = f"""Compare the generated answer against the ground truth answer. Rate correctness (0.0–1.0).
1.0 = the generated answer is fully correct and matches the ground truth.
0.5 = partially correct, some information matches.
0.0 = completely wrong or contradicts the ground truth.

QUESTION: {query}
GROUND TRUTH ANSWER: {ground_truth}
GENERATED ANSWER: {answer}

Respond with ONLY a decimal number between 0.0 and 1.0."""
    try:
        r = client.chat.completions.create(model=LLM_MODEL, messages=[{"role": "user", "content": prompt}], temperature=0.0, max_tokens=10)
        return min(1.0, max(0.0, float(r.choices[0].message.content.strip())))
    except Exception:
        return None

def evaluate(retriever, executor_fn, test_set=None):

    if test_set is None:
        test_set = load_test_set("test")
    os.makedirs(EVAL_OUTPUT_DIR, exist_ok=True)

    print("EVALUATION")
    print(f"Test queries: {len(test_set)}")

    results = []
    all_hit_rates = []
    all_mrr = []
    all_faith = []
    all_rel = []
    all_ctx_prec = []
    all_correctness = []
    all_latency = []

    for i, tc in enumerate(test_set):
        query = tc["query"]
        category = tc.get("category", "general")
        relevant_types = tc.get("relevant_source_types", [])
        ground_truth = tc.get("ground_truth", "")

        print(f"\n  [{i+1}/{len(test_set)}] [{category:15s}] {query[:50]}...")

        # Skip out-of-scope
        if category == "out_of_scope":
            results.append({"query": query, "category": category, "skipped": True})
            continue

        # Retrieval
        t0 = time.time()
        chunks, retrieval_log = retriever.retrieve(query)
        retrieval_ms = round((time.time() - t0) * 1000, 2)

        # Retrieval metrics
        hr = compute_hit_rate(chunks, relevant_types)
        mrr = compute_mrr(chunks, relevant_types)
        all_hit_rates.append(hr)
        all_mrr.append(mrr)

        # Generation
        t1 = time.time()
        answer = executor_fn(query, chunks)
        generation_ms = round((time.time() - t1) * 1000, 2)
        total_ms = retrieval_ms + generation_ms
        all_latency.append(total_ms)

        ctx_texts = [c["text"] for c in chunks]

        faith = compute_faithfulness(answer, ctx_texts)
        if faith is not None:
            all_faith.append(faith)

        rel = compute_answer_relevance(query, answer)
        if rel is not None:
            all_rel.append(rel)

        ctx_prec = compute_context_precision(query, chunks, ground_truth)
        if ctx_prec is not None:
            all_ctx_prec.append(ctx_prec)

        correctness = compute_answer_correctness(query, answer, ground_truth)
        if correctness is not None:
            all_correctness.append(correctness)

        parts = [f"HR@5={hr:.2f}", f"MRR={mrr:.3f}"]
        if faith is not None:
            parts.append(f"Faith={faith:.2f}")
        if rel is not None:
            parts.append(f"Rel={rel:.2f}")
        if ctx_prec is not None:
            parts.append(f"CtxPrec={ctx_prec:.2f}")
        if correctness is not None:
            parts.append(f"Correct={correctness:.2f}")
        parts.append(f"Latency={total_ms:.0f}ms")
        print(f"    {' | '.join(parts)}")

        results.append({
            "query": query,
            "category": category,
            "ground_truth": ground_truth,
            "answer": answer,
            "hit_rate": hr,
            "mrr": mrr,
            "faithfulness": faith,
            "answer_relevance": rel,
            "context_precision": ctx_prec,
            "answer_correctness": correctness,
            "retrieval_ms": retrieval_ms,
            "generation_ms": generation_ms,
            "total_ms": total_ms,
        })

    n = len([r for r in results if not r.get("skipped")])
    metrics = {
        "num_queries": n,
        "hit_rate_at_5": round(sum(all_hit_rates) / len(all_hit_rates), 3) if all_hit_rates else 0,
        "mrr": round(sum(all_mrr) / len(all_mrr), 3) if all_mrr else 0,
        "faithfulness": round(sum(all_faith) / len(all_faith), 3) if all_faith else None,
        "answer_relevance": round(sum(all_rel) / len(all_rel), 3) if all_rel else None,
        "context_precision": round(sum(all_ctx_prec) / len(all_ctx_prec), 3) if all_ctx_prec else None,
        "answer_correctness": round(sum(all_correctness) / len(all_correctness), 3) if all_correctness else None,
        "avg_latency_ms": round(sum(all_latency) / len(all_latency), 2) if all_latency else None,
        "p95_latency_ms": round(sorted(all_latency)[int(len(all_latency) * 0.95)], 2) if len(all_latency) >= 20 else None,
        "max_latency_ms": round(max(all_latency), 2) if all_latency else None,
    }

    category_metrics = {}
    for r in results:
        if r.get("skipped"):
            continue
        cat = r["category"]
        if cat not in category_metrics:
            category_metrics[cat] = {"count": 0, "hr": [], "mrr": [], "faith": [], "rel": [], "correct": []}
        cm = category_metrics[cat]
        cm["count"] += 1
        cm["hr"].append(r["hit_rate"])
        cm["mrr"].append(r["mrr"])
        if r.get("faithfulness") is not None:
            cm["faith"].append(r["faithfulness"])
        if r.get("answer_relevance") is not None:
            cm["rel"].append(r["answer_relevance"])
        if r.get("answer_correctness") is not None:
            cm["correct"].append(r["answer_correctness"])

    for cat, cm in category_metrics.items():
        category_metrics[cat] = {
            "count": cm["count"],
            "hit_rate": round(sum(cm["hr"]) / len(cm["hr"]), 3) if cm["hr"] else 0,
            "mrr": round(sum(cm["mrr"]) / len(cm["mrr"]), 3) if cm["mrr"] else 0,
            "faithfulness": round(sum(cm["faith"]) / len(cm["faith"]), 3) if cm["faith"] else None,
            "answer_relevance": round(sum(cm["rel"]) / len(cm["rel"]), 3) if cm["rel"] else None,
            "answer_correctness": round(sum(cm["correct"]) / len(cm["correct"]), 3) if cm["correct"] else None,
        }

    print(f"\n{'='*60}")
    print(f"RESULTS ({n} queries)")
    print(f"{'='*60}")
    print(f"Hit Rate@5:         {metrics['hit_rate_at_5']}")
    print(f"MRR:                {metrics['mrr']}")
    if metrics["faithfulness"]:
        print(f"Faithfulness: {metrics['faithfulness']}")
    if metrics["answer_relevance"]:
        print(f"Answer Relevance: {metrics['answer_relevance']}")
    if metrics["context_precision"]:
        print(f"Context Precision: {metrics['context_precision']}")
    if metrics["answer_correctness"]:
        print(f"Answer Correctness: {metrics['answer_correctness']}")
    if metrics["avg_latency_ms"]:
        print(f"Avg Latency: {metrics['avg_latency_ms']}ms")
    if metrics["p95_latency_ms"]:
        print(f"P95 Latency: {metrics['p95_latency_ms']}ms")

    print(f"\n  Per-Category Breakdown:")
    for cat, cm in sorted(category_metrics.items()):
        print(f"    {cat:15s} (n={cm['count']:2d}) HR={cm['hit_rate']:.2f} MRR={cm['mrr']:.2f}"
              + (f" Faith={cm['faithfulness']:.2f}" if cm.get('faithfulness') else "")
              + (f" Correct={cm['answer_correctness']:.2f}" if cm.get('answer_correctness') else ""))

    eval_path = os.path.join(EVAL_OUTPUT_DIR, "eval_results.json")
    with open(eval_path, "w") as f:
        json.dump({
            "metrics": metrics,
            "category_metrics": category_metrics,
            "details": results,
        }, f, indent=2)
    print(f"\n  Saved: {eval_path}")

    return metrics