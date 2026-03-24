# Google Slide Optimizer — Phase 2 + Phase 3 Design

**Date:** 2026-03-24
**Scope:** End-to-end working product — Google OAuth login → slide import → real Claude text analysis → analysis display
**Excluded from this iteration:** Vision/thumbnail analysis, batchUpdate/apply transformations, automation agent, MCP server

---

## Context

Phase 1 is complete: FastAPI backend with auth routes, slides import, background job runner, DB models (GsoUser, GsoPresentation, GsoJob, GsoAnalysisResult), and a frontend AppShell shell with placeholder pages. The `ai_analyzer.py` returns stub placeholder data. The frontend import page is a placeholder. No auth exists on the frontend.

**Next.js project root:** `frontend/` — `package.json`, `auth.ts`, `src/` all live inside `frontend/`.

**Existing `gso_analysis_results` columns (Phase 1 model):**
- `id` (str, PK), `job_id` (str, FK → gso_jobs.id), `slide_index` (int)
- `score_json` (str) — will hold serialised `SlideResult` going forward
- `suggestions_json` (str) — **intentionally left as empty string `""` this iteration**; Phase 1 `TransformationSuggestion` shape is deprecated and unused

This spec replaces the stub AI with real Claude output and adds the full frontend flow.

---

## Auth Model (applies to every route)

The backend does **not** issue its own JWTs. Every authenticated endpoint:
1. Extracts `access_token` from the `Authorization: Bearer {token}` header
2. Calls `_fetch_google_userinfo(access_token)` (already implemented in `auth.py`) to verify the token and get `google_sub`
3. Looks up `GsoUser` by `google_sub` — 401 if not found

**No route accepts `user_id` or `access_token` as a query parameter or request body field.** The bearer token is the sole auth mechanism. This applies to all existing routes (`/api/slides/import`, `/api/auth/me`) which will be updated to follow this pattern, and all new routes.

**Frontend `user_id` derivation:** After Google OAuth completes, `useAuth` hook calls `POST /api/auth/token { access_token }` — the backend upserts `GsoUser` and returns `{ id, email }`. The frontend stores `user_id = id` in Zustand (`authStore`) for display purposes only — it is never sent to the backend.

---

## Architecture

```
Google OAuth (next-auth v5)
    → user logs in → access_token stored in next-auth JWT session
    → frontend passes Authorization: Bearer {access_token} on every API call
    → POST /api/auth/token exchanges token for GsoUser.id (stored in authStore)
    → Next.js middleware.ts protects /dashboard, /import, /analysis/* routes

Import UI
    → user pastes Google Slides URL
    → frontend validates URL, extracts googlePresentationId
    → POST /api/slides/import { google_presentation_id } + Bearer header
    → backend derives user from Bearer token → creates job → returns 202 { presentation_id, job_id }
    → polls GET /api/jobs/{job_id} every 2s
    → on complete → redirect to /analysis/{job_id}
    → on failed → stay on import page, show error from job.error field

Claude Text Analysis (replaces stub in ai_analyzer.py)
    → parse all slide text from stored raw JSON
    → single claude-sonnet-4-6 tool_use call
    → tool_choice={"type": "tool", "name": "analyze_presentation_text"}
    → returns: global_score (0–100), global_summary, slide_results[]
    → stored in gso_analysis_results (one row per slide) + global fields on GsoJob

Analysis Display
    → GET /api/analysis/{job_id} + Bearer header
    → backend verifies ownership via token
    → global score + summary + per-slide suggestion cards (read-only)
```

---

## Prerequisites (manual steps before coding)

1. **Google Cloud Console** — Create OAuth 2.0 Client ID (Web application type)
   - Authorized redirect URI: `http://localhost:3000/api/auth/callback/google`
   - Copy Client ID and Client Secret

2. **`frontend/.env.local`**:
   ```
   NEXTAUTH_URL=http://localhost:3000
   NEXTAUTH_SECRET=<openssl rand -hex 32>
   GOOGLE_CLIENT_ID=<from Cloud Console>
   GOOGLE_CLIENT_SECRET=<from Cloud Console>
   NEXT_PUBLIC_API_URL=http://localhost:8000
   ```

