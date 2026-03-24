# Google Slide Optimizer — Build Plan

**App**: google-slide-optimizer
**Directory**: `/Users/patrickk/Desktop/AthenaRun1/team-toolkit/google-slide-optimizer/`
**Table prefix**: `gso_`
**MCP prefix**: `gso_`
**Timeline**: 6 phases over ~6 days
**Quality dimension**: Correctness first. A batchUpdate applied to wrong element IDs destroys the user's deck. Validate every element reference before committing any transformation. Transparency (show what will change, not just scores) is non-negotiable.

---

## Architecture Overview

### Data Flow (End-to-End)

```
User authenticates via Google OAuth (next-auth v5)
    -> Access token + refresh token stored in NextAuth JWT session
    -> Token forwarded as Authorization: Bearer {access_token} to FastAPI

User pastes Google Slides URL or picks from Drive picker
    -> Frontend: POST /api/slides/import { presentation_id }
    -> Backend: GET slides.presentations.get(presentationId)
    -> Parse slides[] array -> extract shapes, text, notes, layout per slide
    -> Store raw presentation JSON in gso_presentations.raw_json (SQLite)
    -> Background job created: gso_jobs row (status: queued)
    -> Frontend receives 202 { job_id } -> begins polling GET /api/jobs/{job_id}

Analysis job runs in background thread pool:
    Pass 1 — Text analysis
        -> Extract all text content from shapes into analysis prompt
        -> Claude claude-sonnet-4-6 tool_use call: analyze_presentation_text()
        -> Returns: slide_scores[], global_score, text_issues[], structure_issues[]

    Pass 2 — Visual analysis (concurrent per slide)
        -> GET slides.presentations.pages/{pageId}/getThumbnail (width=1600)
        -> Cache thumbnail in gso_thumbnail_cache (content-addressed, 1hr TTL via Redis)
        -> Claude claude-sonnet-4-6 vision call per thumbnail (up to 8 concurrent)
        -> Returns: layout_issues[], visual_density_score, alignment_issues[]

    Merge pass
        -> Combine text + visual findings per slide
        -> Generate transformation_suggestions[] as shape-level operations
        -> Each suggestion: { slide_id, shape_id, operation, before, after, rationale }
        -> Store in gso_analysis_results as JSON blob

    Job status -> "complete"

Frontend receives complete analysis:
    -> GET /api/jobs/{job_id} returns { status: complete, result_id }
    -> GET /api/analysis/{result_id} returns full structured result
    -> Slide grid renders thumbnails with score overlays
    -> User selects suggestions to apply (checkbox list)
    -> POST /api/slides/apply { result_id, suggestion_ids[], dry_run: true }
        -> Backend: validate all shape IDs still exist in current presentation
        -> Build batchUpdate requests in batches of 5-10 ops
        -> dry_run=true: return diff preview without committing
    -> User confirms -> POST /api/slides/apply { dry_run: false }
        -> batchUpdate committed to Google Slides API
        -> New thumbnail fetched for each modified slide (after state)
        -> Before/after stored in gso_applied_transforms
```

### Processing Model

Async job queue using FastAPI background tasks + in-process thread pool. Jobs are small (5-50 slides), processing takes 15-90s depending on deck size. No external queue infrastructure needed. SQLite + in-memory job state is sufficient for single-user dev.

Migration trigger: If concurrent users exceed 5 or job processing time exceeds 120s, migrate to Celery + Redis queue.

### Key Architectural Decisions

1. **Two-pass AI analysis** — Text pass gives Claude full structural context cheaply; vision pass adds layout intelligence per slide. Merging both passes gives higher-quality suggestions than either alone.
2. **Tool use for JSON output** — `claude-sonnet-4-6` tool_use with strict Pydantic schema prevents hallucinated keys and malformed shape IDs. Never parse raw LLM text for JSON.
3. **Dry-run batchUpdate** — All transformations validated (shape ID exists, operation is legal) before the user commits. Atomic batches of 5-10 ops reduce failure blast radius.
4. **getThumbnail not iframes** — Google Slides iframes require embed permissions the user may not have. getThumbnail API returns a direct image URL (480px-1600px width), safe to display in Next.js `<img>`.
5. **Redis optional, SQLite mandatory** — Redis is used for thumbnail caching (1hr TTL). If Redis is unavailable, thumbnails are fetched fresh. SQLite stores all persistent state (no PostgreSQL required for dev).
6. **next-auth v5 token forwarding** — Access token injected into the JWT session callback. Frontend passes it as Bearer in every API call. Backend does not handle OAuth itself — it trusts the token and calls Google APIs on behalf of the user.

---

## Phase 1: Core Backend + Google OAuth + Basic Analysis Pipeline

**Goal**: A running FastAPI server that can authenticate via Google OAuth, import a Google Slides presentation, extract its structure, and return a raw analysis JSON. No frontend beyond AppShell branding setup. End-to-end data flow proven.

**Duration**: ~1.5 days

### AppShell Branding Setup (Frontend — First Task)

Before any feature work, establish the AthenaRun AppShell template. This is the mandatory first task for Phase 1 frontend.

Steps:
1. `cd google-slide-optimizer/frontend && npx create-next-app@14 . --typescript --tailwind --eslint --app --src-dir --import-alias "@/*"`
2. Copy `tailwind.config.ts` from board-assistant verbatim (AthenaRun standard tokens)
3. Add `#FF6131` brand-orange as `brand` color token in `tailwind.config.ts`
4. Copy `globals.css` from board-assistant (CSS variable definitions for all color tokens)
5. Copy `branding/german.svg` to `frontend/public/branding/favicons/german.svg`
6. Copy `branding/athenarun-logo-primary-rgb.svg` to `frontend/public/branding/`
7. Set `metadata.icons.icon = "/branding/favicons/german.svg"` in `layout.tsx`
8. Verify: `npm run build` passes, `/` loads blank page with correct tab favicon

### Backend Files (Phase 1)

