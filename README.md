# Neubird Agent - Agentic AI SRE

An autonomous incident resolution system that uses **Gemini LLM** and **RAG** (Retrieval-Augmented Generation) to diagnose and resolve production incidents in real-time.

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
│  │  Query ChromaDB │  Gemini LLM      │  Emit Fix     │ Index to │          │
│  │  for similar    │  AI Analysis     │  to Frontend  │ VectorDB │          │
│  │  incidents ≥75% │                  │               │          │          │
│  └──────────────────────────────────────────────────────────────┘          │
│                              │                                              │
│              ┌───────────────┴───────────────┐                             │
│              ▼                               ▼                              │
│    ┌──────────────────┐           ┌──────────────────┐                     │
│    │     ChromaDB     │           │   Gemini API     │                     │
│    │   (Vector DB)    │           │ (gemini-2.0-flash)│                     │
│    └──────────────────┘           └──────────────────┘                     │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Core Components

| Component | Technology | Purpose |
|-----------|------------|---------|
| Frontend | Next.js + Framer Motion | Real-time dashboard with SSE streaming |
| API Server | FastAPI | REST endpoints + SSE streaming |
| Agent | Python async | Autonomous RCA pipeline |
| Vector DB | ChromaDB | Semantic search over past incidents |
| LLM | Google Gemini 2.0 Flash | AI-powered error analysis |
| Message Queue | Redis | Pub/Sub for real-time events |

---

## How It Works

```
Stack Trace Input
       │
       ▼
┌─────────────────────────────┐
│  1. RAG Search (ChromaDB)   │
│  Search for similar errors  │
└─────────────────────────────┘
       │
       ▼
   ≥75% Match? ──YES──▶ Return cached resolution
       │
       NO
       │
       ▼
┌─────────────────────────────┐
│  2. Gemini LLM Analysis     │
│  AI generates diagnosis     │
│  and recommended fix        │
└─────────────────────────────┘
       │
       ▼
┌─────────────────────────────┐
│  3. Learn & Index           │
│  Store in ChromaDB for      │
│  future similar errors      │
└─────────────────────────────┘
```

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
  "id": "inc-12345",
  "title": "Production Error",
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

// Multiple RAG matches found
{"type": "multiple_matches", "matches": [
  {"rank": 1, "resolution": "...", "confidence": 85, "incident_id": "inc-001"},
  {"rank": 2, "resolution": "...", "confidence": 62, "incident_id": "inc-002"}
], "total_found": 3}

// LLM Analysis
{"type": "update", "step": "analysis", "message": "Analyzing with AI..."}

// Resolution
{"type": "update", "step": "resolution", "message": "Recommended Fix: ..."}
```

---

## Quick Start

### Prerequisites
- Python 3.10+
- Node.js 18+
- Google Gemini API Key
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
# Create .env file
cat > .env << EOF
REDIS_HOST=localhost
REDIS_PORT=6379
CHROMA_HOST=localhost
CHROMA_PORT=8000
GEMINI_API_KEY=your-gemini-api-key-here
EOF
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
  File "/app/services/payment.py", line 127, in process_payment
    raise ConnectionError("Failed to connect to Stripe API: timeout")
ConnectionError: Failed to connect to Stripe API: timeout after 30s
```

You'll get an AI-generated diagnosis and fix!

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
│   │   ├── rca_agent.py        # Core agent logic
│   │   ├── llm_service.py      # Gemini LLM integration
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
| **Analysis Engine** | Gemini 2.0 Flash LLM for AI-powered analysis |
| **RAG Threshold** | 75% similarity required to use cached resolution |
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
│  Stack Trace ──▶ RAG Search ──▶ Gemini LLM ──▶ Suggest Fix     │
│       │              │               │              │          │
│       ▼              ▼               ▼              ▼          │
│   Receive Input   ≥75% Match?    AI Analysis   Index to DB     │
│                  (use cache)   (generate fix)  (learning)      │
└────────────────────────────────────────────────────────────────┘
```

### What This Implementation Demonstrates

1. **Real LLM Integration** - Gemini 2.0 Flash for AI-powered analysis
2. **RAG Pipeline** - ChromaDB for semantic similarity search
3. **Learning Loop** - Every resolution is indexed for future use
4. **Real-time UI** - SSE streaming for live updates
5. **Production-Ready Architecture** - Docker, Redis, async processing

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `GEMINI_API_KEY` | **required** | Google Gemini API key |
| `REDIS_HOST` | localhost | Redis server host |
| `REDIS_PORT` | 6379 | Redis server port |
| `CHROMA_HOST` | localhost | ChromaDB server host |
| `CHROMA_PORT` | 8000 | ChromaDB server port |
| `JIRA_SERVER` | - | Jira instance URL (optional) |
| `JIRA_EMAIL` | - | Jira user email (optional) |
| `JIRA_API_TOKEN` | - | Jira API token (optional) |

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
echo '[
  {"incident_id": "test-1", "stack_trace": "ValueError: invalid input", "resolution": "Validate input"},
  {"incident_id": "test-2", "stack_trace": "ConnectionError: timeout", "resolution": "Increase timeout"}
]' > incidents.json

python backend/scripts/seed_knowledge_base.py --source json --file incidents.json
```

---

## License

MIT License - Built as a demonstration of Neubird's agentic AI SRE capabilities.
