# AUREVO

### Travel Beyond Ordinary

An AI-powered travel planning platform designed to turn a budget and trip duration into a personalized travel experience through intelligent recommendations, multi-agent orchestration and human-in-the-loop planning.

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white) ![Next.js](https://img.shields.io/badge/Next.js-000000?logo=nextdotjs) ![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white) ![Status](https://img.shields.io/badge/Status-In%20Development-orange)

## Overview

Planning a trip often requires switching between multiple platforms to research destinations, compare transportation, find accommodation and manage expenses. AUREVO aims to simplify this process through a unified, budget-first AI travel planning experience.

Unlike conventional search-first travel platforms, AUREVO is designed to begin with two essential inputs: **travel budget and trip duration**. Additional information is collected only when required to refine the journey.

## Key Features

### Implemented / Under Development

- User registration, authentication and JWT-based authorization.
- Modern, responsive travel dashboard and trip management.
- AI-powered destination recommendations based on budget and duration.
- Domestic and international destination suggestions where feasible.
- Destination exploration, refinement and feasibility validation.
- Supervisor agent and structured travel planning schemas.
- Configurable LLM providers with fallback support.
- PostgreSQL persistence and database migrations.

### Planned Capabilities

- Flight and train search and comparison using authorized data providers.
- Accommodation recommendations and availability checks.
- Budget allocation across transport, stays, food, activities and local travel.
- Personalized day-wise itinerary generation.
- Consolidated travel plans and human approval checkpoints.
- Booking integration through authorized APIs or affiliate links.

## How It Works

The following diagram represents the intended end-to-end planning architecture. Downstream agents and booking integrations are planned, not verified as operational.

```mermaid
flowchart TD
    A[User enters budget and trip duration] --> B[Destination Agent]
    B --> C[User selects destination]
    C --> D[Supervisor and workflow orchestration]
    D --> E[Transport Agent]
    D --> F[Accommodation Agent]
    D --> G[Research Agent]
    E --> H[Budget Optimization Agent]
    F --> H
    G --> H
    H --> I[Itinerary Agent]
    I --> J[Consolidated Travel Plan]
    J --> K{User approval}
    K -->|Revise| D
    K -->|Approve| L[Authorized Booking Integration]
```

## Technology Stack

| Layer | Technologies |
| --- | --- |
| Frontend | Next.js, React, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI, Pydantic |
| AI orchestration | LangChain, structured agent workflows |
| LLM providers | Groq, Google Gemini, Ollama |
| Database | PostgreSQL |
| ORM and migrations | SQLAlchemy, Alembic |
| Authentication | JWT |
| Infrastructure | Docker, Docker Compose |
| Testing | Python unittest |

## Project Structure

```text
AUREVO/
├── frontend/                 # Next.js web application
├── backend/
│   ├── app/
│   │   ├── agents/           # AI agents and prompts
│   │   ├── api/              # API endpoints
│   │   ├── core/             # Configuration and LLM setup
│   │   ├── models/           # Database models
│   │   ├── schemas/          # Data validation and contracts
│   │   ├── workflows/        # Planning state and actions
│   │   └── main.py           # FastAPI entry point
│   ├── alembic/              # Database migrations
│   └── tests/                # Automated tests
├── docs/                     # Project documentation
├── infrastructure/           # Infrastructure configuration
├── docker-compose.yml
└── README.md
```

## Getting Started

### Prerequisites

- Python and Node.js versions compatible with the project dependencies
- npm, Git and Docker Desktop
- PostgreSQL (local or Docker)
- API credentials for the configured hosted LLM provider, or Ollama for local inference

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/AUREVO.git
cd AUREVO
```

Replace `YOUR_USERNAME` with the repository owner's GitHub username.

### 2. Start the database

From the project root, review `docker-compose.yml` and start the configured services:

```bash
docker compose up -d
```

### 3. Configure the backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create a local `.env` using the project's configuration or example file. Configure the database connection, JWT secret and selected LLM provider. Example LLM settings:

```dotenv
LLM_PROVIDER=groq
LLM_FALLBACK_ENABLED=true
GROQ_API_KEY=your_groq_api_key
GEMINI_API_KEY=your_gemini_api_key
OLLAMA_BASE_URL=http://localhost:11434
LLM_TEMPERATURE=0.2
LLM_TIMEOUT=60
```

Set provider model identifiers and database/authentication variables according to `backend/app/core/config.py`. Use real credentials only in your local environment; never commit them.

```powershell
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```

### 4. Start the frontend

Open another terminal from the project root:

```bash
cd frontend
npm ci
npm run dev
```

| Service | Local URL |
| --- | --- |
| Frontend | http://localhost:3000 |
| Backend | http://localhost:8000 |
| API documentation | http://localhost:8000/docs |

### 5. Run tests

From the backend directory with the virtual environment activated:

```bash
python -m unittest discover -s tests -v
```

## Design Principles

- **Budget-first planning:** prioritize recommendations that fit the user's financial constraints.
- **Multi-agent architecture:** separate planning responsibilities into specialized components.
- **Human-in-the-loop:** retain user control over important decisions and booking approvals.
- **Provider flexibility:** support hosted and local language models.
- **Reliable travel information:** distinguish AI estimates from verified prices, availability and booking confirmations.
- **Privacy and security:** keep credentials and sensitive configuration outside version control.

## Development Roadmap

| Milestone | Status |
| --- | --- |
| Project foundation and authentication | Implemented |
| Travel dashboard and trip management | Implemented |
| AI destination recommendation engine | In development |
| Supervisor and planning workflow | In development |
| Live transport and accommodation integrations | Planned |
| Budget optimization and itinerary generation | Planned |
| Human approval and booking integration | Planned |
| Production deployment and monitoring | Planned |

## Vision

AUREVO aims to evolve into an intelligent travel companion that reduces the complexity of travel planning while giving travelers greater control over their budget, preferences and decisions.

## Developer

**Om Mamtora**  
M.Sc. Data Science | AI, Generative AI and Agentic AI

---

**AUREVO — Travel Beyond Ordinary**

This project is actively under development. AI-generated travel recommendations and estimated costs are not guarantees of availability or final pricing.