```
google-slide-optimizer/
  backend/
    __init__.py                         (create — empty)
    main.py                             (create — FastAPI app, CORS, lifespan, router registration)
    config/
      __init__.py                       (create — empty)
      settings.py                       (create — pydantic-settings: GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, ANTHROPIC_API_KEY, REDIS_URL, SQLITE_PATH, DEBUG, ALLOWED_ORIGINS)
    db/
      __init__.py                       (create — empty)
      database.py                       (create — SQLAlchemy async engine pointing to gso.db, get_db dependency)
      models.py                         (create — ORM models: gso_users, gso_presentations, gso_jobs, gso_analysis_results, gso_applied_transforms, gso_thumbnail_cache)
      init_db.py                        (create — create_all on startup)
    routes/
      __init__.py                       (create — empty)
      auth.py                           (create — POST /api/auth/token {google_access_token} -> JWT; GET /api/auth/me)
      slides.py                         (create — POST /api/slides/import; GET /api/slides/{presentation_id})
      jobs.py                           (create — GET /api/jobs/{job_id})
      health.py                         (create — GET /health -> { status, db, redis })
    services/
      __init__.py                       (create — empty)
      google_slides.py                  (create — GoogleSlidesClient wrapping google-api-python-client: get_presentation(), get_thumbnail(), batch_update())
      slide_parser.py                   (create — parse raw presentation JSON -> SlideStructure dataclass: slides[], shapes[], text_runs[], notes[])
      analysis_job.py                   (create — run_analysis_job(): orchestrates Pass 1 + Pass 2 + merge; called from background task)
      ai_analyzer.py                    (create — Pass 1 text analysis via claude-sonnet-4-6 tool_use; returns TextAnalysisResult pydantic model)
      thumbnail_fetcher.py              (create — concurrent getThumbnail with tenacity retry + Redis cache layer)
    schemas/
      __init__.py                       (create — empty)
      presentation.py                   (create — Pydantic: SlideShape, SlideElement, ParsedSlide, ParsedPresentation)
      analysis.py                       (create — Pydantic: SlideScore, TextIssue, LayoutIssue, TransformationSuggestion, AnalysisResult)
      jobs.py                           (create — Pydantic: JobStatus, JobResponse)
  requirements.txt                      (create — fastapi, uvicorn[standard], anthropic, google-api-python-client, google-auth-oauthlib, google-auth-httplib2, redis, pydantic[email], pydantic-settings, sqlalchemy[asyncio], aiosqlite, python-jose[cryptography], passlib, tenacity, httpx, python-multipart)
  .env.local.example                    (create — GOOGLE_CLIENT_ID=, GOOGLE_CLIENT_SECRET=, ANTHROPIC_API_KEY=, REDIS_URL=redis://localhost:6379/0, SQLITE_PATH=./gso.db, JWT_SECRET=, DEBUG=true, ALLOWED_ORIGINS=http://localhost:3000)
  CLAUDE.md                             (create — app-specific instructions: skill loading rules, startup commands, test commands)
```

### Frontend Files (Phase 1)

```
google-slide-optimizer/
  frontend/
    (scaffolded by create-next-app)
    tailwind.config.ts                  (create/modify — AthenaRun standard tokens + brand: "#FF6131")
    src/
      app/
        layout.tsx                      (create — Inter + Plus_Jakarta_Sans fonts, german.svg favicon, metadata)
        globals.css                     (create — CSS variable token definitions, body background)
        page.tsx                        (create — temporary placeholder: centered AthenaRun logo + "Google Slide Optimizer" heading)
      components/
        layout/
          AppShell.tsx                  (create — branded sidebar nav: logo top-left, nav items, brand-orange accent)
          NavItem.tsx                   (create — active-state nav link with brand-orange highlight)
      config/
        app-shell.config.ts             (create — nav items array: { label, href, icon } for Dashboard, Import, History)
    public/
      branding/
        favicons/
          german.svg                    (copy from team-toolkit/branding/favicons/)
        athenarun-logo-primary-rgb.svg  (copy from team-toolkit/branding/)
```

### Data Flow Description

```
POST /api/slides/import { presentation_id: "1BxiMV..." }
    -> auth middleware: decode JWT -> extract google_access_token
    -> GoogleSlidesClient.get_presentation(presentation_id, access_token)
        -> GET https://slides.googleapis.com/v1/presentations/{id}
        -> Returns raw presentation JSON (slides[], pageElements[], layouts[], masters[])
    -> SlideParser.parse(raw_json)
        -> Walk slides[] -> for each slide extract shapes with bounding boxes, text runs, shape types
        -> Returns ParsedPresentation: 5-50 ParsedSlide objects each with list of SlideShape
    -> Insert gso_presentations row (user_id, presentation_id, raw_json, slide_count, title)
    -> Insert gso_jobs row (presentation_id, status=queued, created_at)
    -> Spawn BackgroundTask: run_analysis_job(job_id, parsed_presentation, access_token)
    -> Return 202 { job_id }

BackgroundTask: run_analysis_job()
    -> Update gso_jobs: status=running
    -> Pass 1: ai_analyzer.analyze_text(parsed_presentation)
        -> Build prompt: slide text content, shape counts, structure summary
        -> anthropic.messages.create(model=claude-sonnet-4-6, tools=[analyze_text_tool], tool_choice="required")
        -> tool_use response -> validate against TextAnalysisResult pydantic model
    -> Pass 2: thumbnail_fetcher.fetch_all(slides[], access_token) (8 concurrent)
        -> For each slide: check Redis cache (TTL 1hr) -> if miss: GET getThumbnail -> store in Redis
        -> Returns { slide_id: image_url }[]
        -> Pass thumbnail URLs to ai_analyzer.analyze_visuals() (concurrent vision calls)
    -> Merge: combine text + visual findings -> generate TransformationSuggestion[] per slide
    -> Insert gso_analysis_results row
    -> Update gso_jobs: status=complete, result_id

GET /api/jobs/{job_id}
    -> Query gso_jobs by id + user_id
    -> Return { job_id, status, progress_pct, result_id? }
```

### Tech Choices

| Choice | Rationale | Alternative Considered |
|--------|-----------|----------------------|
| `google-api-python-client` | Official Google library, handles OAuth token refresh, supports all Slides v1 methods | `httpx` raw calls — manual, no token refresh |
| `anthropic` SDK tool_use | Guaranteed JSON conformance via tool schema; prevents shape ID hallucination | Raw prompt JSON parsing — brittle |
| `aiosqlite` + SQLAlchemy async | No external DB process needed; all state in a single file; async-compatible | PostgreSQL — overkill for single-dev machine |
| `tenacity` for retries | Declarative retry config with exponential backoff; handles Google 429 errors | Manual retry loops — verbose |
| `python-jose` for JWT | Battle-tested JWT library; compatible with FastAPI dependency injection pattern | PyJWT — similar capability |
| BackgroundTasks (FastAPI built-in) | Zero infrastructure for job queue on dev machine | Celery — requires Redis as broker, too heavy for MVP |

### Verification (Phase 1)

- `python -m uvicorn backend.main:app --reload --port 8000` starts without error
- `GET /health` returns `{ status: ok, db: ok, redis: ok|disabled }`
- `python -c "from backend.main import app"` succeeds (import smoke test)
- `POST /api/auth/token { google_access_token: <valid token> }` returns a JWT
- `POST /api/slides/import { presentation_id: <real deck ID> }` returns `202 { job_id }`
- `GET /api/jobs/{job_id}` returns `{ status: running }` within 1s, transitions to `complete` within 90s
- After completion: `gso_analysis_results` table has 1 row with non-empty `suggestions_json`
- `npm run build` passes from `frontend/` directory
- `/` loads in browser with correct favicon (german.svg) and AthenaRun logo visible

