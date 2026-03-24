# Google Slide Optimizer Phase 2+3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire Google OAuth login → Google Slides import → real Claude text analysis → analysis display, end-to-end.

**Architecture:** next-auth v5 handles Google OAuth on the frontend; the Google access_token is forwarded as a Bearer header on every FastAPI call; the backend validates it via Google's userinfo endpoint. Claude analyses slide text via a single tool_use call; results are stored per-slide in SQLite. The analysis display page reads the assembled result from a new `/api/analysis/{job_id}` route.

**Tech Stack:** FastAPI + SQLAlchemy async + SQLite · Anthropic SDK (tool_use) · Google Slides API · Next.js 16 + next-auth v5 + TanStack Query + Zustand + Tailwind

---

## File Map

### Backend — modified
| File | Change |
|------|--------|
| `backend/db/models.py` | Add `global_score`, `global_summary` to `GsoJob` |
| `backend/schemas/analysis.py` | Replace stub schemas with `SlideIssue`, `SlideResult`, `AnalysisResult` |
| `backend/services/ai_analyzer.py` | Replace stub with real Claude tool_use call |
| `backend/services/analysis_job.py` | Store new schema; write global fields to job row |
| `backend/routes/auth.py` | Fix `GET /api/auth/me` to use Bearer header |
| `backend/routes/jobs.py` | Add Bearer auth + ownership check |
| `backend/routes/slides.py` | Simplify `ImportRequest`; add `GET /api/slides` |
| `backend/main.py` | Register analysis router |

### Backend — new
| File | Purpose |
|------|---------|
| `backend/deps.py` | Reusable `get_current_user` FastAPI dependency (Bearer → GsoUser) |
| `backend/routes/analysis.py` | `GET /api/analysis/{job_id}` |

### Frontend — new
| File | Purpose |
|------|---------|
| `frontend/auth.ts` | next-auth v5 config: GoogleProvider + JWT/session callbacks |
| `frontend/src/app/api/auth/[...nextauth]/route.ts` | next-auth route handler |
| `frontend/src/middleware.ts` | Protect `/dashboard`, `/import`, `/analysis/*` |
| `frontend/src/lib/api.ts` | `apiFetch` — Bearer-injecting fetch wrapper (client-side) |
| `frontend/src/stores/authStore.ts` | Zustand: `userId` for display |
| `frontend/src/hooks/useAuth.ts` | Exchange access_token → GsoUser.id on mount |
| `frontend/src/components/layout/AuthInitializer.tsx` | Client wrapper that calls `useAuth`, blocks children until ready |
| `frontend/src/hooks/useImport.ts` | TanStack mutation: POST /api/slides/import |
| `frontend/src/hooks/useJobPolling.ts` | TanStack query: poll GET /api/jobs/{job_id} |
| `frontend/src/hooks/usePresentations.ts` | TanStack query: GET /api/slides |
| `frontend/src/components/slides/SlideUrlInput.tsx` | URL input with validation + ID extraction |
| `frontend/src/components/slides/JobProgressBar.tsx` | Animated progress: pending→running→complete/failed |
| `frontend/src/components/analysis/GlobalScoreHeader.tsx` | Score + summary header |
| `frontend/src/components/analysis/SuggestionCard.tsx` | Per-issue card with severity badge |
| `frontend/src/app/login/page.tsx` | Google sign-in page |
| `frontend/src/app/analysis/[job_id]/page.tsx` | Analysis results page |

### Frontend — modified
| File | Change |
|------|--------|
| `frontend/src/app/layout.tsx` | Add SessionProvider + QueryClientProvider + AuthInitializer |
| `frontend/src/app/page.tsx` | Redirect authenticated → /dashboard, unauthenticated → /login |
| `frontend/src/app/import/page.tsx` | Replace placeholder with real import form |
| `frontend/src/app/dashboard/page.tsx` | Replace hardcoded zeros with real data |

---

## Task 1: Prerequisites — env files + dependencies

**Files:**
- Create: `backend/.env.local`
- Create: `frontend/.env.local`
- Modify: `frontend/package.json` (via npm install)

- [ ] **Step 1: Create `backend/.env.local`**

  Create the file at `google-slide-optimizer/backend/.env.local` with these contents (fill in your real values):
  ```
  ANTHROPIC_API_KEY=sk-ant-...
  GOOGLE_CLIENT_ID=<your-client-id>.apps.googleusercontent.com
  GOOGLE_CLIENT_SECRET=GOCSPX-...
  DEBUG=true
  ```

- [ ] **Step 2: Create `frontend/.env.local`**

  Create the file at `google-slide-optimizer/frontend/.env.local`:
  ```
  NEXTAUTH_URL=http://localhost:3000
  NEXTAUTH_SECRET=<run: openssl rand -hex 32>
  GOOGLE_CLIENT_ID=<same client id as above>
  GOOGLE_CLIENT_SECRET=<same secret as above>
  NEXT_PUBLIC_API_URL=http://localhost:8000
  ```

  > The Google Cloud Console OAuth client must have `http://localhost:3000/api/auth/callback/google` listed as an Authorized Redirect URI.

- [ ] **Step 3: Install frontend dependencies**

  ```bash
  cd /Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer/frontend
  npm install next-auth@beta zustand @tanstack/react-query
  ```

  Expected: no errors, `package.json` updated with three new deps.

- [ ] **Step 4: Delete old DB**

  ```bash
  rm -f /Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer/gso.db
  ```

- [ ] **Step 5: Verify backend imports cleanly**

  ```bash
  cd /Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer
  python -c "from backend.main import app; print('OK')"
  ```

  Expected: `OK`

---

## Task 2: Shared auth dependency

Create a reusable FastAPI dependency so every route gets the current `GsoUser` from the Bearer token — one place, not repeated in every route.

**Files:**
- Create: `backend/deps.py`

- [ ] **Step 1: Create `backend/deps.py`**

  ```python
  """Shared FastAPI dependencies."""
  from __future__ import annotations

  import httpx
  from fastapi import Depends, Header, HTTPException, status
  from sqlalchemy import select
  from sqlalchemy.ext.asyncio import AsyncSession

  from backend.db.database import get_db
  from backend.db.models import GsoUser

  GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


  async def get_current_user(
      authorization: str = Header(...),
      db: AsyncSession = Depends(get_db),
  ) -> GsoUser:
      """Extract Bearer token → verify with Google → return GsoUser.

      Raises 401 if token is missing, invalid, or user not registered.
      """
      if not authorization.startswith("Bearer "):
          raise HTTPException(
              status_code=status.HTTP_401_UNAUTHORIZED,
              detail="Missing or malformed Authorization header",
          )
      access_token = authorization.removeprefix("Bearer ")

      async with httpx.AsyncClient(timeout=10.0) as client:
          resp = await client.get(
              GOOGLE_USERINFO_URL,
              headers={"Authorization": f"Bearer {access_token}"},
          )

      if resp.status_code != 200:
          raise HTTPException(
              status_code=status.HTTP_401_UNAUTHORIZED,
              detail="Invalid or expired Google access token",
          )

      google_sub = resp.json().get("sub")
      if not google_sub:
          raise HTTPException(
              status_code=status.HTTP_401_UNAUTHORIZED,
              detail="Could not read sub from Google userinfo",
          )

      result = await db.execute(select(GsoUser).where(GsoUser.google_sub == google_sub))
      user = result.scalar_one_or_none()
      if not user:
          raise HTTPException(
              status_code=status.HTTP_401_UNAUTHORIZED,
              detail="User not found. Call POST /api/auth/token first.",
          )
      return user
  ```

