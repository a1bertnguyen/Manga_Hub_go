# MangaHub

Multi-protocol manga tracking and live community terminal application built in Go (`rivo/tview`, Gin, SQLite, gRPC, TCP, UDP, and WebSocket) for **IT096IIU — Net-Centric Programming** (Student Specification v3.0).

MangaHub runs as **three independent Go programs** (`cmd/catalog`, `cmd/backend`, and `cmd/tui`) communicating across **five network protocols** without hosting manga page images.

| Member | Student ID | Primary Subsystem Ownership |
| --- | --- | --- |
| **NGUYEN MINH QUAN** | `ITCSIU24088` | gRPC Catalog Service & UDP Alerts |
| **NGUYEN QUANG MINH** | `ITITWE23049` | Backend Gateway, Auth & Real-Time Hubs |
| **NGUYEN NHUT HUY** | `ITITIU24023` | Terminal UI Client & Acceptance Testing |

---

## Architecture

### 3 Independent Programs & 5 Protocols

![MangaHub Architecture — 3 Independent Programs & 5 Protocols](mangahub-main/MangaHub-main/docs/images/architecture-diagram.png)

| Protocol & Port | Direction | Purpose |
| --- | --- | --- |
| **HTTP REST** (`:8080`) | TUI ↔ Backend | Account auth (HS256 JWT + bcrypt), catalog search, library CRUD, and protected admin chapter release (`X-Admin-Key`) |
| **TCP** (`:9090`, `\n`-JSON) | Backend → TUI | Live same-user reading progress sync across sessions (excludes originating `X-Session-ID`) |
| **UDP** (`:9091`, Datagrams) | Backend ↔ TUI | Best-effort new-chapter release alerts broadcast to subscribed TUI sessions |
| **WebSocket** (`:8080/ws`) | TUI ↔ Backend | Authenticated, room-isolated live discussion (16 KiB frame limit) with 50-message SQLite replay on join |
| **gRPC** (`:9092`, Protobuf) | Backend ↔ Catalog | Independent catalog service (`SearchManga`, `GetManga`, `UpdateChapters`) with 2s–3s deadlines (`Outage → HTTP 503`) |

<details>
<summary>Mermaid Architecture Diagram (text fallback)</summary>

```mermaid
flowchart LR
    subgraph TUI["1. TUI (cmd/tui)"]
        direction TB
        S1["TUI Session A1 & A2<br/>Same user · Live TCP sync<br/>F1-F5 / F10 · rivo/tview"]
        S2["TUI Session B (Other User)<br/>Isolated library & chat room"]
        BG["Background Workers<br/>HTTP client (5s) · TCP/UDP/WS goroutines<br/>Mutex + QueueUpdateDraw<br/>.tui_session.json (JWT cache)"]
    end

    subgraph BACKEND["2. Backend (cmd/backend)"]
        direction TB
        GIN["Gin Gateway & Hubs<br/>HS256 JWT + bcrypt (14)<br/>Admin X-Admin-Key gate<br/>TCP Hub (X-Session-ID) · UDP Hub · WS Room Hub (16 KiB)<br/>Atomic UPDATE RETURNING"]
        DB1[("SQLite: mangahub.db<br/>users · user_progress (+ version) · chat_messages")]
        GIN --- DB1
    end

    subgraph CATALOG["3. Catalog (cmd/catalog)"]
        direction TB
        GRPC["gRPC Service<br/>SearchManga() · GetManga() · UpdateChapters()<br/>proto/manga.proto · Outage -> HTTP 503"]
        DB2[("SQLite: catalog.db<br/>manga table · 54 seeded titles · 26 genres")]
        GRPC --- DB2
    end

    TUI <-->|"HTTP REST (:8080)<br/>Login · Search · Library · Release"| BACKEND
    TUI <-->|"TCP (:9090 · \n-JSON)<br/>Same-user live progress sync"| BACKEND
    TUI <-.->|"UDP (:9091 · Datagrams)<br/>New-chapter alerts (subscribed)"| BACKEND
    TUI <-->|"WebSocket (:8080/ws)<br/>Isolated chat rooms + 50 replay"| BACKEND
    BACKEND <-->|"gRPC (:9092 · 2s-3s deadlines)<br/>Search · Details · Validate · Release"| CATALOG
```

</details>

---

## How to Run

### Prerequisites

- **Go 1.25.1** or later (`go version`)
- No external database or Redis service is required — SQLite is embedded (`modernc.org/sqlite`) and the catalog auto-seeds **54 manga titles across 26 genres** on first start.

### 1. Enter the Go module directory

From the repository root:

```powershell
# PowerShell (Windows)
Set-Location .\mangahub-main\MangaHub-main
```

```bash
# Bash (macOS / Linux)
cd mangahub-main/MangaHub-main
```

### 2. Configure local environment (optional)

All three programs automatically load `.env.local` from the Go module directory (`mangahub-main/MangaHub-main`). Existing shell environment variables take priority over `.env.local`, and built-in defaults still work if no `.env.local` file exists.

To set private keys locally (e.g., to enable admin chapter releases):

```powershell
# PowerShell
Copy-Item .env.example .env.local
```

```bash
# Bash
cp .env.example .env.local
```

Edit `.env.local` to configure `JWT_SECRET` and (optionally) `ADMIN_API_KEY`. Restart affected programs after changing `.env.local`. Keep `JWT_SECRET` unchanged across restarts so saved tokens remain valid. `.env.local` is ignored by Git.

### 3. Start the 3 independent programs

Open **three separate terminals** inside `mangahub-main/MangaHub-main` and start the services in order:

**Terminal 1 — Catalog gRPC Service (`:9092`):**