---

## Phase 2: Frontend App Shell + Auth + Slide Import UI

**Goal**: A working Next.js frontend with Google OAuth login, a slide import form (URL or Drive picker), and a real-time job progress UI. User can log in, paste a Google Slides URL, trigger import, watch progress, and see a JSON result dump. No suggestions display yet.

**Duration**: ~1 day

### Backend Files (Phase 2)

```
google-slide-optimizer/
  backend/
    routes/
      slides.py                         (modify — add GET /api/slides to list user's imported presentations)
    services/
      google_slides.py                  (modify — add list_user_files() for Drive picker integration)
```

### Frontend Files (Phase 2)

```
google-slide-optimizer/
  frontend/
    src/
      app/
        layout.tsx                      (modify — wrap children in SessionProvider, QueryClientProvider, AppShell)
        login/
          page.tsx                      (create — Google OAuth sign-in button, AthenaRun branding, brand-orange CTA)
        dashboard/
          page.tsx                      (create — list of imported presentations with status badges)
        import/
          page.tsx                      (create — slide import form: URL input + Drive file picker button; triggers POST /api/slides/import)
          JobProgress.tsx               (create — animated progress bar polling GET /api/jobs/{job_id} every 2s; shows pass labels)
        page.tsx                        (modify — redirect to /dashboard if authenticated, /login if not)
      components/
        layout/
          AppShell.tsx                  (modify — integrate useSession(), show user avatar + signout in sidebar footer)
        slides/
          SlideUrlInput.tsx             (create — controlled input + validation for Google Slides URL; parses presentation ID from URL)
          DriveFilePicker.tsx           (create — Google Drive Picker API integration; triggers picker.open(), returns presentation_id)
          PresentationCard.tsx          (create — card with thumbnail, title, slide count, status badge, created date)
          JobProgressBar.tsx            (create — animated progress: queued -> running (Pass 1) -> running (Pass 2) -> complete)
      hooks/
        useImport.ts                    (create — mutation: POST /api/slides/import; returns job_id, triggers polling)
        useJobPolling.ts                (create — TanStack Query refetchInterval=2000 on GET /api/jobs/{job_id}; stops when status=complete|failed)
        usePresentations.ts             (create — TanStack Query: GET /api/slides list with staleTime=30s)
      lib/
        api.ts                          (create — axios/fetch wrapper: reads session JWT, injects Authorization header, base URL from env)
        slides-url.ts                   (create — parseGoogleSlidesUrl(url): extracts presentation ID, validates format)
      config/
        auth.ts                         (create — next-auth config: GoogleProvider, JWT callback injects access_token into token)
      providers/
        Providers.tsx                   (create — SessionProvider + QueryClientProvider wrapper for layout)
    next.config.ts                      (create — next-auth env, allowedOrigins, image domains: *.googleusercontent.com, *.googleapis.com)
    .env.local.example                  (create — NEXTAUTH_URL, NEXTAUTH_SECRET, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, NEXT_PUBLIC_API_URL)
```

### Data Flow Description

```
User visits / -> middleware checks session -> redirects to /login
/login: user clicks "Sign in with Google" -> next-auth GoogleProvider OAuth flow
    -> Google returns access_token + refresh_token
    -> JWT callback: token.access_token = account.access_token
    -> Session stored as encrypted cookie (next-auth default)

/import: user pastes URL "https://docs.google.com/presentation/d/1BxiMV.../edit"
    -> parseGoogleSlidesUrl() extracts "1BxiMV..."
    -> useImport().mutate({ presentation_id: "1BxiMV..." })
    -> lib/api.ts: reads session -> getSession().access_token -> Authorization: Bearer {token}
    -> POST /api/slides/import { presentation_id }
    -> Backend: verifies token, imports presentation, returns 202 { job_id: "uuid" }
    -> useJobPolling(job_id): TanStack Query polls GET /api/jobs/{job_id} every 2s
    -> JobProgressBar animates: queued (0%) -> running-pass1 (30%) -> running-pass2 (70%) -> complete (100%)
    -> On complete: router.push(/analysis/{result_id})
```

### Tech Choices

| Choice | Rationale | Alternative Considered |
|--------|-----------|----------------------|
| next-auth v5 (Auth.js) | Native Next.js 14 App Router support; JWT callback for token injection | Clerk — paid, overkill for team tool |
| TanStack Query | Declarative polling with `refetchInterval`; handles stale-while-revalidate automatically | SWR — less ergonomic for mutations + polling combo |
| Zustand | Lightweight global state for import workflow (job_id handoff between components) | Context API — prone to re-render cascades |
| framer-motion | Spring-physics progress bar animation; smooth status transitions | CSS transitions — less expressive for multi-step animation |
| Google Drive Picker API | Native file selection without requiring the user to paste URLs | URL-only — worse UX for users with many decks |

### Verification (Phase 2)

- Unauthenticated visit to `/dashboard` redirects to `/login`
- Google OAuth flow completes; user lands on `/dashboard`
- `getSession()` in browser console shows `accessToken` field populated
- Paste `https://docs.google.com/presentation/d/1ABC.../edit` into import field -> presentation ID extracted, form enabled
- Invalid URL shows inline validation error ("Not a valid Google Slides URL")
- Submit import: JobProgressBar appears, animates through Pass 1 -> Pass 2 -> Complete in under 90s
- On complete: redirect to `/analysis/{result_id}` (placeholder page showing raw JSON for now)
- Dashboard shows imported presentation card with title and slide count
- Sign-out link clears session and redirects to `/login`
- `npm run build` passes

---

## Phase 3: AI Analysis Engine + Suggestions Display

**Goal**: Full two-pass analysis working end-to-end with real Claude output. Frontend displays per-slide score grid, suggestion cards with before/after rationale, and a global deck score. User can read and understand every suggestion.

**Duration**: ~1.5 days

### Backend Files (Phase 3)

```
google-slide-optimizer/
  backend/
    services/
      ai_analyzer.py                    (modify — complete implementation: Pass 1 text tool_use schema, Pass 2 vision prompts, merge logic)
      thumbnail_fetcher.py              (modify — complete concurrent fetch: asyncio.gather with semaphore(8), Redis cache with 1hr TTL, tenacity @retry on 429)
      suggestion_merger.py              (create — merge_passes(): combine text + visual findings per slide; deduplicate overlapping issues; rank by impact_score)
    schemas/
      analysis.py                       (modify — finalize all Pydantic models: SlideScore, GlobalScore, TextIssue, VisualIssue, TransformationSuggestion, AnalysisResult)
    routes/
      analysis.py                       (create — GET /api/analysis/{result_id}; GET /api/analysis/{result_id}/slide/{slide_index})
```