- [ ] **Step 2: Smoke-test the import**

  ```bash
  cd /Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer
  python -c "from backend.deps import get_current_user; print('OK')"
  ```

  Expected: `OK`

- [ ] **Step 3: Commit**

  ```bash
  cd /Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer
  git add backend/deps.py
  git commit -m "feat: add get_current_user Bearer dependency"
  ```

---

## Task 3: Fix Phase 1 routes — auth model compliance

Fix the three existing routes that violate the Bearer-only auth model.

**Files:**
- Modify: `backend/routes/auth.py`
- Modify: `backend/routes/jobs.py`
- Modify: `backend/routes/slides.py`

- [ ] **Step 1: Fix `GET /api/auth/me` in `backend/routes/auth.py`**

  Replace the `get_me` function (the one that takes `access_token: str` as a query param):

  ```python
  @router.get("/me", response_model=UserResponse)
  async def get_me(
      current_user: GsoUser = Depends(get_current_user),
  ) -> UserResponse:
      """Return the current user from Bearer token."""
      return UserResponse(
          id=current_user.id,
          email=current_user.email,
          name=current_user.name,
          picture=current_user.picture,
      )
  ```

  Add the import at the top of the file:
  ```python
  from backend.deps import get_current_user
  ```

- [ ] **Step 2: Fix `GET /api/jobs/{job_id}` in `backend/routes/jobs.py`**

  Add import:
  ```python
  from backend.deps import get_current_user
  from backend.db.models import GsoAnalysisResult, GsoJob, GsoPresentation, GsoUser
  ```

  Replace the `get_job` function:

  ```python
  @router.get("/{job_id}", response_model=JobDetailResponse)
  async def get_job(
      job_id: str,
      current_user: GsoUser = Depends(get_current_user),
      db: AsyncSession = Depends(get_db),
  ) -> JobDetailResponse:
      """Return job status for the authenticated user."""
      job = await db.get(GsoJob, job_id)
      if not job:
          raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

      # Verify ownership via presentation
      presentation = await db.get(GsoPresentation, job.presentation_id)
      if not presentation or presentation.owner_id != current_user.id:
          raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

      job_status = JobStatus(
          job_id=job.id,
          presentation_id=job.presentation_id,
          status=job.status,
          error=job.error,
          started_at=job.started_at,
          finished_at=job.finished_at,
          created_at=job.created_at,
      )

      results = None
      if job.status == "completed":
          rows = await db.execute(
              select(GsoAnalysisResult)
              .where(GsoAnalysisResult.job_id == job_id)
              .order_by(GsoAnalysisResult.slide_index)
          )
          analysis_rows = rows.scalars().all()
          results = [
              {
                  "slide_index": r.slide_index,
                  "score": json.loads(r.score_json) if r.score_json else None,
              }
              for r in analysis_rows
          ]

      return JobDetailResponse(job=job_status, results=results)
  ```

- [ ] **Step 3: Fix `POST /api/slides/import` in `backend/routes/slides.py`**

  Replace `ImportRequest`:
  ```python
  class ImportRequest(BaseModel):
      google_presentation_id: str
  ```

  Replace the `import_presentation` function signature and user-lookup block:
  ```python
  @router.post("/import", response_model=ImportResponse, status_code=status.HTTP_202_ACCEPTED)
  async def import_presentation(
      body: ImportRequest,
      background_tasks: BackgroundTasks,
      current_user: GsoUser = Depends(get_current_user),
      authorization: str = Header(...),
      db: AsyncSession = Depends(get_db),
  ) -> ImportResponse:
      """Import a Google Slides presentation and kick off background analysis."""
      access_token = authorization.removeprefix("Bearer ")

      client = GoogleSlidesClient(access_token)
      try:
          raw = await asyncio.get_event_loop().run_in_executor(
              None, client.get_presentation, body.google_presentation_id
          )
      except Exception as exc:
          logger.error("Failed to fetch presentation %s: %s", body.google_presentation_id, exc)
          raise HTTPException(
              status_code=status.HTTP_502_BAD_GATEWAY,
              detail=f"Could not fetch presentation from Google: {exc}",
          )

      parsed: ParsedPresentation = parse_presentation(raw)

      presentation = GsoPresentation(
          owner_id=current_user.id,
          google_presentation_id=body.google_presentation_id,
          title=parsed.title,
          slide_count=parsed.slide_count,
          raw_json=json.dumps(raw),
      )
      db.add(presentation)
      await db.flush()

      job = GsoJob(presentation_id=presentation.id, status="pending")
      db.add(job)
      await db.flush()

      background_tasks.add_task(run_analysis_job, job.id, presentation.id)

      logger.info("Imported presentation %s (%d slides), job %s queued",
                  presentation.id, parsed.slide_count, job.id)

      return ImportResponse(
          presentation_id=presentation.id,
          job_id=job.id,
          title=parsed.title,
          slide_count=parsed.slide_count,
          message="Presentation imported. Analysis job queued.",
      )
  ```

  Add import at top of `slides.py`:
  ```python
  from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, status
  from backend.deps import get_current_user
  ```

  Remove the old `body.user_id` and `body.access_token` references.

- [ ] **Step 4: Verify imports**

  ```bash
  cd /Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer
  python -c "from backend.routes.auth import router; from backend.routes.jobs import router; from backend.routes.slides import router; print('OK')"
  ```

  Expected: `OK`

- [ ] **Step 5: Commit**

  ```bash
  git add backend/routes/auth.py backend/routes/jobs.py backend/routes/slides.py
  git commit -m "fix: enforce Bearer-only auth on all existing routes"
  ```

---

## Task 4: DB model + schema update

**Files:**
- Modify: `backend/db/models.py`
- Modify: `backend/schemas/analysis.py`

- [ ] **Step 1: Add columns to `GsoJob` in `backend/db/models.py`**

  Find the `GsoJob` class and add after the existing columns:
  ```python
  global_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
  global_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
  ```

  Ensure `Integer`, `Text`, and `Optional` are imported (they should already be in the file).

