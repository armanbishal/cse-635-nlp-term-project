import os
import json
import time
from datetime import datetime

from config import LOGS_DIR, MAX_RESPONSE_LATENCY


LATENCY_LOG_FILE = os.path.join(LOGS_DIR, "latency_log.json")


class LatencyTracker:

    def __init__(self):
        self.records = []

    def start(self):
        return time.time()

    def record(self, start_time, query, phase_times=None):
        total_ms = round((time.time() - start_time) * 1000, 2)
        record = {
            "timestamp": datetime.now().isoformat(),
            "query": query[:100],
            "total_ms": total_ms,
            "within_target": total_ms <= (MAX_RESPONSE_LATENCY * 1000),
            "target_ms": MAX_RESPONSE_LATENCY * 1000,
        }
        if phase_times:
            record.update(phase_times)
        self.records.append(record)
        return record

    def get_stats(self):
        if not self.records:
            return {"total_queries": 0}
        times = [r["total_ms"] for r in self.records]
        within = sum(1 for r in self.records if r["within_target"])
        return {
            "total_queries": len(self.records),
            "avg_ms": round(sum(times) / len(times), 2),
            "min_ms": round(min(times), 2),
            "max_ms": round(max(times), 2),
            "p50_ms": round(sorted(times)[len(times) // 2], 2),
            "p95_ms": round(sorted(times)[int(len(times) * 0.95)], 2) if len(times) >= 20 else None,
            "within_target_pct": round(within / len(times) * 100, 1),
            "target_ms": MAX_RESPONSE_LATENCY * 1000,
        }

    def save(self):
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LATENCY_LOG_FILE, "w", encoding="utf-8") as f:
            json.dump({"stats": self.get_stats(), "records": self.records}, f, indent=2)

    def load(self):
        if os.path.exists(LATENCY_LOG_FILE):
            with open(LATENCY_LOG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.records = data.get("records", [])