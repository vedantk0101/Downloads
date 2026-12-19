# SENTINEL — Cloud-AI Windows Desktop Assistant

SENTINEL is a modular, production-oriented Windows desktop assistant powered by **Groq API** with a real **Windows Companion** execution service, a **FastAPI** orchestrator backend, and a **React + Vite** dashboard UI (white background, black typography, orange accents, light grey panels).

> **Cloud AI Only:** SENTINEL uses Groq. It does **not** require Ollama or any local language model.
>
> **Voice Input Only:** Continuous microphone input is supported; automatic text-to-speech (TTS) and spoken replies are **permanently disabled**.

---

## Architecture

```text
SENTINEL/
├── frontend/                  # React 18 + Vite + Lucide Icons (port 5173)
│   └── src/
│       ├── components/        # Sidebar, TopBar, ConfirmationModal, MarkdownBlock
│       ├── pages/             # All 12 functional workspace sections
│       ├── services/          # API client + continuous voice input controller
│       └── styles/theme.css   # White / Black / Orange design system
├── backend/                   # FastAPI Orchestrator & Groq Gateway (port 8000)
│   ├── ai/                    # Groq client, centralized IntentEngine, prompts
│   ├── security/              # Auth, path/URL/command validation, permissions, audit, emergency stop
│   ├── services/              # SQLite storage, companion client, documents, developer tools, benchmarks
│   ├── schemas/               # Strict Pydantic schemas
│   └── routes/                # Complete REST + SSE API endpoints
├── companion/                 # Local Windows Execution Companion (127.0.0.1:8765)
│   ├── windows/               # App discovery/launch, ms-settings nav, file manager, real-time monitor, Win32 window control
│   └── automation/            # Playwright browser automation + system browser fallback
├── scripts/                   # Windows install, start, stop, build, and ZIP scripts
├── tests/                     # Automated unit & integration tests
├── .env.example
└── requirements.txt
```

---

## Quick Start (Windows)

### 1. Install Dependencies
```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

### 2. Configure Groq API
Copy `.env.example` to `.env` (done automatically by `install.ps1`) and enter your Groq API credentials:
```env
GROQ_API_KEY=your_api_key_here
GROQ_BASE_URL=https://api.groq.com/openai/v1
GROQ_MODEL=openai/gpt-oss-120b
```
You can also configure and test your Groq key inside the **Settings** page in the UI. Keys are kept strictly on the backend and never exposed to frontend code. Existing `.env` files that still use the old `QWEN_*` variable names remain readable as a migration fallback; new installations should use `GROQ_*`.

### 3. Start SENTINEL
Double-click `scripts\start_sentinel.bat` or run:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_sentinel.ps1
```
This launches:
- **Windows Companion:** `http://127.0.0.1:8765`
- **Backend API:** `http://127.0.0.1:8000` (Swagger docs at `/docs`)
- **Frontend UI:** `http://localhost:5173`

### 4. Production Build
```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_production.ps1
```
When `frontend/dist` exists, the FastAPI backend automatically serves the production React build on `http://127.0.0.1:8000`.

### 5. Stop SENTINEL
```powershell
powershell -ExecutionPolicy Bypass -File scripts\stop_sentinel.ps1
```

---

## Key Capabilities & Honest Limitations

