import os
import json
import random

from config import (
    BANDIT_LEARNING_RATE, BANDIT_EPSILON,
    BANDIT_DECAY, BANDIT_MIN_EPSILON,
    DEFAULT_RETRIEVAL_WEIGHTS, MODEL_ARTIFACTS_DIR,
)

BANDIT_STATE_PATH = os.path.join(MODEL_ARTIFACTS_DIR, "bandit_state.json")


class ContextualBandit:

    def __init__(self):
        self.epsilon = BANDIT_EPSILON
        self.learning_rate = BANDIT_LEARNING_RATE
        self.decay = BANDIT_DECAY
        self.min_epsilon = BANDIT_MIN_EPSILON
        self.contexts = {}
        self.default_weights = list(DEFAULT_RETRIEVAL_WEIGHTS)
        self.history = []

    def classify_query_context(self, query):
        query_lower = query.lower()
        if any(kw in query_lower for kw in ["professor", "faculty", "teach", "instructor", "dr.", "dr "]):
            return "faculty"
        if any(kw in query_lower for kw in ["cse", "course", "class", "schedule", "prerequisite", "credit"]):
            return "course"
        if any(kw in query_lower for kw in ["research", "lab", "paper", "publication"]):
            return "research"
        if any(kw in query_lower for kw in ["admission", "apply", "gpa", "gre", "toefl", "deadline"]):
            return "admissions"
        if any(kw in query_lower for kw in ["rating", "rate my professor", "difficulty"]):
            return "ratings"
        if any(kw in query_lower for kw in ["program", "degree", "ms", "phd", "bs", "minor"]):
            return "programs"
        return "general"

    def get_weights(self, query):
        context = self.classify_query_context(query)
        if random.random() < self.epsilon:
            weights = self._perturb_weights(self._get_context_weights(context))
        else:
            weights = self._get_context_weights(context)
        return weights, context

    def _get_context_weights(self, context):
        if context in self.contexts:
            return list(self.contexts[context]["weights"])
        return list(self.default_weights)

    def _perturb_weights(self, weights, magnitude=0.1):
        perturbed = [max(0.05, w + random.uniform(-magnitude, magnitude)) for w in weights]
        total = sum(perturbed)
        return [w / total for w in perturbed]

    def update(self, query, weights_used, reward, context=None):
        if context is None:
            context = self.classify_query_context(query)
        if context not in self.contexts:
            self.contexts[context] = {"weights": list(self.default_weights), "count": 0, "total_reward": 0.0}
        ctx = self.contexts[context]
        ctx["count"] += 1
        ctx["total_reward"] += reward

        if reward > 0:
            for i in range(3):
                ctx["weights"][i] = (1 - self.learning_rate) * ctx["weights"][i] + self.learning_rate * weights_used[i]
        else:
            for i in range(3):
                ctx["weights"][i] = (1 - self.learning_rate) * ctx["weights"][i] + self.learning_rate * self.default_weights[i]

        total = sum(ctx["weights"])
        ctx["weights"] = [w / total for w in ctx["weights"]]
        self.epsilon = max(self.min_epsilon, self.epsilon * self.decay)
        self.history.append({
            "query": query, "context": context, "weights_used": weights_used,
            "reward": reward, "updated_weights": list(ctx["weights"]),
        })

    def get_stats(self):
        stats = {"epsilon": round(self.epsilon, 4), "total_interactions": len(self.history), "contexts": {}}
        for ctx_name, ctx_data in self.contexts.items():
            avg_reward = ctx_data["total_reward"] / ctx_data["count"] if ctx_data["count"] > 0 else 0
            stats["contexts"][ctx_name] = {
                "weights": [round(w, 3) for w in ctx_data["weights"]],
                "count": ctx_data["count"],
                "avg_reward": round(avg_reward, 3),
            }
        return stats

    def save(self, path=BANDIT_STATE_PATH):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"epsilon": self.epsilon, "contexts": self.contexts, "history_count": len(self.history)}, f, indent=2)

    def load(self, path=BANDIT_STATE_PATH):
        if not os.path.exists(path):
            return False
        with open(path, "r", encoding="utf-8") as f:
            state = json.load(f)
        self.epsilon = state.get("epsilon", BANDIT_EPSILON)
        self.contexts = state.get("contexts", {})
        return True


def run():
    bandit = ContextualBandit()
    bandit.load()
    return bandit