- [ ] **Step 2: Replace `backend/schemas/analysis.py`**

  ```python
  from __future__ import annotations
  from pydantic import BaseModel


  class SlideIssue(BaseModel):
      issue_type: str  # too_much_text | missing_header | weak_headline | no_call_to_action | missing_narrative | inconsistent_structure
      severity: str    # low | medium | high
      description: str
      suggested_fix: str


  class SlideResult(BaseModel):
      slide_index: int
      score: int  # 0-100
      issues: list[SlideIssue]


  class AnalysisResult(BaseModel):
      job_id: str
      presentation_id: str
      global_score: int
      global_summary: str
      slide_results: list[SlideResult]
  ```

- [ ] **Step 3: Verify**

  ```bash
  python -c "from backend.schemas.analysis import AnalysisResult, SlideResult, SlideIssue; print('OK')"
  ```

- [ ] **Step 4: Commit**

  ```bash
  git add backend/db/models.py backend/schemas/analysis.py
  git commit -m "feat: update GsoJob columns and replace analysis schemas"
  ```

---

## Task 5: Real Claude AI analyzer

Replace the stub in `ai_analyzer.py` with a real `claude-sonnet-4-6` tool_use call.

**Files:**
- Modify: `backend/services/ai_analyzer.py`

- [ ] **Step 1: Write `backend/services/ai_analyzer.py`**

  ```python
  """AI analysis service — single-pass text analysis via Claude tool_use."""
  from __future__ import annotations

  import logging

  import anthropic

  from backend.config.settings import settings
  from backend.schemas.analysis import AnalysisResult, SlideIssue, SlideResult
  from backend.schemas.presentation import ParsedPresentation

  logger = logging.getLogger(__name__)

  ANALYZE_TEXT_TOOL = {
      "name": "analyze_presentation_text",
      "description": "Analyse the text content of a Google Slides presentation and return structured feedback.",
      "input_schema": {
          "type": "object",
          "properties": {
              "global_score": {"type": "integer", "minimum": 0, "maximum": 100},
              "global_summary": {"type": "string"},
              "slide_results": {
                  "type": "array",
                  "items": {
                      "type": "object",
                      "properties": {
                          "slide_index": {"type": "integer"},
                          "score": {"type": "integer", "minimum": 0, "maximum": 100},
                          "issues": {
                              "type": "array",
                              "items": {
                                  "type": "object",
                                  "properties": {
                                      "issue_type": {
                                          "type": "string",
                                          "enum": [
                                              "too_much_text", "missing_header", "weak_headline",
                                              "no_call_to_action", "missing_narrative", "inconsistent_structure",
                                          ],
                                      },
                                      "severity": {"type": "string", "enum": ["low", "medium", "high"]},
                                      "description": {"type": "string"},
                                      "suggested_fix": {"type": "string"},
                                  },
                                  "required": ["issue_type", "severity", "description", "suggested_fix"],
                              },
                          },
                      },
                      "required": ["slide_index", "score", "issues"],
                  },
              },
          },
          "required": ["global_score", "global_summary", "slide_results"],
      },
  }


  def _build_prompt(presentation: ParsedPresentation) -> str:
      lines = [
          f"Presentation title: {presentation.title}",
          f"Total slides: {presentation.slide_count}",
          "",
          "Slide content:",
      ]
      for slide in presentation.slides:
          texts = []
          for shape in slide.shapes:
              if shape.text_content:
                  texts.append(shape.text_content.strip())
          content = " | ".join(texts) if texts else "(no text content)"
          lines.append(f"  Slide {slide.index}: {content}")

      lines += [
          "",
          "Analyse this presentation. For slides with no text, assign score=50 and return issues=[].",
          "Be specific and actionable in suggested_fix values.",
      ]
      return "\n".join(lines)


  async def analyze_presentation(
      job_id: str,
      presentation: ParsedPresentation,
  ) -> AnalysisResult:
      """Run Claude tool_use analysis on slide text. Returns structured AnalysisResult."""
      logger.info("Analysing presentation %s (%d slides) via Claude", presentation.presentation_id, presentation.slide_count)

      client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
      prompt = _build_prompt(presentation)

      response = client.messages.create(
          model="claude-sonnet-4-6",
          max_tokens=4096,
          tools=[ANALYZE_TEXT_TOOL],
          tool_choice={"type": "tool", "name": "analyze_presentation_text"},
          messages=[{"role": "user", "content": prompt}],
      )

      tool_block = next((b for b in response.content if b.type == "tool_use"), None)
      if not tool_block:
          raise ValueError("Claude did not return a tool_use block")

      data = tool_block.input

      slide_results = [
          SlideResult(
              slide_index=s["slide_index"],
              score=s["score"],
              issues=[SlideIssue(**i) for i in s.get("issues", [])],
          )
          for s in data["slide_results"]
      ]

      return AnalysisResult(
          job_id=job_id,
          presentation_id=presentation.presentation_id,
          global_score=data["global_score"],
          global_summary=data["global_summary"],
          slide_results=slide_results,
      )
  ```

- [ ] **Step 2: Verify import**

  ```bash
  python -c "from backend.services.ai_analyzer import analyze_presentation; print('OK')"
  ```

  Expected: `OK`

- [ ] **Step 3: Commit**

  ```bash
  git add backend/services/ai_analyzer.py
  git commit -m "feat: replace AI stub with real Claude tool_use analyzer"
  ```

---

## Task 6: Update analysis job runner

Update `analysis_job.py` to store the new schema and write global fields to the job row.

**Files:**
- Modify: `backend/services/analysis_job.py`

- [ ] **Step 1: Update `_run` in `backend/services/analysis_job.py`**

  Replace the storage block (after `result = await analyze_presentation(...)`):

  ```python
  # Persist per-slide results
  for slide_result in result.slide_results:
      analysis_row = GsoAnalysisResult(
          job_id=job_id,
          slide_index=slide_result.slide_index,
          score_json=slide_result.model_dump_json(),
          suggestions_json="",  # unused this iteration
      )
      session.add(analysis_row)

  # Store global fields on the job row
  job.global_score = result.global_score
  job.global_summary = result.global_summary
  job.status = "completed"
  job.finished_at = datetime.now(timezone.utc)
  await session.commit()
  logger.info("Analysis job %s completed. Global score: %d", job_id, result.global_score)
  ```

  Remove the old `for idx, (score, suggestion) in enumerate(zip(...)):` block.

- [ ] **Step 2: Verify**

  ```bash
  python -c "from backend.services.analysis_job import run_analysis_job; print('OK')"
  ```

- [ ] **Step 3: Commit**

  ```bash
  git add backend/services/analysis_job.py
  git commit -m "feat: store Claude analysis results in new schema format"
  ```

---

## Task 7: New analysis route + slides list route

**Files:**
- Create: `backend/routes/analysis.py`
- Modify: `backend/routes/slides.py`
- Modify: `backend/main.py`