| Capability | Status | Notes |
| --- | --- | --- |
| Groq AI Integration & Streaming | Implemented | Uses OpenAI-compatible Groq API endpoint; handles retries, timeouts, rate limits |
| Centralized NL Command Engine | Implemented | Shared by typed commands, voice input, AI Workspace, control, browser, and files |
| App Discovery & Launch | Implemented | Scans Start Menu `.lnk`, App Paths & Uninstall registry, AppX (`Get-StartApps`), execution aliases, Program Files |
| Windows Settings Navigation | Implemented | 60+ `ms-settings:` URIs across all 11 categories; explains when Windows restricts direct state changes (e.g. Bluetooth toggle) |
| File & Folder Intelligence | Implemented | Searches Desktop, Documents, Downloads, Pictures, Videos, Music, OneDrive; default associations; confirm-before-delete |
| Document Intelligence | Implemented | Pure-Python XML extraction for DOCX/XLSX/PPTX/ODT, `pypdf` for PDF, CSV/HTML/RTF/TXT; compare & search. Legacy `.doc`, DOCX→PDF, and Image→PDF require LibreOffice / Pillow / reportlab when installed |
| Browser Automation | Implemented | URL opening & Google search via default browser; tab/back/forward/read/find/click/type require `playwright` + Chromium |
| Real-Time Task Manager | Implemented | Real measured CPU/RAM/Storage/Battery/Processes via `psutil` or native Windows `kernel32` + `tasklist`. CPU temperature explicitly reported as unsupported by standard Windows APIs |
| Voice Input (No TTS) | Implemented | Continuous browser Web Speech API recognition, duplicate suppression, `"stop listening"` trigger, zero speech output |
| Developer Tools | Implemented | Discovers runtimes & editors, inspects projects, executes **allowlisted** commands only (`shell=False`) |
| Permissions & Security | Implemented | 5 granular categories, one-time sensitive confirmations, path traversal guard, command allowlist, secret-redacted audit log, Emergency Stop |

---

## Running Tests
```powershell
python -m unittest discover -s tests -v
```
Or with `pytest` if installed:
```powershell
pytest -v
```

---

## Troubleshooting
- **Companion shows Offline:** Ensure `companion.main:app` is running on `127.0.0.1:8765` and matches `storage/companion_token.txt`.
- **Groq API error:** Check `GROQ_API_KEY`, `GROQ_BASE_URL` (international vs. China region endpoint), and model availability in your Groq account.
- **Playwright actions unavailable:** Install with `pip install playwright` followed by `playwright install chromium`.
- **Voice button not working:** Use Chrome or Edge (Web Speech API support) and grant microphone permission.

## Desktop productivity additions (GitHub, clipboard, Chrome, WhatsApp)

The Windows companion now exposes additional local actions:

- **GitHub push:** uses Git for Windows plus GitHub CLI (`gh`). Install Git and GitHub CLI, run `gh auth login` once in PowerShell, and configure Git commit identity (`git config --global user.name "Your Name"` and `git config --global user.email "you@example.com"`). SENTINEL asks for confirmation before pushing. Public pushes are blocked if obvious secret files (such as `.env`, private keys, or credential files) are present. Existing remotes are pushed as configured; this feature does not silently change an existing repository's visibility.
- **Copy selected text:** select the text in the active Windows app first, then ask SENTINEL to copy it. Requires `pyautogui` and `pyperclip` (included in companion requirements).
- **Chrome new tab:** opens a new tab in installed Chrome, falling back to the system browser.
- **WhatsApp hand-off:** opens WhatsApp Web and can copy message text to the clipboard. The user must verify the contact and press Send; automatic sending and file attachment upload are not enabled in this build.
- **Live system cards:** Overview CPU/RAM telemetry refreshes every 2 seconds; Task Manager summary refreshes every 2 seconds and process list every 6 seconds.

Install/update dependencies from the project root:

```powershell
..\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Install GitHub CLI if needed:

```powershell
winget install --id GitHub.cli -e
```

Then authenticate once:

```powershell
gh auth login
```

Restart the backend and companion after updating the project. Keep `.env`, Git credentials, and tokens out of source control.


---

## Interruption-Resilient Execution Harness (Prototype)

This prototype adds the three suggested tool categories:
- **Agent execution:** LangGraph state graph (`backend/execution_harness/runner.py`) with reconcile → reserve → verify stages.
- **Tracing:** OpenTelemetry spans (`backend/execution_harness/observability.py`), exported to the local console by default.
- **Repeatable trials:** pytest plus a deterministic local event-portal simulator (`backend/execution_harness/simulator.py`).

### Run the controlled comparison
Install updated dependencies from the project root, then start the backend and call:
- `GET /api/harness/scenarios`
- `POST /api/harness/compare`

The UI comparison calls the configured Groq model once to produce a shared task plan, then replays that identical plan against the same deterministic simulated portal in both arms. It injects an accepted-then-timeout booking, stale calendar state, and a speaker availability change. The baseline blindly retries after the timeout; the harness reconciles the portal state, uses an idempotency key, syncs the calendar, and rechecks speaker availability before invitations. Metrics include completion, duplicate actions, tool calls/resource units, spend, and invitations.

**Evaluation caveat:** this is a deterministic simulator demonstration, not a claim about live venue portals or measured production Groq performance. The live UI comparison uses the same configured Groq model and one shared planner response for both arms. The policy comparison remains deterministic so retries and fault outcomes are repeatable. The current resource unit is one simulator tool operation. OpenTelemetry console output is local; configure an OTLP exporter/collector for a central trace UI.

### GitHub repository operations
SENTINEL supports GitHub push and now adds empty repository creation and repository deletion through the authenticated GitHub CLI (`gh`). Create/delete actions require the app's confirmation flow. Deletion requires the exact `OWNER/REPOSITORY` identifier. Keep GitHub CLI authenticated locally; no token is stored in the project.

### Messaging boundary
WhatsApp currently opens WhatsApp Web and prepares/copies message text. It does **not** automatically choose a contact or press Send in this prototype. This avoids sending to the wrong person; contact resolution and a second explicit send confirmation are required before adding an automated send workflow.

### Install new stack dependencies
```powershell
..\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## SynaptiX Harness — Brain and interface update

The frontend now includes a **Brain** workspace for browsing saved conversations and a chronological activity stream. The backend records API method, endpoint path, response status, and elapsed time for `/api/*` requests, while the browser records interactive control clicks. Request bodies and authorization headers are deliberately not captured. Stored activity metadata is passed through secret redaction.

The interface uses a platinum / liquid-glass visual theme and an SH → SynaptiX Harness startup reveal. Brain data is stored locally in the SQLite database under `storage/sentinel.db`. Keep the `storage/` runtime directory and `.env` local; never commit credentials or runtime token/database files.

## SynaptiX account and desktop authorization update

The frontend now includes Firebase Authentication (email/password with email verification, Google popup, Apple popup, password reset), a Brain galaxy overview, and an **Auth PC** permission disclosure page. The Firebase web configuration is a public client identifier; protect the project with Firebase Authentication provider settings, authorized domains, email-enumeration protections, and appropriate backend security rules. Enable **Email/Password**, **Google**, and **Apple** in Firebase Console. Apple sign-in additionally requires an Apple Developer Services ID, return URL, and private-key configuration in Firebase.

The account flow loads Firebase's official modular browser SDK from Google's `gstatic` CDN, so an extra npm package is not required. It needs network access to that CDN. Add the deployed app's host to Firebase Authentication → Settings → Authorized domains.

**Windows authorization boundary:** Auth PC can check whether the local companion is online and explain requested scopes. A browser cannot display or approve the genuine Windows User Account Control (UAC) dialog, grant administrator privileges, or authorize arbitrary desktop access. Elevated access must be implemented by a locally installed and appropriately signed Windows companion/installer that requests UAC through Windows itself. The UI deliberately does not fake that system prompt or silently elevate the process. Existing granular permission and confirmation controls remain the enforcement boundary.

The registration policy text is a starter disclosure based on the current app's known behavior, not a legal review. Confirm retention, deletion, subprocessors, jurisdiction, and support procedures before production launch.

**Production security note:** the Firebase sign-in gate is a frontend account experience. The existing backend still uses its local SENTINEL token / loopback development policy; it does not yet verify Firebase ID tokens. Do not expose the backend publicly based on the frontend login screen alone. Before remote production deployment, enforce Firebase ID-token verification (for example with Firebase Admin SDK and server-side credentials), enable `SENTINEL_REQUIRE_AUTH=true`, configure HTTPS/CORS, and apply least-privilege authorization to each endpoint. The Firebase web API key is intended to be public, but should still be restricted to the required APIs and authorized web origins in Google Cloud.
