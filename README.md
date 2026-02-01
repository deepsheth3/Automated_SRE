# Neubird Agent - Agentic AI SRE

An autonomous incident resolution system that uses RAG (Retrieval-Augmented Generation) and pattern matching to diagnose and resolve production incidents in real-time.

---

## High Level Design (HLD)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              NEUBIRD AGENT                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐                  │
│  │   Frontend   │───▶│   FastAPI    │───▶│  Redis PubSub│                  │
│  │   (Next.js)  │◀───│   Server     │◀───│   (Events)   │                  │
│  └──────────────┘    └──────────────┘    └──────────────┘                  │
│         │                   │                    │                          │
│         │ SSE Stream        │ Queue              │ Real-time Updates        │
│         ▼                   ▼                    ▼                          │
│  ┌──────────────────────────────────────────────────────────────┐          │
│  │                      RCA AGENT PIPELINE                       │          │
│  ├──────────────────────────────────────────────────────────────┤          │
│  │  1. RETRIEVE    │  2. ANALYZE      │  3. RESOLVE   │ 4. LEARN │          │
│  │  ─────────────  │  ────────────    │  ───────────  │ ──────── │          │
│  │  Query ChromaDB │  Pattern Match   │  Emit Fix     │ Index to │          │
│  │  for similar    │  70+ error       │  to Frontend  │ VectorDB │          │
│  │  past incidents │  signatures      │               │          │          │
│  └──────────────────────────────────────────────────────────────┘          │
│                              │                                              │
│                              ▼                                              │
│                    ┌──────────────────┐                                    │
│                    │     ChromaDB     │                                    │
│                    │   (Vector DB)    │                                    │
│                    └──────────────────┘                                    │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Core Components

| Component | Technology | Purpose |
|-----------|------------|---------|
| Frontend | Next.js + Framer Motion | Real-time dashboard with SSE streaming |
| API Server | FastAPI | REST endpoints + SSE streaming |
| Agent | Python async | Autonomous RCA pipeline |
| Vector DB | ChromaDB | Semantic search over past incidents |
| Message Queue | Redis | Pub/Sub for real-time events |

---

## API Reference

### Base URL
```
http://localhost:8000
```

### Endpoints

#### Health Check
```http
GET /health
```
**Response:**
```json
{"status": "healthy", "service": "neubird-agent"}
```

---

#### Create Incident
```http
POST /api/v1/incidents
Content-Type: application/json
```
**Request Body:**
```json
{
  "id": "inc-12345",           // Optional, auto-generated if not provided
  "title": "Production DB Error",
  "stack_trace": "Traceback (most recent call last):\n  File \"/app/db.py\", line 42\n    raise ConnectionError(\"Pool exhausted\")\nConnectionError: Pool exhausted"
}
```
**Response:**
```json
{"status": "queued", "incident_id": "inc-12345"}
```

---

#### Stream Updates (SSE)
```http
GET /api/v1/stream/{incident_id}
Accept: text/event-stream
```
**Event Types:**
```javascript
// Status update
{"type": "update", "step": "rag_search", "message": "Searching knowledge base..."}

// Multiple matches found
{"type": "multiple_matches", "matches": [
  {"rank": 1, "resolution": "...", "confidence": 85, "incident_id": "inc-001"},
  {"rank": 2, "resolution": "...", "confidence": 62, "incident_id": "inc-002"}
], "total_found": 3}

// Resolution
{"type": "update", "step": "resolution", "message": "Recommended Fix: ..."}
```

---

## Quick Start

### Prerequisites
- Python 3.10+
- Node.js 18+
- Docker (optional, for Redis/ChromaDB)

### 1. Clone & Install
```bash
cd "Neubird Feat"

# Backend
cd backend
pip install -r requirements.txt

# Frontend
cd ../frontend
npm install
```

### 2. Environment Setup
```bash
cp .env.example .env
# Edit .env with your configuration
```

### 3. Run (Demo Mode - No Docker)
```bash
# Terminal 1: Backend
cd backend
python demo.py

# Terminal 2: Frontend
cd frontend
npm run dev
```

### 4. Run (Production Mode - Docker)
```bash
docker-compose up -d    # Start Redis + ChromaDB
cd backend && python main.py   # API server
cd backend && python worker.py # Background worker
cd frontend && npm run dev     # Frontend
```

### 5. Test
Open `http://localhost:3000` and paste a stack trace:
```
Traceback (most recent call last):
  File "/app/api/users.py", line 45, in parse_user_id
    user_id = int(request.params.get('id'))
ValueError: invalid literal for int() with base 10: 'abc123'
```

---

## Project Structure