- [ ] **Step 1: Create `backend/routes/analysis.py`**

  ```python
  """Analysis routes.

  GET /api/analysis/{job_id} — Return assembled analysis result for a completed job.
  """
  from __future__ import annotations

  import logging
  from typing import Optional

  from fastapi import APIRouter, Depends, HTTPException, status
  from sqlalchemy import select
  from sqlalchemy.ext.asyncio import AsyncSession

  from backend.db.database import get_db
  from backend.db.models import GsoAnalysisResult, GsoJob, GsoPresentation, GsoUser
  from backend.deps import get_current_user
  from backend.schemas.analysis import SlideResult

  logger = logging.getLogger(__name__)

  router = APIRouter(prefix="/api/analysis", tags=["analysis"])


  from pydantic import BaseModel


  class FullAnalysisResponse(BaseModel):
      job_id: str
      status: str
      presentation_id: str
      global_score: Optional[int] = None
      global_summary: Optional[str] = None
      slide_results: list[SlideResult] = []
      error: Optional[str] = None


  @router.get("/{job_id}", response_model=FullAnalysisResponse)
  async def get_analysis(
      job_id: str,
      current_user: GsoUser = Depends(get_current_user),
      db: AsyncSession = Depends(get_db),
  ) -> FullAnalysisResponse:
      """Return analysis result for a job owned by the current user."""
      job = await db.get(GsoJob, job_id)
      if not job:
          raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")

      presentation = await db.get(GsoPresentation, job.presentation_id)
      if not presentation or presentation.owner_id != current_user.id:
          raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")

      # Return status for non-completed jobs (lets frontend show failed/pending states)
      if job.status != "completed":
          return FullAnalysisResponse(
              job_id=job_id,
              status=job.status,
              presentation_id=job.presentation_id,
              error=job.error,
          )

      rows = await db.execute(
          select(GsoAnalysisResult)
          .where(GsoAnalysisResult.job_id == job_id)
          .order_by(GsoAnalysisResult.slide_index)
      )
      analysis_rows = rows.scalars().all()
      slide_results = [
          SlideResult.model_validate_json(row.score_json)
          for row in analysis_rows
          if row.score_json
      ]

      return FullAnalysisResponse(
          job_id=job_id,
          status="completed",
          presentation_id=job.presentation_id,
          global_score=job.global_score,
          global_summary=job.global_summary,
          slide_results=slide_results,
      )
  ```

- [ ] **Step 2: Add `GET /api/slides` to `backend/routes/slides.py`**

  Add after the existing imports:
  ```python
  from datetime import datetime
  ```

  Add this schema class and route at the bottom of `slides.py`:

  ```python
  class PresentationSummary(BaseModel):
      id: str
      google_presentation_id: str
      title: str
      slide_count: int
      created_at: datetime
      latest_job_status: Optional[str] = None
      latest_job_id: Optional[str] = None


  @router.get("", response_model=list[PresentationSummary])
  async def list_presentations(
      current_user: GsoUser = Depends(get_current_user),
      db: AsyncSession = Depends(get_db),
  ) -> list[PresentationSummary]:
      """List all presentations for the current user, most recent first."""
      result = await db.execute(
          select(GsoPresentation)
          .where(GsoPresentation.owner_id == current_user.id)
          .order_by(GsoPresentation.created_at.desc())
      )
      presentations = result.scalars().all()

      summaries = []
      for p in presentations:
          job_result = await db.execute(
              select(GsoJob)
              .where(GsoJob.presentation_id == p.id)
              .order_by(GsoJob.created_at.desc())
              .limit(1)
          )
          latest_job = job_result.scalar_one_or_none()
          summaries.append(
              PresentationSummary(
                  id=p.id,
                  google_presentation_id=p.google_presentation_id,
                  title=p.title,
                  slide_count=p.slide_count,
                  created_at=p.created_at,
                  latest_job_status=latest_job.status if latest_job else None,
                  latest_job_id=latest_job.id if latest_job else None,
              )
          )
      return summaries
  ```

  Also add `Optional` to the imports at top of `slides.py`:
  ```python
  from typing import Optional
  ```

- [ ] **Step 3: Register analysis router in `backend/main.py`**

  Add after the existing router imports:
  ```python
  from backend.routes import analysis
  ```

  Add after the existing `app.include_router(...)` calls:
  ```python
  app.include_router(analysis.router)
  ```

- [ ] **Step 4: Start backend and verify health**

  ```bash
  cd /Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer
  python -m uvicorn backend.main:app --reload --port 8000
  ```

  In another terminal:
  ```bash
  curl http://localhost:8000/health
  ```

  Expected: `{"status":"ok",...}`

  Also check docs load at: `http://localhost:8000/docs` — you should see all routes including `/api/analysis/{job_id}` and `GET /api/slides`.

- [ ] **Step 5: Commit**

  ```bash
  git add backend/routes/analysis.py backend/routes/slides.py backend/main.py
  git commit -m "feat: add analysis route and presentations list route"
  ```

---

## Task 8: Frontend — next-auth v5 setup

**Files:**
- Create: `frontend/auth.ts`
- Create: `frontend/src/app/api/auth/[...nextauth]/route.ts`
- Create: `frontend/src/middleware.ts`

- [ ] **Step 1: Create `frontend/auth.ts`**

  ```typescript
  import NextAuth from "next-auth"
  import Google from "next-auth/providers/google"

  export const { handlers, auth, signIn, signOut } = NextAuth({
    providers: [Google],
    callbacks: {
      jwt({ token, account }) {
        if (account) {
          token.accessToken = account.access_token
        }
        return token
      },
      session({ session, token }) {
        (session as any).accessToken = token.accessToken
        return session
      },
    },
  })
  ```

- [ ] **Step 2: Create `frontend/src/app/api/auth/[...nextauth]/route.ts`**

  ```typescript
  import { handlers } from "../../../../auth"
  export const { GET, POST } = handlers
  ```

- [ ] **Step 3: Create `frontend/src/middleware.ts`**

  ```typescript
  import { auth } from "../auth"

  export default auth((req) => {
    const isLoggedIn = !!req.auth
    const isAuthPage = req.nextUrl.pathname.startsWith("/login")
    if (!isLoggedIn && !isAuthPage) {
      return Response.redirect(new URL("/login", req.url))
    }
  })

  export const config = {
    matcher: ["/dashboard/:path*", "/import/:path*", "/analysis/:path*"],
  }
  ```

- [ ] **Step 4: Commit**

  ```bash
  cd /Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer/frontend
  git add auth.ts src/app/api/auth src/middleware.ts
  git commit -m "feat: add next-auth v5 Google OAuth setup"
  ```

---

## Task 9: Frontend — API client + auth store + useAuth

**Files:**
- Create: `frontend/src/lib/api.ts`
- Create: `frontend/src/stores/authStore.ts`
- Create: `frontend/src/hooks/useAuth.ts`
- Create: `frontend/src/components/layout/AuthInitializer.tsx`