3. **`backend/.env.local`** — `settings.py` already has `env_file=".env.local"` — do not change it. Add:
   ```
   ANTHROPIC_API_KEY=<your key>
   ```

4. **DB migration (required)** — Two new nullable columns are added to `gso_jobs` (`global_score`, `global_summary`). The backend will crash at runtime with "no such column" if the existing `gso.db` is not recreated. **Delete `gso.db` before starting the updated backend.** `init_db()` will recreate all tables on startup. No Alembic needed at this dev stage.

5. **Frontend dependencies** — Add to `frontend/package.json`:
   ```bash
   cd frontend && npm install next-auth@beta zustand @tanstack/react-query
   ```
   Required by: `auth.ts`, `authStore.ts`, `useAuth.ts`, `usePresentations.ts`, `useJobPolling.ts`, `middleware.ts`. Without these, `npm run build` will fail immediately.

---

## Phase 1 Code Fixes Required

These existing routes violate the auth model and must be updated before new routes are added:

**`backend/routes/auth.py` — `GET /api/auth/me`:** Currently accepts `access_token` as a query parameter (`access_token: str` function argument, which FastAPI binds as a query param). Update to extract the token from the `Authorization: Bearer` header via a FastAPI `Header` dependency, consistent with all other routes.

**`backend/routes/jobs.py` — `GET /api/jobs/{job_id}`:** Has no auth or ownership check. Any authenticated user can poll any job ID. Add Bearer token extraction → `_fetch_google_userinfo` → `GsoUser` lookup → verify `GsoJob.presentation.owner_id == user.id`. Return 404 if not found or not owned.

**`backend/routes/slides.py` — `POST /api/slides/import` `ImportRequest`:** Currently includes `access_token: str` and `user_id: str` fields. Replace with:
```python
class ImportRequest(BaseModel):
    google_presentation_id: str
```
Extract Bearer token from `Authorization` header for both Google Slides API calls and user lookup.

---

## Backend Changes

### `backend/db/models.py` (modify)

Add to `GsoJob`:
```python
global_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
global_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
```

### `backend/schemas/analysis.py` (replace)

```python
class SlideIssue(BaseModel):
    issue_type: str  # too_much_text | missing_header | weak_headline | no_call_to_action | missing_narrative | inconsistent_structure
    severity: str    # low | medium | high
    description: str
    suggested_fix: str

class SlideResult(BaseModel):
    slide_index: int
    score: int        # 0–100
    issues: list[SlideIssue]

class AnalysisResult(BaseModel):
    job_id: str
    presentation_id: str
    global_score: int
    global_summary: str
    slide_results: list[SlideResult]
```

`SlideResult` is used for both internal storage (`model_dump_json()` → `score_json` column) and as the wire type in the API response. No separate `Out` variant needed — the shapes are identical.

### `backend/services/ai_analyzer.py` (replace stub)

**Tool schema:**
```python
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
                                    "issue_type": {"type": "string", "enum": ["too_much_text", "missing_header", "weak_headline", "no_call_to_action", "missing_narrative", "inconsistent_structure"]},
                                    "severity": {"type": "string", "enum": ["low", "medium", "high"]},
                                    "description": {"type": "string"},
                                    "suggested_fix": {"type": "string"}
                                },
                                "required": ["issue_type", "severity", "description", "suggested_fix"]
                            }
                        }
                    },
                    "required": ["slide_index", "score", "issues"]
                }
            }
        },
        "required": ["global_score", "global_summary", "slide_results"]
    }
}
```

**Call pattern:**
```python
response = anthropic_client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=4096,
    tools=[ANALYZE_TEXT_TOOL],
    tool_choice={"type": "tool", "name": "analyze_presentation_text"},
    messages=[{"role": "user", "content": prompt}]
)
tool_block = next((b for b in response.content if b.type == "tool_use"), None)
if not tool_block:
    raise ValueError("Claude did not return a tool_use block")
data = tool_block.input  # dict — parse into AnalysisResult
```

**Prompt:** For each slide include `slide_index`, title text, body text. Slides with no text: `"(no text content)"` — Claude returns score≈50, `issues: []`.