#### AI Tool Schema (Pass 1 — text analysis)

```python
# In ai_analyzer.py
ANALYZE_TEXT_TOOL = {
    "name": "analyze_presentation_text",
    "description": "Analyze the text content and structure of a Google Slides presentation",
    "input_schema": {
        "type": "object",
        "properties": {
            "global_score": {"type": "integer", "minimum": 0, "maximum": 100},
            "global_summary": {"type": "string"},
            "slide_scores": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "slide_index": {"type": "integer"},
                        "score": {"type": "integer", "minimum": 0, "maximum": 100},
                        "primary_issue": {"type": "string"}
                    },
                    "required": ["slide_index", "score", "primary_issue"]
                }
            },
            "text_issues": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "slide_index": {"type": "integer"},
                        "shape_object_id": {"type": "string"},  # exact Google Slides objectId
                        "issue_type": {"type": "string", "enum": ["too_much_text", "missing_header", "weak_headline", "inconsistent_font", "no_call_to_action", "missing_narrative"]},
                        "severity": {"type": "string", "enum": ["low", "medium", "high"]},
                        "description": {"type": "string"},
                        "suggested_fix": {"type": "string"}
                    },
                    "required": ["slide_index", "shape_object_id", "issue_type", "severity", "description", "suggested_fix"]
                }
            }
        },
        "required": ["global_score", "global_summary", "slide_scores", "text_issues"]
    }
}
```

#### AI Prompt Structure (Pass 2 — vision)

```python
# In ai_analyzer.py — per-slide vision call
VISUAL_ANALYSIS_SYSTEM = """You are a presentation design expert specializing in pitch decks.
Analyze the slide thumbnail for visual layout issues. Focus on:
- Element density and white space usage
- Alignment and grid consistency
- Visual hierarchy (does the eye flow naturally?)
- Color contrast and readability
- Image/text balance

Return ONLY via the analyze_slide_visual tool. Be specific about bounding box regions."""

ANALYZE_VISUAL_TOOL = {
    "name": "analyze_slide_visual",
    "input_schema": {
        "type": "object",
        "properties": {
            "visual_density_score": {"type": "integer", "minimum": 0, "maximum": 100},
            "layout_issues": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "region": {"type": "string", "enum": ["top_left", "top_right", "center", "bottom_left", "bottom_right", "full_slide"]},
                        "issue_type": {"type": "string", "enum": ["overcrowded", "misaligned", "low_contrast", "poor_hierarchy", "dead_space", "image_text_overlap"]},
                        "severity": {"type": "string", "enum": ["low", "medium", "high"]},
                        "description": {"type": "string"}
                    },
                    "required": ["region", "issue_type", "severity", "description"]
                }
            }
        },
        "required": ["visual_density_score", "layout_issues"]
    }
}
```

### Frontend Files (Phase 3)

```
google-slide-optimizer/
  frontend/
    src/
      app/
        analysis/
          [result_id]/
            page.tsx                    (create — analysis dashboard: global score header, slide grid, suggestions panel)
            loading.tsx                 (create — skeleton loader for analysis page)
      components/
        analysis/
          GlobalScoreHeader.tsx         (create — large circular score gauge, global summary, deck title, "Apply Suggestions" CTA)
          SlideGrid.tsx                 (create — responsive thumbnail grid; each cell overlays score badge; click -> focus panel)
          SlideThumbnail.tsx            (create — img from thumbnail URL, score badge overlay, issue count badge, hover highlight)
          SuggestionPanel.tsx           (create — right-side panel: slide-level suggestions list, each card expandable)
          SuggestionCard.tsx            (create — issue type icon, severity badge, description, rationale, before/after text diff)
          ScoreGauge.tsx                (create — circular SVG gauge 0-100, animated on mount, color: red<40, amber<70, green>=70)
          IssueTypeBadge.tsx            (create — pill badge for issue_type with icon: too_much_text, weak_headline, etc.)
          PassBadge.tsx                 (create — "Text Analysis" or "Visual Analysis" label on each suggestion)
        ui/
          SeverityBadge.tsx             (create — low=gray, medium=amber, high=brand-orange pill)
      hooks/
        useAnalysis.ts                  (create — TanStack Query: GET /api/analysis/{result_id} with staleTime=Infinity)
        useSlideSelection.ts            (create — Zustand slice: selectedSlideIndex, setSelectedSlide)
```

### Tech Choices

| Choice | Rationale | Alternative Considered |
|--------|-----------|----------------------|
| `asyncio.gather` + `Semaphore(8)` | Concurrent thumbnail fetch bounded to 8 to stay under 60 req/user/min Google limit | Sequential fetch — 10x slower for 20-slide deck |
| `tool_choice="required"` | Forces Claude to always return via tool; prevents narrative text responses | Default tool_choice — Claude might answer in prose for simple decks |
| Shape `objectId` in tool schema | Captures the exact Google Slides internal ID; required for batchUpdate targeting | Slide index only — insufficient for shape-level operations |
| `staleTime=Infinity` for analysis results | Analysis result never changes after completion; polling is unnecessary | Default staleTime — triggers unnecessary refetches |
| SVG gauge for score | Pure SVG, no charting library dependency; full animation control | Recharts — adds 40KB for a single gauge |

### Verification (Phase 3)

- `GET /api/analysis/{result_id}` returns JSON with `global_score`, `slide_scores[]` (one per slide), `text_issues[]`, `layout_issues[]`, `suggestions[]`
- Every suggestion has a non-null `shape_object_id` matching an actual objectId in the stored raw presentation JSON
- `global_score` is an integer 0-100
- `/analysis/{result_id}` loads slide grid with thumbnails visible (not broken img tags)
- Clicking a slide thumbnail focuses the SuggestionPanel on that slide's suggestions
- SuggestionCard shows severity badge, description, and suggested fix text
- ScoreGauge animates from 0 to actual score on page load
- Deck with 0 text on a slide does not cause Pass 1 to crash (empty text handled gracefully)
- `python -c "from backend.services.ai_analyzer import AIAnalyzer"` imports without error

---

## Phase 4: Apply Transformations (batchUpdate) + Before/After Preview

**Goal**: User can select suggestions, preview the exact changes that will be made (dry-run), confirm, and watch before/after thumbnails update in real time. Transformations are safely committed to Google Slides via batchUpdate.

**Duration**: ~1 day

### Backend Files (Phase 4)