- [ ] **Step 1: Create `frontend/src/lib/api.ts`**

  ```typescript
  import { getSession } from "next-auth/react"

  export async function apiFetch<T = unknown>(
    path: string,
    options: RequestInit = {}
  ): Promise<T> {
    const session = await getSession()
    const accessToken = (session as any)?.accessToken as string | undefined

    const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        ...(options.headers ?? {}),
      },
    })

    if (!res.ok) {
      const body = await res.json().catch(() => ({}))
      throw new Error((body as any)?.detail ?? `API error ${res.status}`)
    }

    return res.json() as Promise<T>
  }
  ```

- [ ] **Step 2: Create `frontend/src/stores/authStore.ts`**

  ```typescript
  import { create } from "zustand"

  interface AuthStore {
    userId: string | null
    setUserId: (id: string) => void
  }

  export const useAuthStore = create<AuthStore>((set) => ({
    userId: null,
    setUserId: (id) => set({ userId: id }),
  }))
  ```

- [ ] **Step 3: Create `frontend/src/hooks/useAuth.ts`**

  ```typescript
  "use client"

  import { useEffect } from "react"
  import { getSession } from "next-auth/react"
  import { apiFetch } from "@/lib/api"
  import { useAuthStore } from "@/stores/authStore"

  export function useAuth() {
    const { userId, setUserId } = useAuthStore()

    useEffect(() => {
      if (userId) return // already resolved

      async function init() {
        const session = await getSession()
        if (!session) return

        const accessToken = (session as any)?.accessToken as string | undefined
        if (!accessToken) return

        try {
          const user = await apiFetch<{ id: string; email: string }>(
            "/api/auth/token",
            {
              method: "POST",
              body: JSON.stringify({ access_token: accessToken }),
            }
          )
          setUserId(user.id)
        } catch (err) {
          console.error("Failed to exchange token:", err)
        }
      }

      init()
    }, [userId, setUserId])

    return { userId, ready: !!userId }
  }
  ```

- [ ] **Step 4: Create `frontend/src/components/layout/AuthInitializer.tsx`**

  ```typescript
  "use client"

  import { useAuth } from "@/hooks/useAuth"

  export function AuthInitializer({ children }: { children: React.ReactNode }) {
    const { ready } = useAuth()

    if (!ready) {
      return (
        <div className="flex h-screen items-center justify-center">
          <div className="h-6 w-6 animate-spin rounded-full border-2 border-brand-orange border-t-transparent" />
        </div>
      )
    }

    return <>{children}</>
  }
  ```

- [ ] **Step 5: Commit**

  ```bash
  git add src/lib/api.ts src/stores/authStore.ts src/hooks/useAuth.ts src/components/layout/AuthInitializer.tsx
  git commit -m "feat: add API client, auth store, and useAuth hook"
  ```

---

## Task 10: Frontend — update layout + login page + root redirect

**Files:**
- Modify: `frontend/src/app/layout.tsx`
- Modify: `frontend/src/app/page.tsx`
- Create: `frontend/src/app/login/page.tsx`

- [ ] **Step 1: Update `frontend/src/app/layout.tsx`**

  Replace the file contents with (keep existing font/metadata, add providers):

  ```typescript
  import type { Metadata } from "next"
  import { Inter, Plus_Jakarta_Sans } from "next/font/google"
  import "./globals.css"
  import { SessionProvider } from "next-auth/react"
  import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
  import AppShell from "@/components/layout/AppShell"
  import { AuthInitializer } from "@/components/layout/AuthInitializer"

  const inter = Inter({ subsets: ["latin"], variable: "--font-inter" })
  const jakarta = Plus_Jakarta_Sans({ subsets: ["latin"], variable: "--font-jakarta" })

  export const metadata: Metadata = {
    title: "Slide Optimizer",
    icons: { icon: "/branding/favicons/german.svg" },
  }

  function Providers({ children }: { children: React.ReactNode }) {
    "use client"
    const queryClient = new QueryClient()
    return (
      <SessionProvider>
        <QueryClientProvider client={queryClient}>
          {children}
        </QueryClientProvider>
      </SessionProvider>
    )
  }

  export default function RootLayout({ children }: { children: React.ReactNode }) {
    return (
      <html lang="en" className={`${inter.variable} ${jakarta.variable}`}>
        <body>
          <Providers>
            <AuthInitializer>
              <AppShell>{children}</AppShell>
            </AuthInitializer>
          </Providers>
        </body>
      </html>
    )
  }
  ```

  > **Note:** The `Providers` component must be extracted to a separate `src/app/providers.tsx` file if Next.js complains about `"use client"` inside a Server Component. If that happens, create `src/app/providers.tsx` with the `Providers` function (marked `"use client"`) and import it into `layout.tsx`.

- [ ] **Step 2: Update `frontend/src/app/page.tsx`**

  ```typescript
  import { auth } from "../../auth"
  import { redirect } from "next/navigation"

  export default async function RootPage() {
    const session = await auth()
    redirect(session ? "/dashboard" : "/login")
  }
  ```

- [ ] **Step 3: Create `frontend/src/app/login/page.tsx`**

  ```typescript
  "use client"

  import { signIn } from "next-auth/react"
  import Image from "next/image"

  export default function LoginPage() {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[var(--surface-bg)]">
        <div className="w-full max-w-sm rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-10 shadow-lg">
          <div className="mb-8 flex justify-center">
            <Image
              src="/branding/athenarun-logo-primary-rgb.svg"
              alt="AthenaRun"
              width={160}
              height={40}
              priority
            />
          </div>
          <h1 className="mb-1 text-center text-xl font-bold text-[var(--text-primary)]">
            Slide Optimizer
          </h1>
          <p className="mb-8 text-center text-sm text-[var(--text-secondary)]">
            AI-powered pitch deck analysis
          </p>
          <button
            onClick={() => signIn("google", { callbackUrl: "/dashboard" })}
            className="flex w-full items-center justify-center gap-3 rounded-lg border border-[var(--surface-border)]
                       bg-white px-4 py-3 text-sm font-medium text-gray-700 shadow-sm
                       transition hover:bg-gray-50 focus-visible:outline-none focus-visible:ring-2
                       focus-visible:ring-brand-orange"
          >
            <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
              <path d="M17.64 9.2c0-.637-.057-1.251-.164-1.84H9v3.481h4.844c-.209 1.125-.843 2.078-1.796 2.717v2.258h2.908c1.702-1.567 2.684-3.874 2.684-6.615z" fill="#4285F4"/>
              <path d="M9 18c2.43 0 4.467-.806 5.956-2.184l-2.908-2.258c-.806.54-1.837.86-3.048.86-2.344 0-4.328-1.584-5.036-3.711H.957v2.332A8.997 8.997 0 0 0 9 18z" fill="#34A853"/>
              <path d="M3.964 10.707A5.41 5.41 0 0 1 3.682 9c0-.593.102-1.17.282-1.707V4.961H.957A8.996 8.996 0 0 0 0 9c0 1.452.348 2.827.957 4.039l3.007-2.332z" fill="#FBBC05"/>
              <path d="M9 3.58c1.321 0 2.508.454 3.44 1.345l2.582-2.58C13.463.891 11.426 0 9 0A8.997 8.997 0 0 0 .957 4.96L3.964 7.293C4.672 5.163 6.656 3.58 9 3.58z" fill="#EA4335"/>
            </svg>
            Sign in with Google
          </button>
        </div>
      </div>
    )
  }
  ```