**Errors:** No `tool_use` block or Anthropic API exception → raise → `analysis_job.py` catches and marks job `failed`.

### `backend/services/analysis_job.py` (modify)

- Write one `GsoAnalysisResult` per slide: `score_json = SlideResult(...).model_dump_json()`, `suggestions_json = ""`
- After all rows, update `GsoJob`: `global_score = result.global_score`, `global_summary = result.global_summary`, `status = "completed"`

### `backend/routes/slides.py` (modify)

**Update `POST /api/slides/import`:**

Current Phase 1 `ImportRequest` body includes `access_token` and `user_id`. Replace with:
```python
class ImportRequest(BaseModel):
    google_presentation_id: str
```

Auth: extract Bearer token from `Authorization` header → `_fetch_google_userinfo(token)` → look up `GsoUser`. Use token for `GoogleSlidesClient(token)`. 401 if user not found.

**Add `GET /api/slides`:**

Auth: same Bearer pattern.

Response schema:
```python
class PresentationSummary(BaseModel):
    id: str
    google_presentation_id: str
    title: str
    slide_count: int
    created_at: datetime
    latest_job_status: str | None  # pending | running | completed | failed | None
    latest_job_id: str | None
```

Logic: query `gso_presentations` where `owner_id = user.id` ORDER BY `created_at` DESC; for each, subquery latest `gso_jobs` row ordered by `created_at` DESC.

### `backend/routes/analysis.py` (new file)

**`GET /api/analysis/{job_id}`**

Auth: Bearer → userinfo → GsoUser.

Logic:
1. Load `GsoJob` by `job_id` → 404 if not found
2. Load `GsoPresentation` by `job.presentation_id` → verify `owner_id == user.id` → 404 (not 403) to avoid leaking existence
3. If `job.status != "completed"` → return `{ status: job.status, error: job.error }` with HTTP 200 (not 404) — allows the frontend to handle failed jobs that complete after the user navigates to the analysis URL
4. Load all `GsoAnalysisResult` rows ordered by `slide_index`
5. Deserialise each `score_json` via `SlideResult.model_validate_json(row.score_json)`
6. Return `FullAnalysisResponse`

```python
class FullAnalysisResponse(BaseModel):
    job_id: str
    status: str           # "completed" | "failed" | "running" | "pending"
    presentation_id: str
    global_score: int | None
    global_summary: str | None
    slide_results: list[SlideResult]  # empty if not completed
    error: str | None     # populated when status="failed"
```

### `backend/main.py` (modify)

```python
from backend.routes import analysis
app.include_router(analysis.router)
```

---

## Frontend Changes

### `frontend/auth.ts` (project root — `frontend/auth.ts`)

```typescript
import NextAuth from "next-auth"
import Google from "next-auth/providers/google"

export const { handlers, auth, signIn, signOut } = NextAuth({
  providers: [Google],
  callbacks: {
    jwt({ token, account }) {
      if (account) token.accessToken = account.access_token
      return token
    },
    session({ session, token }) {
      session.accessToken = token.accessToken as string
      return session
    },
  },
})
```

### `src/app/api/auth/[...nextauth]/route.ts`

```typescript
// Path from this file to frontend/auth.ts: ../../../../auth
import { handlers } from "../../../../auth"
export const { GET, POST } = handlers
```

### `src/middleware.ts`

```typescript
// Path from src/middleware.ts to frontend/auth.ts: ../auth
import { auth } from "../auth"
export default auth((req) => {
  if (!req.auth && !req.nextUrl.pathname.startsWith("/login")) {
    return Response.redirect(new URL("/login", req.url))
  }
})
export const config = {
  matcher: ["/dashboard/:path*", "/import/:path*", "/analysis/:path*"],
}
```

### `src/app/page.tsx`

```typescript
// Path from src/app/page.tsx to frontend/auth.ts: ../../auth
import { auth } from "../../auth"
import { redirect } from "next/navigation"
export default async function RootPage() {
  const session = await auth()
  redirect(session ? "/dashboard" : "/login")
}
```

### `src/lib/api.ts` (client-side only)

