# MangaHub Technical Reasoning and Verification Report

IT096IIU — Net-Centric Programming | International University, VNU-HCM | Student Specification v3.0 | 18 December 2026

| Student Name | Student ID | Primary Subsystem Ownership |
| --- | --- | --- |
| NGUYEN MINH QUAN | ITITIU22130 | gRPC Catalog Service & UDP Alerts |
| NGUYEN QUANG MINH | ITITWE23049 | Backend Gateway, Auth & Real-Time Hubs |
| NGUYEN NHUT HUY | ITITIU24023 | Terminal UI Client & Acceptance Testing |

Verification snapshot: 19/19 connected multi-process checks PASS; 64 HTTP requests and 128 assertions PASS (Newman); 9/9 Go packages PASS under `go test -race` and `go vet`; 54 seeded manga titles across 26 genres.

## 1. System Architecture & Process Ownership

MangaHub tracks catalog metadata, personal reading progress, real-time cross-session sync, chapter release alerts, and room discussion without hosting manga page images. It runs as **three independent Go processes** (`cmd/catalog`, `cmd/backend`, `cmd/tui`) with two separate SQLite databases (`data/catalog.db` for authoritative `manga` metadata; `data/mangahub.db` for `users`, `user_progress`, and `chat_messages`).

- **Ports & Protocols:** HTTP REST (`:8080`), TCP Progress Sync (`:9090`), UDP Alerts (`:9091`), WebSocket Discussion (`:8080/ws`), gRPC Catalog (`:9092`, deadlines: `2s` read/validate, `3s` release, `1s` health).
- **Concurrency & Trust:** Backend SQLite writes are serialized via a single connection with atomic `UPDATE ... RETURNING`; TUI state uses a mutex and `tview` `QueueUpdateDraw`; identity across HTTP/TCP/WS derives strictly from verified HS256 JWT claims; admin release requires JWT + constant-time `X-Admin-Key`. Localhost teaching setup omits TLS.

## 2. Why These Technologies?

### HTTP REST (`:8080`, Gin)
Feature: F01 auth, F02 search/details, F03 library/progress CRUD, F04 admin trigger. Data flow: TUI JSON request -> Gin & JWT middleware -> SQLite or gRPC -> JSON response. Why: explicit methods, status codes, and transactional semantics. Failure: 400 invalid input, 401 bad/missing JWT, 403 bad admin key, 409 duplicates, 503 catalog outage; TUI uses a 5s timeout. Limitation/Alternative: cannot push updates without polling; pure gRPC-to-TUI would lose curl/Postman inspectability.

### TCP (`:9090`, Raw Sockets)
Feature: F03 same-user progress sync. Data flow: committed HTTP update -> `tcp.GlobalHub` looks up all active peer sockets for that verified `user_id` (excluding originating `X-Session-ID`) -> writes `\n`-delimited JSON -> second TUI renders without polling. Why: ordered, reliable transport over persistent sockets; because TCP is an unbroken byte stream without message boundaries, newline (`\n`) framing via `bufio.Scanner` separates JSON events. Failure: 5s auth deadline, write deadlines, on disconnect/full buffer `ReadPump` exits, unregisters the socket under lock, and closes it while TUI clears `session_id` and reconnects. Limitation/Alternative: no offline history queue; SSE lacks explicit byte-stream framing.

### UDP (`:9091`, Datagrams)
Feature: F04 advisory new-chapter alerts. Data flow: admin release -> gRPC `UpdateChapters` -> UDP Hub -> subscribed `net.UDPAddr` return addresses -> TUI Alerts. Why: lightweight connectionless fan-out with ACK and periodic renewal. Failure: packet loss/reordering, closed client sockets do not break healthy receivers, UDP bind conflict degrades gracefully while release still commits. Limitation/Alternative: best-effort delivery with poor WAN/NAT traversal; TCP/WS push guarantees delivery at higher connection state cost.

### WebSocket (`:8080/ws`, Gorilla)
Feature: F05 room-scoped live discussion. Data flow: authenticated HTTP upgrade -> server-derived author/room -> SQLite `chat_messages` commit -> room broadcast + latest 50-message replay on join. Why: full-duplex low-latency chat without polling. Failure: 401 unauthenticated upgrade, 16 KiB oversized frame rejection, slow-client cleanup, TUI draft retention on write failure/no echo, clean disconnect removal. Limitation/Alternative: stateful sockets, in-memory room registry, handshake-only JWT expiry check; HTTP long-polling or SSE+POST add latency and header overhead.