```
google-slide-optimizer/
  backend/
    services/
      transform_builder.py              (create — build_batch_requests(): converts TransformationSuggestion[] -> Google Slides API Request objects; validates shape IDs exist in current presentation before building)
      batch_applier.py                  (create — apply_in_batches(): splits requests into chunks of 5-10; calls slides.presentations.batchUpdate() per chunk; on chunk failure, logs and stops — does not continue remaining chunks)
    routes/
      slides.py                         (modify — add POST /api/slides/apply { result_id, suggestion_ids[], dry_run: bool })
    schemas/
      transforms.py                     (create — Pydantic: ApplyRequest, DryRunDiff, AppliedTransform, ApplyResult)
    db/
      models.py                         (modify — add gso_applied_transforms: result_id, suggestion_ids_json, dry_run, status, applied_at, before_thumbnail_urls_json, after_thumbnail_urls_json)
```

#### Transform Builder Logic

```python
# In transform_builder.py
# Supported transformation operations (mapped from suggestion issue_type):
OPERATION_MAP = {
    "too_much_text": "deleteText",          # trim body text to first N characters
    "missing_header": "insertText",          # insert header text at top of slide
    "weak_headline": "replaceAllText",       # replace headline text content
    "inconsistent_font": "updateTextStyle",  # normalize font family/size
    "no_call_to_action": "insertText",       # insert CTA text shape
    "low_contrast": "updateShapeProperties", # update fill color for contrast
    "misaligned": "updatePageElementTransform", # adjust position transform
}

# Validation before building (prevents applying to stale deck):
# 1. Re-fetch presentation from Google API
# 2. Build set of current objectIds
# 3. Assert every suggestion's shape_object_id is in current objectIds
# 4. If any missing: return 409 { error: "stale_presentation", missing_ids: [...] }
```

### Frontend Files (Phase 4)

```
google-slide-optimizer/
  frontend/
    src/
      app/
        analysis/
          [result_id]/
            page.tsx                    (modify — add SuggestionSelector, ApplyButton, DryRunModal, BeforeAfterViewer)
      components/
        apply/
          SuggestionSelector.tsx        (create — checkbox list of suggestions; groups by slide; select all / deselect all per slide; shows count badge)
          ApplyButton.tsx               (create — "Preview Changes" -> triggers dry-run; "Apply to Slides" -> commits; loading state with spinner)
          DryRunModal.tsx               (create — modal: list of changes that will be applied, exact text diffs, shape targets; Confirm/Cancel)
          BeforeAfterViewer.tsx         (create — side-by-side or toggle slider of before/after thumbnails per modified slide)
          ApplyProgressBar.tsx          (create — shows batch progress: "Applying 3 of 7 changes...")
          StalePresentationError.tsx    (create — error state when shape IDs no longer match: "Presentation was edited. Re-import to re-analyze.")
      hooks/
        useApply.ts                     (create — mutation: POST /api/slides/apply; handles dry_run flow then commit flow)
        useSuggestionSelection.ts       (create — Zustand slice: selectedSuggestionIds Set, toggleSuggestion, selectAll, deselectAll)
```

### Data Flow Description

```
User checks boxes on SuggestionCard components -> selectedSuggestionIds Zustand set updates

User clicks "Preview Changes":
    -> useApply.mutate({ result_id, suggestion_ids: [...], dry_run: true })
    -> POST /api/slides/apply { dry_run: true }
        -> Backend: fetch current presentation from Google API
        -> Validate all shape_object_ids still exist -> 409 if stale
        -> transform_builder.build_batch_requests(suggestions) -> RequestList
        -> Return DryRunDiff: { changes: [{ slide_index, shape_id, operation, before_text, after_text }], affected_slides: [1, 3, 5] }
    -> DryRunModal opens with diff list

User clicks "Confirm & Apply":
    -> useApply.mutate({ dry_run: false })
    -> POST /api/slides/apply { dry_run: false }
        -> batch_applier.apply_in_batches(requests, chunk_size=8)
        -> Per chunk: slides.presentations.batchUpdate({ requests: chunk })
        -> After all chunks: fetch new thumbnails for affected slides
        -> Store gso_applied_transforms row
        -> Return ApplyResult: { applied_count, failed_count, after_thumbnail_urls }
    -> BeforeAfterViewer renders before (cached) vs after (new) thumbnails
    -> Success toast: "7 changes applied to your deck"
```

### Tech Choices

| Choice | Rationale | Alternative Considered |
|--------|-----------|----------------------|
| Chunk size 8 for batchUpdate | Stays within Google's recommended batch size; single chunk failure doesn't cascade | Single large batchUpdate — atomic but one bad request fails entire deck |
| Pre-validation of shape IDs | Decks may be edited between analysis and apply; stale IDs cause cryptic Google API errors | Trust stored IDs — leads to silent failures or confusing errors |
| 409 for stale presentation | Semantic: conflict between stored state and current server state | 422 — less precise; 409 matches HTTP semantics for resource conflicts |
| DryRunModal pattern | User sees exactly what will change before committing; critical for trust in an AI tool that edits their deck | Apply directly — removes safety net; unrecoverable without manual undo |
| `@dnd-kit` for suggestion reordering | Accessible drag-and-drop for prioritizing which suggestions to apply | react-beautiful-dnd — deprecated |

### Verification (Phase 4)

- `POST /api/slides/apply { dry_run: true }` returns `DryRunDiff` with `changes[]` list, no Google Slides write occurs
- `POST /api/slides/apply { dry_run: false }` writes to Google Slides; open the deck in browser to confirm changes visible
- Applying to a presentation where one shape was manually deleted returns `409 { error: stale_presentation }`
- BeforeAfterViewer shows two distinct thumbnails (before != after) for each modified slide
- Selecting 0 suggestions and clicking Apply shows validation error ("Select at least one suggestion")
- Batch failure on chunk 2 of 5 does not apply chunks 3-5 (verified by checking slide in Google Slides)
- `gso_applied_transforms` has a row with `applied_at` timestamp and correct `suggestion_ids_json`
- `npm run build` passes

---

## Phase 5: Automation Agent Layer

**Goal**: An autonomous analysis agent that can be triggered to schedule recurring analysis of a deck, batch-analyze multiple presentations, and proactively surface regressions (score drops after edits).

**Duration**: ~1 day

### Agent Planning Template