- [ ] **Step 4: Commit**

  ```bash
  git add src/app/layout.tsx src/app/page.tsx src/app/login/page.tsx
  git commit -m "feat: add login page and root redirect"
  ```

---

## Task 11: Frontend — import hooks and components

**Files:**
- Create: `frontend/src/hooks/useImport.ts`
- Create: `frontend/src/hooks/useJobPolling.ts`
- Create: `frontend/src/hooks/usePresentations.ts`
- Create: `frontend/src/components/slides/SlideUrlInput.tsx`
- Create: `frontend/src/components/slides/JobProgressBar.tsx`

- [ ] **Step 1: Create `frontend/src/hooks/useImport.ts`**

  ```typescript
  "use client"

  import { useMutation } from "@tanstack/react-query"
  import { apiFetch } from "@/lib/api"

  interface ImportResult {
    presentation_id: string
    job_id: string
    title: string
    slide_count: number
  }

  export function useImport() {
    return useMutation({
      mutationFn: (googlePresentationId: string) =>
        apiFetch<ImportResult>("/api/slides/import", {
          method: "POST",
          body: JSON.stringify({ google_presentation_id: googlePresentationId }),
        }),
    })
  }
  ```

- [ ] **Step 2: Create `frontend/src/hooks/useJobPolling.ts`**

  ```typescript
  "use client"

  import { useQuery } from "@tanstack/react-query"
  import { apiFetch } from "@/lib/api"

  interface JobStatus {
    job: {
      job_id: string
      status: string
      error?: string
    }
  }

  export function useJobPolling(jobId: string | null) {
    return useQuery({
      queryKey: ["job", jobId],
      queryFn: () => apiFetch<JobStatus>(`/api/jobs/${jobId}`),
      enabled: !!jobId,
      refetchInterval: (query) => {
        const status = query.state.data?.job?.status
        if (status === "completed" || status === "failed") return false
        return 2000
      },
    })
  }
  ```

- [ ] **Step 3: Create `frontend/src/hooks/usePresentations.ts`**

  ```typescript
  "use client"

  import { useQuery } from "@tanstack/react-query"
  import { apiFetch } from "@/lib/api"

  interface PresentationSummary {
    id: string
    google_presentation_id: string
    title: string
    slide_count: number
    created_at: string
    latest_job_status: string | null
    latest_job_id: string | null
  }

  export function usePresentations() {
    return useQuery({
      queryKey: ["presentations"],
      queryFn: () => apiFetch<PresentationSummary[]>("/api/slides"),
      staleTime: 30_000,
    })
  }
  ```

- [ ] **Step 4: Create `frontend/src/components/slides/SlideUrlInput.tsx`**

  ```typescript
  "use client"

  import { useState } from "react"

  interface Props {
    onIdChange: (googlePresentationId: string | null) => void
  }

  const SLIDES_REGEX = /\/presentation\/d\/([\w-]+)/

  export function SlideUrlInput({ onIdChange }: Props) {
    const [value, setValue] = useState("")
    const [error, setError] = useState<string | null>(null)

    function handleChange(e: React.ChangeEvent<HTMLInputElement>) {
      const input = e.target.value
      setValue(input)

      if (!input) {
        setError(null)
        onIdChange(null)
        return
      }

      const match = input.match(SLIDES_REGEX)
      if (match) {
        setError(null)
        onIdChange(match[1])
      } else {
        setError("Not a valid Google Slides URL")
        onIdChange(null)
      }
    }

    return (
      <div className="space-y-1.5">
        <label className="text-sm font-medium text-[var(--text-primary)]">
          Google Slides URL
        </label>
        <input
          type="url"
          value={value}
          onChange={handleChange}
          placeholder="https://docs.google.com/presentation/d/..."
          className="w-full rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)]
                     px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)]
                     focus:border-brand-orange focus:outline-none focus:ring-1 focus:ring-brand-orange"
        />
        {error && (
          <p className="text-xs text-red-500">{error}</p>
        )}
      </div>
    )
  }
  ```

- [ ] **Step 5: Create `frontend/src/components/slides/JobProgressBar.tsx`**

  ```typescript
  "use client"

  const WIDTH: Record<string, number> = {
    pending: 10,
    running: 60,
    completed: 100,
    failed: 100,
  }

  interface Props {
    status: "pending" | "running" | "completed" | "failed"
    errorMessage?: string
  }

  export function JobProgressBar({ status, errorMessage }: Props) {
    const width = WIDTH[status] ?? 0
    const isFailed = status === "failed"

    return (
      <div className="space-y-2">
        <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
          <span>
            {status === "pending" && "Queued..."}
            {status === "running" && "Analysing slides..."}
            {status === "completed" && "Analysis complete"}
            {status === "failed" && "Analysis failed"}
          </span>
          <span>{width}%</span>
        </div>
        <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-border)]">
          <div
            className={`h-full rounded-full transition-all duration-500 ease-out ${
              isFailed ? "bg-red-500" : "bg-brand-orange"
            }`}
            style={{ width: `${width}%` }}
          />
        </div>
        {isFailed && errorMessage && (
          <p className="text-xs text-red-500">{errorMessage}</p>
        )}
      </div>
    )
  }
  ```

- [ ] **Step 6: Commit**

  ```bash
  git add src/hooks/useImport.ts src/hooks/useJobPolling.ts src/hooks/usePresentations.ts \
          src/components/slides/SlideUrlInput.tsx src/components/slides/JobProgressBar.tsx
  git commit -m "feat: add import hooks and slide UI components"
  ```

---

## Task 12: Frontend — import page

**Files:**
- Modify: `frontend/src/app/import/page.tsx`