### gRPC (`:9092`, Protobuf)
Feature: F02/F06 independent catalog boundary. Data flow: Gin -> generated `MangaServiceClient` -> `cmd/catalog` -> Catalog SQLite -> typed response. Why: compile-time schema (`proto/manga.proto`), binary HTTP/2 framing, bounded per-RPC deadlines. Failure: `NotFound->404`, `InvalidArgument->400`, `FailedPrecondition/AlreadyExists->409`, `Unavailable/DeadlineExceeded->503`; library writes fail closed before SQLite mutation. Limitation/Alternative: requires Protobuf codegen and reflection is disabled; internal REST/JSON is curl-readable without codegen but has weaker schema enforcement.

Redis is optional under Spec v3.0 and not implemented.

## 3. Implementation & Verification

### End-to-End Flows
1. **Reading progress & same-user TCP sync (F03 + F06):** TUI A sends `PUT /api/library/:id/progress` (JWT + `X-Session-ID`) -> Gin validates bounds and gRPC `GetManga` (2s deadline) -> atomic `UPDATE ... RETURNING version` -> HTTP 200 to A + TCP `\n`-JSON push to peer B (excluding A's `X-Session-ID`; isolating account C).
2. **Protected release & UDP fan-out (F04 + F06):** Admin TUI sends `POST /api/admin/manga/:id/release` (JWT + `X-Admin-Key`) -> gRPC `UpdateChapters` (3s deadline) enforces strictly increasing count (HTTP 409 on duplicate/lower before UDP) -> UDP Hub dispatches `new_chapter` datagrams to subscribed return addresses.

### Verification Matrix (Expected vs. Actual Observation)

| Feature / Protocol | Test Input or Condition | Expected | Actual Observation |
| --- | --- | --- | --- |
| F01 Auth / HTTP & SQLite | Register, login, wrong password, missing/expired JWT; backend restart | Bcrypt hash stored; invalid/expired JWT → 401; account survives restart | PASS — REST/WS 401, TCP rejected expired/missing JWT; restarted backend kept chapter = 1 |
| F02 Discovery / HTTP → gRPC | Search seeded catalog by title/author/genre; view details; unmatched query | HTTP 200 with seeded gRPC records; empty state on unmatched query | PASS — HTTP 200; 54 seeded titles across 26 genres |
| F03 Progress / TCP Sync | 2 same-user sessions (A, B) + different user C; A updates chapter 1 (X-Session-ID) | B updates live without refresh; A gets no self-echo; C receives nothing | PASS — Peer B received ch. 1; source A received 0 echo; user C isolated |
| F03 Bounds / HTTP + SQLite | Chapter 0; negative (-1); above total; int32 overflow; null/missing chapter | Ch. 0 → 200; invalid/overflow → 400 with stored chapter & version unchanged | PASS — Above-total update: HTTP 400; ch. 0 ok; invalid left DB unchanged |
| F03 Concurrency / HTTP + SQLite | 8 concurrent network updates (verifier) + 12 in-process parallel updates | Unique monotonic versions with final response matching stored SQLite row | PASS — All 8 live & 12 unit commits got distinct versions matching final chapter |
| F04 Admin Gate / HTTP + gRPC | Release without JWT; wrong X-Admin-Key; 2 concurrent identical releases | No JWT → 401; bad key → 403; duplicate chapter → 1× 200 & 1× 409 (1 UDP) | PASS — HTTP 401 & 403 verified; concurrent duplicate returned 1× 200, 1× 409 |
| F04 Alerts / UDP | Subscribe A & B, unsubscribe C; close one socket; start with UDP port busy | A & B get alert, C gets none; closed socket & busy port do not fail release | PASS — Two subscribed sockets received a chapter alert; unsubscribed socket received nothing |
| F05 Chat / WebSocket | No-JWT upgrade; A & B in general, C in spoilers; disconnect B; restart backend | No JWT → 401; C isolated; B disconnect safe; latest 50 msgs replayed on join | PASS — HTTP 401 without JWT; rooms isolated; disconnect safe; SQLite replay passed |
| F06 Outage / gRPC Boundary | Stop independent cmd/catalog process; search, add library, update progress | Bounded HTTP 503 error in TUI; rejected writes do not mutate SQLite | PASS — HTTP 503 after 0.022s; add & progress returned 503, DB unchanged |
| F01–F06 Multi-TUI / -race | 3 real tview apps on tcell screens + Newman suite + full Go -race suite | 0 failures, 0 data races across live sockets, UI event loop, and DB writes | PASS — 19/19 connected checks, 64 req / 128 Newman asserts, 9/9 Go pkgs under -race |

Reproduce: `python scripts/verify_connected.py --with-tui`, `python scripts/verify_postman.py`, `go test -race -count=1 ./...`, `go vet ./...`.

## 4. Challenges, Reflection & Contributions

### Real Technical Defect Investigated
- **Symptom:** Initial real-process verification passed only 9/12 checks: tokenless TCP `user_id` accepted, unauthenticated `/ws` upgraded, and stopped catalog allowed above-total progress writes returning HTTP 200; acceptance tests also surfaced TCP self-echo.
- **Cause:** Legacy TCP identity fallback, `/ws` mounted outside JWT middleware, ignored gRPC errors in library handlers, and missing source-session filtering.
- **Fix:** Unified strict HS256/expiry/claim validation across REST/TCP/WS, server-derived WS author/room, mandatory fail-closed gRPC validation on both progress routes, and `X-Session-ID` TCP source exclusion.
- **Retest:** 19/19 connected checks PASS, 64/64 Newman requests (128 assertions) PASS, 9/9 Go packages PASS under `-race`.

### Known Limitations
Last-committed-write monotonic versioning (not OCC rejection); no offline TCP queue; serialized single-connection SQLite writes; in-memory room and UDP registries (chat persisted in SQLite, 50-message replay); best-effort UDP; connect-time JWT validation on sockets; localhost without TLS; no Redis.

### Member Contributions

| Member Name & ID | Contribution Record |
| --- | --- |
| NGUYEN MINH QUAN (ITITIU22130) | Independent cmd/catalog gRPC server, proto/manga.proto & generated stubs, 54-title catalog seed dataset, UDP notification hub (internal/udp), admin chapter release workflow, and catalog deadline/outage verification. |
| NGUYEN QUANG MINH (ITITWE23049) | Unified Gin backend (cmd/backend), bcrypt/JWT HS256 auth middleware (internal/auth), SQLite schema & atomic UPDATE RETURNING persistence (internal/database), TCP progress sync & WebSocket hubs, security hardening, and -race integration tests. |
| NGUYEN NHUT HUY (ITITIU24023) | Interactive Go rivo/tview TUI client (cmd/tui, internal/tui), multi-tab layout (F1-F5/F10), local session store (.tui_session.json), mutex-guarded TCP/UDP/WS workers & QueueUpdateDraw dispatch, Postman/Newman suite, and documentation. |

### AI Usage Record (Full Usage Table & Three Meaningful Interactions)

| AI tool | Part or file | What the AI did | What we checked or changed | Member |
| --- | --- | --- | --- | --- |
| Antigravity (Gemini) | `cmd/backend/auth_handlers.go, tcp_server.go, ws_server.go` | Assisted unifying HS256 JWT checks & removing tokenless TCP/WS fallbacks | Verified with real-socket negative tests (401/auth_failed) & go test -race | NGUYEN QUANG MINH |
| Antigravity (Gemini) | `cmd/backend/library_handlers.go, internal/tcp/hub.go` | Assisted fail-closed gRPC validation & X-Session-ID TCP source exclusion | Tested stopped-catalog HTTP 503 (no DB change) & peer-only sync with no echo | NGUYEN QUANG MINH |
| Antigravity (Gemini) | `cmd/catalog/main.go, internal/grpc/, internal/udp/` | Assisted atomic chapter release (409) & UDP port-conflict fallback handling | Verified concurrent duplicate release (1x 200, 1x 409) & closed UDP socket safety | NGUYEN MINH QUAN |
| Antigravity (Gemini) | `internal/tui/*.go` | Assisted TUI mutex guards, non-blocking worker shutdown & room reconnect | Ran 3-TUI TestLiveConnectedTUI under -race & manual multi-terminal checks | NGUYEN NHUT HUY |
| Antigravity (Gemini) | `scripts/verify_connected.py, REPORT.pdf, T12-slides.pdf` | Scaffolded multi-process verifier & formatted report/slides from test logs | Rejected early unit-test-only sign-off; re-ran 19/19 connected & 64/64 Newman tests | All 3 members |

1. **Specification alignment & connected verifier:** Mapped v3.0 criteria against code and built `scripts/verify_connected.py` for multi-process verification.
2. **Verification/review rejection decision:** Rejected an early passing unit-test summary as proof of Grade A; real-process negative tests reproduced three real security/fail-open defects and drove their fixes.
3. **Concurrency hardening & TUI race verification:** Assisted TUI mutex/shutdown fixes and verified them via `go test -race ./...` and three live simulated TUI instances.

### References
IT096IIU Net-Centric Programming — MangaHub Project Student Specification v3.0 (Sections 3–9); `proto/manga.proto`; retained outputs in `docs/verification/`.