```
AGENT NAME: GSO Overseer

ROLE: Autonomous slide deck quality monitor and batch analysis coordinator.
      Proactively detects score regressions, orchestrates multi-deck comparison,
      and manages scheduled re-analysis without user intervention.

SOUL (personality):
  - Precise: never suggests a change it cannot explain
  - Conservative: will not auto-apply; always surfaces for human review
  - Efficient: batches API calls, respects rate limits, never hammers Google API

TOOLS:
  1. analyze_presentation(presentation_id, access_token)
     -> Triggers full two-pass analysis; returns result_id
     -> Used for: manual trigger, scheduled re-analysis

  2. get_score_delta(presentation_id)
     -> Compares latest analysis score to previous analysis score
     -> Returns { score_delta, new_issues[], resolved_issues[] }
     -> Used for: regression detection after deck edits

  3. list_tracked_presentations(user_id)
     -> Returns all presentations enrolled in scheduled monitoring
     -> Used for: batch scheduling decisions

  4. schedule_analysis(presentation_id, cron_expression)
     -> Enrolls presentation in recurring analysis (e.g., "0 9 * * 1" = Monday 9am)
     -> Stores in gso_scheduled_jobs table
     -> Used for: recurring monitoring setup

  5. compare_versions(presentation_id, result_id_a, result_id_b)
     -> Diff two analysis results: new issues, resolved issues, score change
     -> Used for: before/after tracking after applying suggestions

  6. batch_analyze(presentation_ids[])
     -> Sequential analysis with 2s delay between presentations (rate limit guard)
     -> Returns batch_summary: { analyzed, failed, average_score }

  7. notify_regression(user_id, presentation_id, score_delta)
     -> Creates a regression alert in gso_alerts table
     -> Frontend surfaces as notification badge

MEMORY:
  - Short-term: current batch job state (presentation IDs remaining, scores so far)
  - Long-term: gso_agent_memory table: { user_id, fact_type, value, created_at }
    fact_type values: "tracked_presentation", "last_score", "user_preference_auto_schedule"
  - Recall pattern: at session start, load all tracked_presentation facts for user

INTERACTION MODE: Autonomous background agent. No chat interface.
  - Triggered by: POST /api/agent/trigger { action, params }
  - Surfaces results via: gso_alerts table + GET /api/agent/alerts
  - User sees results in AlertsBell component (not a chat)

SUB-AGENTS: None (single-agent architecture is sufficient; batch_analyze is sequential)

BRAIN FILES:
  backend/agents/gso_overseer/
    SOUL.md                             (agent personality, boundaries, refusal patterns)
    IDENTITY.md                         (role description for system prompt injection)

RATE LIMIT GUARD:
  - Max 50 Google API calls per analysis job (getThumbnail counted)
  - Inter-deck delay: 2s between presentations in batch_analyze
  - If 429 received: exponential backoff via tenacity, max 3 retries, then mark job failed

COST GUARD:
  - Each full analysis: ~$0.04 (Pass 1: ~3K tokens; Pass 2: ~1K tokens * N slides vision)
  - Batch of 10 decks: ~$0.40 — acceptable, log to gso_cost_log
  - Auto-abort if single batch exceeds $2.00 estimated cost
```

### Backend Files (Phase 5)

```
google-slide-optimizer/
  backend/
    agents/
      gso_overseer/
        __init__.py                     (create — empty)
        overseer.py                     (create — anthropic tool_use agent loop: 7 tool definitions, system prompt from SOUL.md + IDENTITY.md)
        overseer_tools.py               (create — 7 tool implementations calling existing services)
        model_config.py                 (create — claude-sonnet-4-6 client factory)
        deps.py                         (create — dependencies dataclass: db session, user_id, access_token)
      brain/
        SOUL.md                         (create — personality, refusal patterns, rate limit awareness)
        IDENTITY.md                     (create — role description: "GSO Overseer monitors slide deck quality...")
    routes/
      agent.py                          (create — POST /api/agent/trigger { action, params }; GET /api/agent/alerts; DELETE /api/agent/alerts/{id})
    db/
      models.py                         (modify — add gso_scheduled_jobs, gso_agent_memory, gso_alerts, gso_cost_log)
    main.py                             (modify — register agent router)
    services/
      cost_tracker.py                   (create — log_cost(user_id, operation, input_tokens, output_tokens); estimate_cost(model, tokens))
      scheduler.py                      (create — simple cron scheduler using apscheduler: APScheduler BackgroundScheduler; loads active gso_scheduled_jobs on startup)
  requirements.txt                      (modify — add APScheduler)
```

### Frontend Files (Phase 5)

```
google-slide-optimizer/
  frontend/
    src/
      components/
        layout/
          AppShell.tsx                  (modify — add AlertsBell to sidebar header: badge count from GET /api/agent/alerts)
        agent/
          AlertsBell.tsx                (create — bell icon with badge count; dropdown list of regression alerts with score delta)
          AlertCard.tsx                 (create — alert: presentation title, score delta (red for drop), "Re-analyze" CTA)
          ScheduleModal.tsx             (create — cron picker: daily/weekly/custom; calls POST /api/agent/trigger { action: schedule_analysis })
          BatchAnalyzeButton.tsx        (create — triggers POST /api/agent/trigger { action: batch_analyze }; shows progress)
      hooks/
        useAlerts.ts                    (create — TanStack Query: GET /api/agent/alerts with refetchInterval=60000)
        useAgentTrigger.ts              (create — mutation: POST /api/agent/trigger; returns job status)
      app/
        dashboard/
          page.tsx                      (modify — add "Schedule Monitoring" button on each PresentationCard; BatchAnalyzeButton in page header)
```

### Verification (Phase 5)

- `POST /api/agent/trigger { action: "analyze_presentation", params: { presentation_id } }` triggers analysis and returns `{ job_id }`
- `POST /api/agent/trigger { action: "batch_analyze", params: { presentation_ids: [id1, id2, id3] } }` analyzes all 3 sequentially with 2s delay; `gso_analysis_results` has 3 new rows
- `POST /api/agent/trigger { action: "schedule_analysis", params: { presentation_id, cron: "0 9 * * 1" } }` inserts row in `gso_scheduled_jobs`; APScheduler picks it up on next tick
- `GET /api/agent/alerts` returns alerts array; after a score drops by >10 points a new alert appears
- AlertsBell in sidebar shows non-zero badge count when alerts exist; clicking shows AlertCard list
- `gso_cost_log` has a row per AI call with `cost_eur` populated
- Agent does not auto-apply any batchUpdate (verify by inspecting `gso_applied_transforms` — only user-triggered rows)

---

## Phase 6: MCP Server — Cross-App Composability

**Goal**: Expose the Google Slide Optimizer REST API as MCP tools for consumption by other AthenaRun apps, Claude agents, and external MCP clients.

**Duration**: ~0.5 days

### Dependencies

Phase 5 complete (full API surface including agent endpoints).

### MCP Server Specification

**App Prefix**: `gso_`

#### Endpoints to Expose