```powershell
go run ./cmd/catalog
```

**Terminal 2 — Backend Gateway & Real-Time Hubs (`:8080`, `:9090`, `:9091`):**

```powershell
go run ./cmd/backend
```

**Terminal 3 — Terminal UI Client:**

```powershell
go run ./cmd/tui
```

### 4. Multi-session usage (Live TCP Sync & Multi-User Chat)

- **Register / Log in:** Press `F10` in the TUI to register a new account (no shared demo account is hardcoded).
- **Same user in 2 TUI windows (live TCP progress sync):** Open another terminal in `mangahub-main/MangaHub-main`, run `go run ./cmd/tui`, and log in to the same account. Updating a chapter in one window immediately updates the other without polling.
- **Second distinct user (isolated library & chat):** Launch an additional TUI terminal without sharing `.tui_session.json`:

```powershell
# PowerShell
$env:TUI_SESSION_FILE = "none"
go run ./cmd/tui
```

```bash
# Bash
TUI_SESSION_FILE=none go run ./cmd/tui
```

---

## TUI Controls

| Key | Action |
| --- | --- |
| `F1` / `F2` / `F3` / `F4` / `F5` / `F10` | Switch tabs: **Catalog**, **Library**, **Discussion**, **Alerts**, **Connections**, **Account** |
| `Tab` | Move focus between controls |
| `Alt+Left` / `Alt+Right` | Navigate pages |
| `/` | Focus catalog search input |
| `g` | Filter catalog by genre |
| `Enter` | Add to library / edit entry / send message |
| `+` / `-` | Increment or decrement reading progress |
| `s` / `u` / `t` (in Alerts tab) | Subscribe to UDP alerts / Unsubscribe / Trigger authorized chapter release |
| `Ctrl+C` | Exit the TUI |

---

## Configuration

| Variable | Default / Purpose |
| --- | --- |
| `HTTP_PORT` | `8080` — HTTP REST API and WebSocket `/ws` |
| `TCP_PORT` | `9090` — JWT-authenticated progress sync (`\n`-delimited JSON) |
| `UDP_PORT` | `9091` — UDP chapter release notifications |
| `GRPC_PORT` | `9092` — Independent catalog gRPC service |
| `CATALOG_GRPC_ADDR` | `localhost:9092` — Backend target address for the catalog service |
| `BACKEND_DB_PATH` | `./data/mangahub.db` (relative to Go module directory) |
| `CATALOG_DB_PATH` | `./data/catalog.db` (relative to Go module directory) |
| `JWT_SECRET` | Private HS256 signing key (keep consistent across restarts) |
| `ADMIN_API_KEY` | Private shared teacher/demo key for chapter release (empty disables release) |
| `TUI_SESSION_FILE` | `.tui_session.json` — Set to `none` to isolate a second TUI account |
| `API_URL` / `TCP_ADDR` / `UDP_ADDR` / `WS_URL` | Optional TUI endpoint overrides |

---

## Verification & Tests

Run the full Go test, race detector, and static analysis suites from `mangahub-main/MangaHub-main`:

```powershell
go test ./... -count=1
go test -race ./... -count=1
go vet ./...
```

Optional Postman/Newman API verification (run from `mangahub-main/MangaHub-main` while `cmd/catalog` and `cmd/backend` are running):

```powershell
npx --yes newman@6.2.3 run docs/MangaHub_API.postman_collection.json -e docs/MangaHub_Local.postman_environment.json
```

Latest verified snapshot: **19/19** connected multi-process checks (including three real `tview` clients on `tcell` simulation screens under `-race`), **64 HTTP requests / 128 assertions** in Newman, and **9/9 Go packages** passing `go test -race` with zero data races. Retained logs are stored under `mangahub-main/MangaHub-main/docs/verification/`.

---

## Scope & Limitations

- **Canonical entry points:** `cmd/catalog`, `cmd/backend`, and `cmd/tui`. Legacy standalone protocol commands and browser chat demos are not the assessed application entry points.
- **Persistence & delivery semantics:** Catalog metadata (`catalog.db`) and users/progress/chat (`mangahub.db`) persist in SQLite, with the latest 50 discussion messages per room replayed on join. TCP/UDP/WS connection registries remain in memory; UDP alerts are best-effort; reading progress uses monotonic last-committed-write versioning (refresh after offline periods).
- **Classroom deployment:** Localhost setup without TLS and without Redis (optional in Specification v3.0). Do not commit real tokens, private keys, or personal `.db` files.

---

## Documentation & Resources

- [Technical Report (PDF)](REPORT.pdf)
- [Presentation Slides — Team 12 (PDF)](T12-slides.pdf)
- [TUI Guide](mangahub-main/MangaHub-main/docs/TUI_GUIDE.md)
- [Live Demo Checklist](mangahub-main/MangaHub-main/docs/DEMO_CHECKLIST.md)
- [Postman Guide](mangahub-main/MangaHub-main/docs/POSTMAN_GUIDE.md) · [Collection](mangahub-main/MangaHub-main/docs/MangaHub_API.postman_collection.json) · [Local Environment](mangahub-main/MangaHub-main/docs/MangaHub_Local.postman_environment.json)
- [Database Review](mangahub-main/MangaHub-main/docs/DATABASE_REVIEW.md)
- [F01–F06 Feature Acceptance Review](mangahub-main/MangaHub-main/docs/FEATURE_ACCEPTANCE_REVIEW.md)
- [Grade A Readiness Review](mangahub-main/MangaHub-main/docs/GRADE_A_REVIEW.md)
- [Connected Verification Results](mangahub-main/MangaHub-main/docs/verification/connected-review-2026-11-20.json)