```
Neubird Feat/
├── backend/
│   ├── demo.py                 # In-memory demo server
│   ├── main.py                 # Production API server
│   ├── worker.py               # Background queue processor
│   ├── requirements.txt
│   ├── services/
│   │   ├── rca_agent.py        # Core agent logic (70+ patterns)
│   │   ├── vector_db.py        # ChromaDB service
│   │   └── jira_connector.py   # Jira integration for seeding
│   └── scripts/
│       └── seed_knowledge_base.py  # CLI for data import
├── frontend/
│   ├── app/
│   │   ├── page.tsx
│   │   ├── layout.tsx
│   │   └── components/
│   │       └── IncidentDashboard.tsx
│   └── package.json
├── docker-compose.yml
└── .env
```

---

## Architecture Comparison

### Original Neubird (Production)

| Aspect | Neubird Production |
|--------|-------------------|
| **Analysis Engine** | LLM (GPT-4/Claude) for natural language understanding |
| **Tool Usage** | Real integrations: kubectl, Prometheus, Grafana, logs |
| **Multi-cloud** | AWS, GCP, Azure, Kubernetes native |
| **Remediation** | Can execute fixes (restart pods, scale deployments) |
| **Learning** | Human feedback loop + LLM fine-tuning |
| **Scale** | Enterprise SaaS, multi-tenant |

### This Implementation (Demo/POC)

| Aspect | This Implementation |
|--------|---------------------|
| **Analysis Engine** | Pattern matching (70+ regex patterns) - no LLM dependency |
| **Tool Usage** | Simulated - demonstrates the workflow |
| **Infrastructure** | Local Docker (Redis + ChromaDB) |
| **Remediation** | Suggests fix, doesn't execute |
| **Learning** | Vector DB indexing (fully functional) |
| **Scale** | Single-tenant, local development |

### Key Differences Explained

```
┌────────────────────────────────────────────────────────────────┐
│                    NEUBIRD PRODUCTION                          │
├────────────────────────────────────────────────────────────────┤
│  User Query ──▶ LLM Reasoning ──▶ Tool Selection ──▶ Execute   │
│       ▲              │                  │              │       │
│       │              ▼                  ▼              ▼       │
│       └──── Human Feedback ◀── Real Cloud APIs ◀── Auto-Fix   │
└────────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────────┐
│                    THIS IMPLEMENTATION                         │
├────────────────────────────────────────────────────────────────┤
│  Stack Trace ──▶ Pattern Match ──▶ RAG Search ──▶ Suggest Fix  │
│       │              │                 │              │        │
│       ▼              ▼                 ▼              ▼        │
│   Extract Loc    70+ Patterns     ChromaDB      Index to DB    │
│   (file:line)   (no LLM needed)  (semantic)   (learning loop)  │
└────────────────────────────────────────────────────────────────┘
```

### Why This Approach?

1. **No LLM Costs** - Pattern matching is free and fast
2. **Deterministic** - Same input always produces same output
3. **Offline Capable** - Works without internet connectivity
4. **Auditable** - Every pattern is visible and explainable
5. **Extensible** - Easy to add new patterns for specific errors

### What Production Would Add

1. **LLM Layer** - For unknown patterns, use GPT-4 to generate diagnosis
2. **Tool Integrations** - kubectl, AWS CLI, Prometheus queries
3. **Auto-Remediation** - Execute fixes with approval workflow
4. **Observability** - Metrics, tracing, logging at scale
5. **Multi-tenancy** - Isolated knowledge bases per customer

---

## Knowledge Base Seeding

### From Jira (Enterprise)
```bash
export JIRA_SERVER=https://company.atlassian.net
export JIRA_EMAIL=you@company.com
export JIRA_API_TOKEN=your-token

python backend/scripts/seed_knowledge_base.py \
  --source jira \
  --project PROD \
  --labels incident,production \
  --max-tickets 1000
```

### From JSON (Testing)
```bash
# Create incidents.json
echo '[
  {"incident_id": "test-1", "stack_trace": "ValueError: invalid input", "resolution": "Validate input before processing"},
  {"incident_id": "test-2", "stack_trace": "ConnectionError: timeout", "resolution": "Increase connection timeout"}
]' > incidents.json

python backend/scripts/seed_knowledge_base.py --source json --file incidents.json
```

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `REDIS_HOST` | localhost | Redis server host |
| `REDIS_PORT` | 6379 | Redis server port |
| `CHROMA_HOST` | localhost | ChromaDB server host |
| `CHROMA_PORT` | 8000 | ChromaDB server port |
| `JIRA_SERVER` | - | Jira instance URL (optional) |
| `JIRA_EMAIL` | - | Jira user email (optional) |
| `JIRA_API_TOKEN` | - | Jira API token (optional) |

---

## License

MIT License - Built as a demonstration of Neubird's agentic AI SRE capabilities.