- [ ] **Step 1: Replace `frontend/src/app/import/page.tsx`**

  ```typescript
  "use client"

  import { useState } from "react"
  import { useRouter } from "next/navigation"
  import type { Metadata } from "next"
  import { SlideUrlInput } from "@/components/slides/SlideUrlInput"
  import { JobProgressBar } from "@/components/slides/JobProgressBar"
  import { useImport } from "@/hooks/useImport"
  import { useJobPolling } from "@/hooks/useJobPolling"

  export default function ImportPage() {
    const router = useRouter()
    const [presentationId, setPresentationId] = useState<string | null>(null)
    const [jobId, setJobId] = useState<string | null>(null)

    const importMutation = useImport()
    const { data: jobData } = useJobPolling(jobId)

    const jobStatus = jobData?.job?.status as "pending" | "running" | "completed" | "failed" | undefined

    // Redirect on completion
    if (jobStatus === "completed" && jobId) {
      router.push(`/analysis/${jobId}`)
    }

    function handleSubmit(e: React.FormEvent) {
      e.preventDefault()
      if (!presentationId) return

      importMutation.mutate(presentationId, {
        onSuccess: (data) => setJobId(data.job_id),
      })
    }

    return (
      <section className="p-8">
        <header className="mb-8">
          <h1 className="text-2xl font-bold text-[var(--text-primary)]">Import Presentation</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Paste a Google Slides URL to analyse your deck.
          </p>
        </header>

        <article className="max-w-lg rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-8">
          <form onSubmit={handleSubmit} className="space-y-6">
            <SlideUrlInput onIdChange={setPresentationId} />

            {importMutation.isError && (
              <p className="text-sm text-red-500">
                {(importMutation.error as Error)?.message ?? "Import failed"}
              </p>
            )}

            {jobId && jobStatus && (
              <JobProgressBar
                status={jobStatus}
                errorMessage={jobData?.job?.error ?? undefined}
              />
            )}

            <button
              type="submit"
              disabled={!presentationId || importMutation.isPending || !!jobId}
              className="w-full rounded-lg bg-brand-orange px-4 py-2.5 text-sm font-semibold text-white
                         transition hover:bg-brand-orange/90 disabled:cursor-not-allowed disabled:opacity-40
                         focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-orange"
            >
              {importMutation.isPending ? "Importing..." : "Analyse"}
            </button>
          </form>
        </article>
      </section>
    )
  }
  ```

- [ ] **Step 2: Commit**

  ```bash
  git add src/app/import/page.tsx
  git commit -m "feat: implement import page with URL input and job polling"
  ```

---

## Task 13: Frontend — analysis display

**Files:**
- Create: `frontend/src/components/analysis/GlobalScoreHeader.tsx`
- Create: `frontend/src/components/analysis/SuggestionCard.tsx`
- Create: `frontend/src/app/analysis/[job_id]/page.tsx`

- [ ] **Step 1: Create `frontend/src/components/analysis/GlobalScoreHeader.tsx`**

  ```typescript
  interface Props {
    globalScore: number
    globalSummary: string
    slideCount: number
  }

  function scoreColor(score: number) {
    if (score < 40) return "text-red-500"
    if (score < 70) return "text-amber-500"
    return "text-green-500"
  }

  export function GlobalScoreHeader({ globalScore, globalSummary, slideCount }: Props) {
    return (
      <div className="mb-8 rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-8">
        <div className="flex items-start gap-8">
          <div className="text-center">
            <p className={`text-6xl font-bold tabular-nums ${scoreColor(globalScore)}`}>
              {globalScore}
            </p>
            <p className="mt-1 text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">
              / 100
            </p>
          </div>
          <div className="flex-1">
            <p className="text-sm font-semibold uppercase tracking-widest text-[var(--text-muted)]">
              Overall Score
            </p>
            <p className="mt-2 text-[var(--text-primary)]">{globalSummary}</p>
            <p className="mt-2 text-sm text-[var(--text-secondary)]">{slideCount} slides analysed</p>
          </div>
        </div>
      </div>
    )
  }
  ```

- [ ] **Step 2: Create `frontend/src/components/analysis/SuggestionCard.tsx`**

  ```typescript
  const ISSUE_LABELS: Record<string, string> = {
    too_much_text: "Too much text",
    missing_header: "Missing header",
    weak_headline: "Weak headline",
    no_call_to_action: "No call to action",
    missing_narrative: "Missing narrative",
    inconsistent_structure: "Inconsistent structure",
  }

  const SEVERITY_STYLES: Record<string, string> = {
    low: "bg-gray-100 text-gray-600",
    medium: "bg-amber-100 text-amber-700",
    high: "bg-orange-100 text-[#FF6131]",
  }

  interface Issue {
    issue_type: string
    severity: string
    description: string
    suggested_fix: string
  }

  interface Props {
    issue: Issue
    slideIndex: number
  }

  export function SuggestionCard({ issue, slideIndex }: Props) {
    return (
      <div className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5
                      transition-all hover:-translate-y-0.5 hover:shadow-sm">
        <div className="mb-3 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-[var(--text-muted)]">Slide {slideIndex + 1}</span>
            <span className="font-medium text-[var(--text-primary)]">
              {ISSUE_LABELS[issue.issue_type] ?? issue.issue_type}
            </span>
          </div>
          <span className={`rounded-full px-2 py-0.5 text-xs font-semibold capitalize ${SEVERITY_STYLES[issue.severity] ?? ""}`}>
            {issue.severity}
          </span>
        </div>
        <p className="mb-3 text-sm text-[var(--text-secondary)]">{issue.description}</p>
        <div className="rounded-lg bg-[var(--surface-bg)] p-3">
          <p className="mb-1 text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">Suggested fix</p>
          <p className="text-sm text-[var(--text-primary)]">{issue.suggested_fix}</p>
        </div>
      </div>
    )
  }
  ```

