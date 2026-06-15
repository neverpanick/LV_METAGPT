# AgentForge

A full-stack AI app builder. Describe your idea, watch a team of AI agents plan and build it, then download the generated code.

## Agent Team

| Agent | Role | Colour |
|---|---|---|
| Alex Chen | CEO — business scope & goals | Purple |
| Jordan Kim | CTO — tech stack & architecture | Teal |
| Sarah Liu | ProductManager — PRD | Blue |
| Maya Patel | FrontendDeveloper — React/Next.js code | Amber |
| Carlos Rivera | BackendDeveloper — API & DB code | Pink |
| Riley Chen | QATester — test cases & issues | Orange |
| Morgan Taylor | SeniorQA — final quality sign-off | Green |

## Prerequisites

- Python 3.11
- Node.js 18+ (20 LTS recommended)
- An Anthropic API key

## Setup

### 1. Clone & configure

```bash
cd ~/LV_METAGPT
cp .env.example backend/.env
# Edit backend/.env and add your ANTHROPIC_API_KEY
```

### 2. Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate        # macOS/Linux
# venv\Scripts\activate         # Windows
pip install -r requirements.txt
```

MetaGPT is installed from the cloned repo (`../LV_MetaGptMetaGPT`) as an editable package.

### 3. Frontend

```bash
cd frontend
npm install
```

## Running

Open two terminals from the `~/LV_METAGPT` folder (or just run `./start_all.sh`):

**Terminal 1 — Backend**
```bash
cd backend
source venv/bin/activate
uvicorn main:app --reload --port 8000
```

**Terminal 2 — Frontend**
```bash
cd frontend
npm run dev -- -p 3001
```

Open **http://localhost:3001** in your browser.

## How it works

1. Type your app idea (and optionally upload ordered screen designs).
2. Agents run in sequence: CEO → CTO → ProductManager.
3. The pipeline **pauses** — you review the plan and click **Approve** or **Request Changes**.
4. After approval: FrontendDeveloper → BackendDeveloper → QATester → SeniorQA generate the code.
5. Download the complete codebase as a ZIP.
6. At any point, click an agent name to open a direct chat panel.

## Project structure

```
~/LV_METAGPT/
├── backend/
│   ├── main.py              FastAPI entry point
│   ├── config.py            Environment settings
│   ├── requirements.txt
│   ├── db/                  SQLAlchemy models + database setup
│   ├── api/                 REST routes + WebSocket manager
│   ├── agents/              MetaGPT Role subclasses (one per agent)
│   └── pipeline/            Orchestrator, approval gate, screen parser
├── frontend/
│   ├── app/                 Next.js 14 App Router pages
│   ├── components/          React components
│   ├── lib/                 Zustand store, WebSocket client, API client
│   └── types/               Shared TypeScript types
└── LV_MetaGptMetaGPT/       Cloned MetaGPT repo (used as base)
```
