# Understudy — Project Conventions

## What is Understudy?
Browser automation platform: user demos once, AI takes over. Chrome Extension (MV3) + AWS cloud backend.
For Amazon Nova AI Hackathon 2026.

## Tech Stack
- **Backend**: Python 3.11, FastAPI, Mangum (Lambda adapter)
- **AI**: Nova Act SDK (browser automation), Nova 2 Lite via Bedrock (synthesis/healing), Nova Multimodal Embeddings
- **Storage**: DynamoDB (workflows/runs/concurrency), S3 (screenshots/logs), OpenSearch Serverless (vector search)
- **Extension**: Plain JS, Chrome MV3, no build tools, dynamic content script injection

## Key Constraints (DO NOT VIOLATE)
1. Recording uses Playwright CDP-style selectors, NOT Nova Act
2. Synthesized code outputs semantic instructions (`nova.act("click search button")`), NEVER coordinates
3. Self-healing rewrites max 2 times → then escalate to human
4. Credentials ONLY in user's own Secrets Manager, never in Understudy DB
5. Passive discovery data: only domain+path+time+actionCount, no page content

## Code Style
- Python: type hints, Pydantic models, async where beneficial
- Extension JS: ES2022+, no frameworks, plain DOM
- All API routes return JSON with consistent error format
- Environment config via pydantic-settings (backend/config.py)

## Branch Strategy
- Local: `master`, Remote main: `main`

## Running Locally
```bash
cd backend && source ../.venv/bin/activate && uvicorn main:app --reload --port 17900
```