```typescript
import { getSession } from "next-auth/react"

export async function apiFetch<T = unknown>(path: string, options: RequestInit = {}): Promise<T> {
  const session = await getSession()
  const accessToken = (session as any)?.accessToken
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
    throw new Error(body?.detail ?? `API error ${res.status}`)
  }
  return res.json() as Promise<T>
}
```

Usage: `apiFetch("/api/analysis/abc123")` — path string only, no HTTP method prefix.

### `src/stores/authStore.ts`

```typescript
// Zustand store
interface AuthStore {
  userId: string | null
  setUserId: (id: string) => void
}
```

`userId` is used for display only (e.g., avatar). It is never sent to the backend.

### `src/hooks/useAuth.ts`

Called from `AuthInitializer` client component in `layout.tsx`:
1. Read `access_token` from `getSession()`
2. If no session or `userId` already set in store → return early (no-op)
3. `POST /api/auth/token` with body `{ access_token }` via `apiFetch`
4. Store `response.id` in `authStore.userId`

The `AuthInitializer` renders a loading state while `useAuth` is pending, preventing any child navigation or mutations until `userId` is set. This eliminates the race condition.

### `src/hooks/useImport.ts`

TanStack Query mutation:
- Caller passes only `googlePresentationId: string`
- Calls `POST /api/slides/import` with body `{ google_presentation_id: googlePresentationId }` via `apiFetch`
- Bearer token injected automatically by `apiFetch`
- Returns `{ presentation_id, job_id }`

### `src/hooks/useJobPolling.ts`

```typescript
// GET /api/jobs/{jobId}
// refetchInterval: stops when status === "completed" || status === "failed"
// Returns: { status: string, job_id: string, error?: string }
```

### `src/hooks/usePresentations.ts`

```typescript
// GET /api/slides
// Bearer injected by apiFetch
// staleTime: 30_000
// Returns: PresentationSummary[]
```

### `src/components/slides/SlideUrlInput.tsx`

Prop: `onIdChange: (googlePresentationId: string | null) => void`

Regex: `/\/presentation\/d\/([\w-]+)/` — emits `match[1]` or `null`.

Shows "Not a valid Google Slides URL" when input is non-empty and invalid.

### `src/components/slides/JobProgressBar.tsx`

Props: `status: "pending" | "running" | "completed" | "failed"`, `errorMessage?: string`

Bar width (hardcoded stages — `progress_pct` not used this iteration): pending=10%, running=60%, completed=100%, failed=100% (red).

On `failed`: red fill + `errorMessage` text below.

### `src/app/login/page.tsx`

AthenaRun branding, centered card. "Sign in with Google" → `signIn("google", { callbackUrl: "/dashboard" })`.

### `src/app/analysis/[job_id]/page.tsx` (Client Component)

Dynamic segment named `[job_id]` — consistent with all other references (`useJobPolling` returns `job_id`, import page redirects to `/analysis/${job_id}`, backend route is `/api/analysis/{job_id}`).

```typescript
// params.job_id — passed from the URL segment
const data = await apiFetch<FullAnalysisResponse>(`/api/analysis/${job_id}`)
```

