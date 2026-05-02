# UB CSE Knowledge Graph-Augmented RAG Chatbot

**CSE 635: NLP and Text Mining — Spring 2026**
**Team: 404_nf** — Md Arman Islam, Sai Teja Yanamandra

---

## Setup

```bash
pip install -r requirements.txt
export OPENAI_API_KEY="API_KEY"
```

---
### Data Collection

```bash
cd data_collection
python main.py
python main.py --module faculty
python main.py --module pages
python main.py --module courses
python main.py --module research
python main.py --module pdfs
python main.py --module ratemyprof
python main.py --module knowledge_graph
python main.py --module merge
```

### Build Indexes
```bash
cd ../model
python pipeline.py --build
```

### Chat

```bash
python pipeline.py --chat 
python pipeline.py --query "Who teaches CSE 574?"
```

### Evaluate

```bash
python pipeline.py --evaluate
python pipeline.py --robustness
```
---