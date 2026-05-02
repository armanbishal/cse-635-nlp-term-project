import os

# PATHS
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data_collection", "output")
MODEL_ARTIFACTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "artifacts")
CHROMA_PERSIST_DIR = os.path.join(MODEL_ARTIFACTS_DIR, "chroma_db")
BM25_INDEX_PATH = os.path.join(MODEL_ARTIFACTS_DIR, "bm25_index.pkl")
KG_GRAPH_PATH = os.path.join(DATA_DIR, "knowledge_graph", "graph.json")
MEMORY_DIR = os.path.join(MODEL_ARTIFACTS_DIR, "memory")
DIALOG_STATE_DIR = os.path.join(MODEL_ARTIFACTS_DIR, "dialog_state")
LOGS_DIR = os.path.join(MODEL_ARTIFACTS_DIR, "logs")

# API KEYS
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")

# EMBEDDING MODEL
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
EMBEDDING_DIMENSION = 384

LLM_BASE_URL = None
LLM_TEMPERATURE = 0.3
LLM_MAX_TOKENS = 1024

# Planner agent
PLANNER_TEMPERATURE = 0.1
PLANNER_MAX_TOKENS = 512

# Critic agent
CRITIC_TEMPERATURE = 0.0
CRITIC_MAX_TOKENS = 256

# CHUNKING
CHUNK_SIZE = 800
CHUNK_OVERLAP = 200
MIN_CHUNK_SIZE = 100

# RETRIEVAL
SEMANTIC_TOP_K = 10
BM25_TOP_K = 10
KG_TOP_K = 5
FINAL_TOP_K = 5
DEFAULT_RETRIEVAL_WEIGHTS = [0.45, 0.35, 0.20]

# RE-RANKER
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
RERANKER_TOP_K = 5

# ADAPTIVE BANDIT
BANDIT_LEARNING_RATE = 0.1
BANDIT_EPSILON = 0.15
BANDIT_DECAY = 0.995
BANDIT_MIN_EPSILON = 0.05

# LATENCY
MAX_RESPONSE_LATENCY = 2.0
LATENCY_LOG_FILE = os.path.join(LOGS_DIR, "latency_log.json")


# GUARDRAILS 
CSE_KEYWORDS = [
    "cse", "computer science", "computer engineering", "software",
    "programming", "algorithm", "data structure", "machine learning",
    "artificial intelligence", "database", "network", "security",
    "operating system", "compiler", "professor", "faculty",
    "course", "class", "schedule", "prerequisite", "credit",
    "undergraduate", "graduate", "phd", "master", "bs", "ms",
    "admission", "gpa", "gre", "toefl", "ielts", "apply",
    "research", "lab", "thesis", "dissertation", "advisor",
    "buffalo", "ub", "suny", "davis hall", "cse department",
    "rate my professor", "ratemyprofessor", "rating", "difficulty",
    "syllabus", "exam", "homework", "project", "grade",
    "ta", "teaching assistant", "assistantship", "scholarship",
    "internship", "career", "placement", "minor", "major",
    "specialization", "track", "certificate", "cybersecurity",
    "enrollment", "waitlist", "register", "office hours",
    "award", "awards", "honor", "honours", "fellowship", "recognition",
    "achievement", "teach", "teaches", "teaching", "taught",
]

SMALL_TALK_PATTERNS = [
    "hello", "hi", "hey", "good morning", "good afternoon",
    "good evening", "how are you", "what's up", "thanks",
    "thank you", "bye", "goodbye", "see you", "who are you",
    "what can you do", "help",
]

OUT_OF_SCOPE_RESPONSES = [
    "That's outside my area of expertise. I specialize in the UB Computer Science & Engineering department — courses, faculty, programs, admissions, and research. What can I help you with?",
    "I'm not able to assist with that, but I'm well-equipped to answer questions about UB CSE — whether it's course details, faculty info, degree requirements, or admissions. Feel free to ask!",
    "My knowledge is focused on the UB CSE department. I can help with faculty profiles, course listings, graduate/undergraduate programs, research areas, and more. What would you like to know?",
    "That falls outside the scope of what I can help with. Try asking me about UB CSE courses, faculty, research labs, or program requirements instead.",
    "I can only assist with questions about UB's Computer Science & Engineering department. Is there something related to courses, faculty, or programs I can look up for you?",
]
OUT_OF_SCOPE_RESPONSE = OUT_OF_SCOPE_RESPONSES[0]


# CHROMA
CHROMA_COLLECTION_NAME = "ub_cse_documents"


# PERSONALIZATION
PERSONALIZATION_ENABLED_BY_DEFAULT = False
USER_PROFILE_DIR = os.path.join(MODEL_ARTIFACTS_DIR, "user_profiles")