- If `data.status === "failed"` → show error card: `data.error` + link to dashboard
- If `data.status !== "completed"` → show spinner (shouldn't happen but safe fallback)
- Success → `<GlobalScoreHeader>` + slide list with `<SuggestionCard>` per issue

### `src/components/analysis/GlobalScoreHeader.tsx`

Props: `globalScore: number`, `globalSummary: string`, `slideCount: number`

Score color: red < 40, amber < 70, green ≥ 70.

### `src/components/analysis/SuggestionCard.tsx`

Props: `issue: SlideIssue`, `slideIndex: number`

- Human-readable label for `issue_type` (e.g. `"too_much_text"` → `"Too much text"`)
- Severity badge: low=gray, medium=amber, high=`#FF6131`
- Description + suggested fix always visible

### Modified frontend files

**`src/app/layout.tsx`** — Wrap with `SessionProvider` + `QueryClientProvider`. Render `<AuthInitializer>` (Client Component) which calls `useAuth` and shows a loading state until `userId` is set.

**`src/app/import/page.tsx`** — Client Component:
- `SlideUrlInput` with `onIdChange` → local `googlePresentationId` state
- "Analyse" button disabled when `googlePresentationId === null`
- On submit: `useImport.mutate({ googlePresentationId })` → get `jobId`
- `useJobPolling(jobId)` → `JobProgressBar`
- `status === "completed"` → `router.push(\`/analysis/${jobId}\`)`
- `status === "failed"` → stay on page, `JobProgressBar` shows `error` field from job

**`src/app/dashboard/page.tsx`** — Client Component:
- `usePresentations()` → real counts in stat cards
- List of inline `PresentationCard` per result: title, slide count, status badge, link to `/analysis/{latest_job_id}` (only when `latest_job_status === "completed"`)

---

## Data Flow

### Auth
1. `/dashboard` → middleware redirects unauthenticated to `/login`
2. "Sign in with Google" → OAuth → `jwt` callback stores `access_token`
3. `AuthInitializer` calls `useAuth` → `POST /api/auth/token { access_token }` → stores `user.id` in `authStore`
4. All `apiFetch` calls include `Authorization: Bearer {accessToken}`

### Import
1. Paste URL → `SlideUrlInput.onIdChange` → `googlePresentationId` state
2. Click "Analyse" → `useImport.mutate({ googlePresentationId })`
3. Backend: derives user from Bearer → fetches from Google → stores → creates job → returns 202 `{ job_id }`
4. `useJobPolling(job_id)` polls → `JobProgressBar` animates
5. `completed` → redirect to `/analysis/{job_id}`; `failed` → show error on import page

### Analysis
1. Background job: parse text → Claude `tool_use` → store per-slide rows + global on job row
2. `GET /api/analysis/{job_id}` (Bearer) assembles and returns `FullAnalysisResponse`
3. Frontend renders score header + suggestion cards

---

## Error Handling

| Scenario | Backend | Frontend |
|----------|---------|----------|
| Unauthenticated route | Middleware redirect | → `/login` |
| Invalid/expired Google token | 401 | Toast: "Sign in again" |
| Presentation not in Google | 502 | Toast: "Could not fetch from Google Slides" |
| No access to presentation | 502 | Toast: "Access denied — check sharing settings" |
| Claude API error | Job `failed` | `JobProgressBar` red + error text on import page |
| Claude ignores tool | Job `failed` | same as above |
| Analysis URL for failed job | 200 `{ status: "failed", error }` | Error card with `error` text + dashboard link |
| Analysis URL — not owner | 404 (don't leak existence) | "Analysis not found" page |
| Analysis URL — not found | 404 | "Analysis not found" page |
| Empty presentation (0 slides) | 422 | Toast: "Presentation has no slides" |

---

## Verification Checklist

- [ ] Unauthenticated visit to `/dashboard` → `/login`
- [ ] Google OAuth completes → `/dashboard`
- [ ] `authStore.userId` is non-null after `AuthInitializer` resolves
- [ ] No API calls fire before `AuthInitializer` resolves (loading state blocks)
- [ ] Valid Google Slides URL → "Analyse" button enabled
- [ ] Invalid URL → inline error, button disabled
- [ ] Submit → `JobProgressBar` appears at 10%, animates to 60%
- [ ] Job completes → 100% → redirect to `/analysis/{job_id}`
- [ ] Job fails → bar red + error message displayed, no redirect
- [ ] Analysis page: `global_score` is integer 0–100 (not stub value)
- [ ] At least one text slide has ≥1 `SuggestionCard`
- [ ] Blank slide in deck does not crash the job
- [ ] Dashboard shows real presentation count (not 0)
- [ ] Bearer isolation: `GET /api/slides` returns only the authenticated user's data
- [ ] `POST /api/slides/import` no longer accepts `user_id` or `access_token` in body
- [ ] `GET /api/analysis/{job_id}` for a failed job returns 200 with `status: "failed"` and `error` field
- [ ] `npm run build` passes with no TypeScript errors
- [ ] Backend starts without error after deleting `gso.db`
- [ ] `GET /health` returns `{ status: "ok" }`