- [ ] **Step 3: Create `frontend/src/app/analysis/[job_id]/page.tsx`**

  ```typescript
  "use client"

  import { use, useEffect, useState } from "react"
  import Link from "next/link"
  import { apiFetch } from "@/lib/api"
  import { GlobalScoreHeader } from "@/components/analysis/GlobalScoreHeader"
  import { SuggestionCard } from "@/components/analysis/SuggestionCard"

  interface SlideIssue {
    issue_type: string
    severity: string
    description: string
    suggested_fix: string
  }

  interface SlideResult {
    slide_index: number
    score: number
    issues: SlideIssue[]
  }

  interface FullAnalysisResponse {
    job_id: string
    status: string
    presentation_id: string
    global_score: number | null
    global_summary: string | null
    slide_results: SlideResult[]
    error: string | null
  }

  export default function AnalysisPage({ params }: { params: Promise<{ job_id: string }> }) {
    const { job_id } = use(params)
    const [data, setData] = useState<FullAnalysisResponse | null>(null)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)

    useEffect(() => {
      apiFetch<FullAnalysisResponse>(`/api/analysis/${job_id}`)
        .then(setData)
        .catch((e) => setError(e.message))
        .finally(() => setLoading(false))
    }, [job_id])

    if (loading) {
      return (
        <div className="flex h-64 items-center justify-center">
          <div className="h-6 w-6 animate-spin rounded-full border-2 border-brand-orange border-t-transparent" />
        </div>
      )
    }

    if (error || !data) {
      return (
        <section className="p-8">
          <p className="text-[var(--text-secondary)]">Analysis not found.</p>
          <Link href="/dashboard" className="mt-4 inline-block text-sm text-brand-orange hover:underline">
            ← Back to dashboard
          </Link>
        </section>
      )
    }

    if (data.status === "failed") {
      return (
        <section className="p-8">
          <div className="max-w-lg rounded-xl border border-red-200 bg-red-50 p-6">
            <p className="font-semibold text-red-700">Analysis failed</p>
            <p className="mt-1 text-sm text-red-600">{data.error ?? "Unknown error"}</p>
            <Link href="/import" className="mt-4 inline-block text-sm text-brand-orange hover:underline">
              ← Try again
            </Link>
          </div>
        </section>
      )
    }

    const allIssues = data.slide_results.flatMap((s) =>
      s.issues.map((issue) => ({ issue, slideIndex: s.slide_index }))
    )

    return (
      <section className="p-8">
        <GlobalScoreHeader
          globalScore={data.global_score ?? 0}
          globalSummary={data.global_summary ?? ""}
          slideCount={data.slide_results.length}
        />

        <h2 className="mb-4 text-lg font-semibold text-[var(--text-primary)]">
          Suggestions ({allIssues.length})
        </h2>

        {allIssues.length === 0 ? (
          <p className="text-sm text-[var(--text-secondary)]">No issues found. Great deck!</p>
        ) : (
          <div className="space-y-3">
            {allIssues.map((item, i) => (
              <SuggestionCard key={i} issue={item.issue} slideIndex={item.slideIndex} />
            ))}
          </div>
        )}
      </section>
    )
  }
  ```

- [ ] **Step 4: Commit**

  ```bash
  git add src/components/analysis src/app/analysis
  git commit -m "feat: add analysis display page with score header and suggestion cards"
  ```

---

## Task 14: Frontend — dashboard with real data

**Files:**
- Modify: `frontend/src/app/dashboard/page.tsx`

- [ ] **Step 1: Replace `frontend/src/app/dashboard/page.tsx`**

  ```typescript
  "use client"

  import Link from "next/link"
  import { usePresentations } from "@/hooks/usePresentations"

  const STATUS_STYLES: Record<string, string> = {
    completed: "bg-green-100 text-green-700",
    running: "bg-amber-100 text-amber-700",
    pending: "bg-gray-100 text-gray-500",
    failed: "bg-red-100 text-red-600",
  }

  export default function DashboardPage() {
    const { data: presentations, isLoading } = usePresentations()

    const totalSlides = presentations?.reduce((sum, p) => sum + p.slide_count, 0) ?? 0
    const completedJobs = presentations?.filter((p) => p.latest_job_status === "completed").length ?? 0

    return (
      <section className="p-8">
        <header className="mb-8">
          <h1 className="text-2xl font-bold text-[var(--text-primary)]">Dashboard</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Your imported presentations and analysis results.
          </p>
        </header>

        <article className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
          {[
            { label: "Presentations", value: presentations?.length ?? 0, hint: "imported" },
            { label: "Analyses", value: completedJobs, hint: "completed" },
            { label: "Slides", value: totalSlides, hint: "total reviewed" },
          ].map(({ label, value, hint }) => (
            <div
              key={label}
              className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-6"
            >
              <p className="text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">{label}</p>
              <p className="mt-2 text-4xl font-bold text-[var(--text-primary)]">{value}</p>
              <p className="mt-0.5 text-xs text-[var(--text-secondary)]">{hint}</p>
            </div>
          ))}
        </article>

        {isLoading && (
          <p className="text-sm text-[var(--text-secondary)]">Loading presentations...</p>
        )}

        {!isLoading && (!presentations || presentations.length === 0) && (
          <article className="rounded-xl border border-brand-orange/20 bg-brand-orange/5 p-6">
            <h2 className="font-semibold text-[var(--text-primary)]">Get started</h2>
            <p className="mt-2 text-sm text-[var(--text-secondary)]">
              Go to{" "}
              <Link href="/import" className="font-medium text-brand-orange hover:underline">
                Import
              </Link>{" "}
              to analyse your first presentation.
            </p>
          </article>
        )}

        {presentations && presentations.length > 0 && (
          <div className="space-y-3">
            {presentations.map((p) => (
              <div
                key={p.id}
                className="flex items-center justify-between rounded-xl border border-[var(--surface-border)]
                           bg-[var(--surface-card)] px-6 py-4"
              >
                <div>
                  <p className="font-medium text-[var(--text-primary)]">{p.title}</p>
                  <p className="text-xs text-[var(--text-muted)]">{p.slide_count} slides</p>
                </div>
                <div className="flex items-center gap-3">
                  {p.latest_job_status && (
                    <span className={`rounded-full px-2 py-0.5 text-xs font-semibold capitalize
                                      ${STATUS_STYLES[p.latest_job_status] ?? ""}`}>
                      {p.latest_job_status}
                    </span>
                  )}
                  {p.latest_job_status === "completed" && p.latest_job_id && (
                    <Link
                      href={`/analysis/${p.latest_job_id}`}
                      className="text-xs font-medium text-brand-orange hover:underline"
                    >
                      View analysis →
                    </Link>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    )
  }
  ```

- [ ] **Step 2: Commit**

  ```bash
  git add src/app/dashboard/page.tsx
  git commit -m "feat: dashboard shows real presentation data"
  ```

---

## Task 15: Build verification + end-to-end smoke test

- [ ] **Step 1: Run frontend build**

  ```bash
  cd /Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer/frontend
  npm run build
  ```

  Expected: `✓ Compiled successfully`. Fix any TypeScript errors before continuing.

- [ ] **Step 2: Start both servers**

  Terminal 1:
  ```bash
  cd /Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer
  python -m uvicorn backend.main:app --reload --port 8000
  ```

  Terminal 2:
  ```bash
  cd /Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer/frontend
  npm run dev
  ```

- [ ] **Step 3: Verify health**

  ```bash
  curl http://localhost:8000/health
  ```

  Expected: `{"status":"ok"}`

- [ ] **Step 4: End-to-end flow**

  1. Open `http://localhost:3000` — should redirect to `/login`
  2. Click "Sign in with Google" — complete OAuth
  3. Should land on `/dashboard` with 0 presentations
  4. Navigate to `/import`
  5. Paste a real Google Slides URL you own
  6. Click "Analyse" — progress bar should appear and animate
  7. Wait for completion (up to 90s) — should redirect to `/analysis/{job_id}`
  8. Verify `global_score` is an integer 0–100 (not 6.75)
  9. Verify at least one `SuggestionCard` is visible
  10. Navigate back to `/dashboard` — presentation should appear with "completed" badge

- [ ] **Step 5: Final commit**

  ```bash
  cd /Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer
  git add -A
  git commit -m "feat: Phase 2+3 complete — Google OAuth + import + Claude analysis + display"
  ```
