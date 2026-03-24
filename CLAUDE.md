# google-slide-optimizer

AI-powered Google Slides pitch deck optimizer. Analyzes existing slides and generates structured visual layout suggestions with shape-based transformations, scoring, and JSON output for direct Google Slides implementation.

## Stack
- Frontend: Next.js + TypeScript + Tailwind CSS
- Backend: FastAPI (Python)
- AI: Claude API (Anthropic)
- Integration: Google Slides API + Google Drive API

## Start Commands
```bash
# Backend
cd backend && pip install -r requirements.txt && uvicorn main:app --reload --port 8000

# Frontend
cd frontend && npm install && npm run dev
```

## Architecture
- Backend: REST API on port 8000
- Frontend: Next.js on port 3000
- AI: Claude API for slide analysis and layout generation
- Google: OAuth 2.0 for Slides API access

## Key Features
1. Slide input (title + content + optional layout description)
2. AI analysis (slide type, problems, intent)
3. 3-5 layout transformation concepts
4. Shape-based construction instructions
5. JSON output for direct Google Slides implementation
6. Slide scoring (clarity, hierarchy, readability, pitch-readiness)