| Endpoint | Tool Name | Include? | Notes |
|----------|-----------|----------|-------|
| `GET /api/slides` | `gso_presentations_list` | Yes | List imported presentations, filterable by status |
| `GET /api/slides/{presentation_id}` | `gso_presentations_get` | Yes | Full presentation detail + slide count |
| `GET /api/analysis/{result_id}` | `gso_analysis_get` | Yes | Full analysis: scores, suggestions, issues |
| `GET /api/analysis/{result_id}/slide/{index}` | `gso_analysis_slide_get` | Yes | Single-slide analysis detail |
| `GET /api/jobs/{job_id}` | `gso_jobs_get` | Yes | Job status + progress |
| `GET /api/agent/alerts` | `gso_alerts_list` | Yes | Regression alerts for all tracked decks |
| `DELETE /api/agent/alerts/{id}` | `gso_alerts_dismiss` | Yes | Dismiss a specific alert |
| `POST /api/agent/trigger` | `gso_agent_trigger` | Yes | Trigger agent actions (analyze, schedule, batch) |
| `POST /api/slides/apply` | `gso_slides_apply` | Yes | Apply suggestions; dry_run param required to be explicit |

#### Endpoints Excluded (with reason)

| Endpoint | Reason |
|----------|--------|
| `POST /api/slides/import` | SKIP — requires Google OAuth token in context; MCP client cannot supply user-scoped tokens safely |
| `POST /api/auth/token` | SKIP — auth endpoint (security — never expose via MCP) |
| `GET /health` | SKIP — infrastructure only |

**Auth**: `GSO_MCP_API_KEY` env var forwarded as `Authorization: Bearer {key}`.
**Transport**: stdio (local dev) + SSE (optional deployed).
**Estimated Tool Count**: 9

### Backend Files (Phase 6)

```
google-slide-optimizer/
  backend/
    mcp_server.py                       (create — FastMCP server: 9 tools, HTTP proxy via httpx, _call_api() with auth forwarding)
    mcp_config.py                       (create — APP_PREFIX="gso_", BASE_URL="http://localhost:8000", DEFAULT_TIMEOUT=30.0, TRIGGER_TIMEOUT=120.0)
```

#### MCP Server Pattern (matches board-assistant)

```python
# backend/mcp_server.py
from mcp.server.fastmcp import FastMCP
from backend.mcp_config import APP_PREFIX, BASE_URL, DEFAULT_TIMEOUT, TRIGGER_TIMEOUT

app = FastMCP("Google Slide Optimizer API")

async def _call_api(method, path, params=None, json_body=None, timeout=DEFAULT_TIMEOUT) -> str:
    """Proxy HTTP call with auth forwarding and error envelope."""
    ...

@app.tool()
async def gso_presentations_list(status: str | None = None, limit: int = 20) -> str:
    """List all imported Google Slides presentations for the authenticated user."""
    return await _call_api("GET", "/api/slides", params={"status": status, "limit": limit})

@app.tool()
async def gso_analysis_get(result_id: str) -> str:
    """Get the full analysis result including global score, per-slide scores, and all suggestions."""
    return await _call_api("GET", f"/api/analysis/{result_id}")

@app.tool()
async def gso_agent_trigger(action: str, params: dict) -> str:
    """Trigger an agent action: analyze_presentation, batch_analyze, schedule_analysis, compare_versions."""
    return await _call_api("POST", "/api/agent/trigger", json_body={"action": action, "params": params}, timeout=TRIGGER_TIMEOUT)

@app.tool()
async def gso_slides_apply(result_id: str, suggestion_ids: list[str], dry_run: bool = True) -> str:
    """Apply selected suggestions to a Google Slides deck. Always call with dry_run=True first to preview changes."""
    return await _call_api("POST", "/api/slides/apply", json_body={"result_id": result_id, "suggestion_ids": suggestion_ids, "dry_run": dry_run})

# ... remaining 5 tools follow same pattern
```

### Verification (Phase 6)

- `python -c "from backend.mcp_server import app"` succeeds with no import errors
- `python backend/mcp_server.py stdio` starts and waits (no crash)
- Tool count is 9 — verified by listing tools from MCP client
- All tool names start with `gso_`
- `gso_slides_apply` docstring explicitly warns to call with `dry_run=True` first
- `POST /api/slides/import` is NOT exposed (security boundary maintained)
- `_call_api()` returns JSON error envelope `{ "error": "HTTP 401", "detail": "..." }` when API key is missing
- `httpx` and `mcp[cli]` present in `requirements.txt`

---

## Intent Surfaces

### Who Uses This App

**Primary: Startup Founder / Pitch Deck Author**
- Context: Preparing for investor meetings, iterating on a 15-25 slide pitch deck weekly
- Needs: Fast quality signal ("is this deck ready?"), specific actionable fixes, not generic advice
- Interaction pattern: Import deck -> scan scores -> read top 3 suggestions -> apply 1-2 -> check before/after -> done in 20 minutes
- Key surface: SlideGrid with score overlays (instant visual quality map); SuggestionCard with specific text edits
- Critical trust factor: Before/after preview before any changes are committed. If they can't see what will change, they won't trust the tool.

**Secondary: Startup Advisor / Pitch Coach**
- Context: Reviews 5-10 decks per week from portfolio companies; wants to compare decks across founders
- Needs: Batch analysis across multiple decks, global score ranking, shareable analysis report
- Interaction pattern: Batch analyze 5 decks -> compare global scores -> focus on lowest-scoring deck -> export suggestions as reference for coaching call
- Key surface: Dashboard with score comparison across presentations; BatchAnalyzeButton; AlertsBell for regression detection
- Critical trust factor: Confidence that AI suggestions align with investor-readiness standards (not just visual polish)

**Tertiary: AthenaRun Internal (MCP consumer)**
- Context: Other AthenaRun apps (e.g., board-assistant) want to check if a presentation referenced in a board document meets quality standards
- Needs: `gso_analysis_get`, `gso_presentations_list` via MCP tools; no UI needed
- Interaction pattern: Agent calls `gso_agent_trigger { action: analyze_presentation }`, waits for result, calls `gso_analysis_get`
- Key surface: MCP server (Phase 6); `gso_agent_trigger` is the primary entry point

### Per-Persona UI Defaults

```
Startup Founder:
  defaultSurface: "analysis_view"
  primaryActions: [import_deck, apply_suggestions]
  defaultView: slide_grid_with_scores
  hiddenByDefault: [batch_analyze, schedule_monitoring, alerts_bell]
  trustSignals: [before_after_viewer, dry_run_modal, shape_level_attribution]

Pitch Coach:
  defaultSurface: "dashboard_comparison"
  primaryActions: [batch_analyze, export_report]
  defaultView: presentation_list_sorted_by_score ASC
  hiddenByDefault: []
  trustSignals: [score_history_chart, regression_alerts, multi_deck_comparison]
```

### Role Detection

Onboarding modal after first login: "How will you use this tool?" with two options:
- "Improving my own deck" -> Founder surface
- "Reviewing others' decks" -> Coach surface

Escape hatch: Settings page -> "Switch view mode" button.

---

## File Tree Summary

```
google-slide-optimizer/
  backend/
    __init__.py
    main.py
    mcp_server.py
    mcp_config.py
    config/
      __init__.py
      settings.py
    db/
      __init__.py
      database.py
      models.py
      init_db.py
    routes/
      __init__.py
      auth.py
      slides.py
      jobs.py
      analysis.py
      agent.py
      health.py
    services/
      __init__.py
      google_slides.py
      slide_parser.py
      analysis_job.py
      ai_analyzer.py
      thumbnail_fetcher.py
      suggestion_merger.py
      transform_builder.py
      batch_applier.py
      cost_tracker.py
      scheduler.py
    schemas/
      __init__.py
      presentation.py
      analysis.py
      jobs.py
      transforms.py
    agents/
      gso_overseer/
        __init__.py
        overseer.py
        overseer_tools.py
        model_config.py
        deps.py
      brain/
        SOUL.md
        IDENTITY.md
  frontend/
    src/
      app/
        layout.tsx
        globals.css
        page.tsx
        login/page.tsx
        dashboard/page.tsx
        import/
          page.tsx
          JobProgress.tsx
        analysis/
          [result_id]/
            page.tsx
            loading.tsx
      components/
        layout/
          AppShell.tsx
          NavItem.tsx
        slides/
          SlideUrlInput.tsx
          DriveFilePicker.tsx
          PresentationCard.tsx
          JobProgressBar.tsx
        analysis/
          GlobalScoreHeader.tsx
          SlideGrid.tsx
          SlideThumbnail.tsx
          SuggestionPanel.tsx
          SuggestionCard.tsx
          ScoreGauge.tsx
          IssueTypeBadge.tsx
          PassBadge.tsx
        apply/
          SuggestionSelector.tsx
          ApplyButton.tsx
          DryRunModal.tsx
          BeforeAfterViewer.tsx
          ApplyProgressBar.tsx
          StalePresentationError.tsx
        agent/
          AlertsBell.tsx
          AlertCard.tsx
          ScheduleModal.tsx
          BatchAnalyzeButton.tsx
        ui/
          SeverityBadge.tsx
      config/
        app-shell.config.ts
        auth.ts
      hooks/
        useImport.ts
        useJobPolling.ts
        usePresentations.ts
        useAnalysis.ts
        useSlideSelection.ts
        useApply.ts
        useSuggestionSelection.ts
        useAlerts.ts
        useAgentTrigger.ts
      lib/
        api.ts
        slides-url.ts
      providers/
        Providers.tsx
    public/
      branding/
        favicons/german.svg
        athenarun-logo-primary-rgb.svg
    tailwind.config.ts
    next.config.ts
    .env.local.example
  requirements.txt
  .env.local.example
  CLAUDE.md
  BUILD_PLAN.md
```

---

## Cost Summary

| Phase | Backend Calls (approx) | Frontend Calls (approx) | AI Cost (testing) |
|-------|----------------------|------------------------|------------------|
| P1: Core Pipeline + Auth | ~20 implementer, ~5 reviewer | ~8 implementer | ~$0.05 |
| P2: Frontend Shell + Auth + Import | ~5 implementer | ~18 implementer, ~5 reviewer | ~$0.00 |
| P3: AI Engine + Suggestions Display | ~18 implementer, ~6 reviewer | ~14 implementer, ~4 reviewer | ~$0.20 |
| P4: Apply Transforms + Before/After | ~14 implementer, ~5 reviewer | ~10 implementer, ~3 reviewer | ~$0.05 |
| P5: Automation Agent | ~16 implementer, ~5 reviewer | ~8 implementer, ~2 reviewer | ~$0.10 |
| P6: MCP Server | ~5 implementer, ~2 reviewer | — | ~$0.00 |
| **Total** | **~96** | **~72** | **~$0.40** |

### Per-Analysis Operating Cost

| Operation | Model | Tokens (est.) | Cost |
|-----------|-------|---------------|------|
| Pass 1 — text analysis (20 slides) | claude-sonnet-4-6 | 4K in / 1K out | ~$0.018 |
| Pass 2 — visual analysis (20 slides × 8 concurrent) | claude-sonnet-4-6 vision | 2K in / 500 out × 20 | ~$0.15 |
| Merge + suggestion generation | (included in Pass 1 tool_use response) | — | — |
| **Total per 20-slide deck** | — | — | **~$0.17** |

---

## Plan Quality Self-Check

| # | Criterion | Status | Notes |
|---|-----------|--------|-------|
| 1 | Explicit file ownership per phase | PASS | Every phase lists exact paths with create/modify annotation |
| 2 | Separate Backend and Frontend sections | PASS | All feature phases have separate Backend / Frontend sections |
| 3 | Verification criteria (specific, functional) | PASS | Every phase has concrete checks; no vague "it works" |
| 4 | Tech decisions with justification | PASS | Tech Choices table with alternatives considered per phase |
| 5 | Data flow description (Phase 1 mandatory) | PASS | Full end-to-end flow in Architecture Overview + Phase 1 + Phase 4 |
| 6 | Agent Planning Template (Automation phase) | PASS | Full template in Phase 5: tools, memory, brain, interaction mode, cost guard |
| 7 | MCP Server plan | PASS | Phase 6 with endpoint-to-tool mapping, excluded endpoints with reasons |
| 8 | Intent Surfaces | PASS | 3 personas with per-persona defaults, role detection, and escape hatch |
| 9 | AppShell branding setup (Phase 1 first task) | PASS | 8-step AppShell setup as explicit first task in Phase 1 |
| 10 | Build verification in every phase | PASS | `npm run build` + import smoke test in every phase |

### Scope Discipline Audit (Gate 1)

- Phase 1 is minimal end-to-end: import deck -> run analysis -> store result. No frontend display of suggestions. Passes the "can it be done in 1.5 days?" test.
- Frontend suggestions display deferred to Phase 3. batchUpdate deferred to Phase 4. Agent scheduling deferred to Phase 5. Correctly sequenced.
- No scope creep: RAG explicitly excluded (tool_use + structured extraction is sufficient). Real-time collaboration explicitly excluded. WebSocket streaming explicitly excluded (polling is sufficient for 15-90s jobs).

### Stack Independence Audit (Gate 2)

- Architecture describes capabilities (two-pass analysis, shape-level transformations, dry-run safety, job queue).
- Stack decisions appear in per-phase Tech Choices tables. Could swap SQLite for PostgreSQL, Redis for in-memory dict, or claude-sonnet-4-6 for GPT-4o without changing the architecture.

### Cost Awareness Audit (Gate 3)

- Per-call costs documented for every AI operation.
- Total per-analysis cost: ~$0.17 for a 20-slide deck.
- Agent batch of 10 decks: ~$1.70. Within acceptable range.
- Auto-abort threshold documented in Phase 5 agent spec ($2.00 per batch).
- No single operation exceeds $0.20 per call.

---

**End of Google Slide Optimizer Build Plan.**
