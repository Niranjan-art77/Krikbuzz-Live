# India AI Open Round 2 — final audit

The supplied brief requires an always-live simulated match with ID `demo`. This is the intended full product, not a throwaway mock. The architecture uses real API endpoints, a continuously running simulator, persistent SQLite storage and native WebSockets.

| Requirement | Evidence / remaining check |
|---|---|
| M1 auth and roles (10) | Signup, login, salted scrypt, bearer tokens, server fan/admin restriction, logout revocation. Contract tests pass. |
| M2 live feed and data model (12) | 2.5s automatic deliveries, monotonically increasing sequences, legal deliveries, extras, score/run rate, batting/bowling figures, persistent history. Unit/contract tests pass. |
| M3 real-time (20) | Local 50-WebSocket test: max 4.77ms, then replay in sequence and transition to live passed. Must repeat on actual public HTTPS URL; localhost is not proof of hosted performance. |
| M4 prediction/game (15) | Next-over locking, unique per-fan pick, exact 10/adjacent 3/otherwise 0, live ranking. Contract tests cover duplicate and closed window. |
| M5 fan chat (10) | Persisted chat, real-time broadcast, 5 attempts/10 seconds, 422 for abuse, LLM moderation with safe temporary 503 if unavailable. Mock and contract tests pass. Verify real provider moderation on live URL. |
| M6 AI (18) | Finite fact-key selection, named-player/over statistics, refusal for unrelated data, factual per-ball lines. Live provider was observed in local V2; V3 guards quota, caches styles and labels their source. Full per-ball fresh LLM mode is implemented but needs adequate provider quota; free tier cannot guarantee it indefinitely. |
| M7 engineering and product (15) | Responsive dashboard, dark/light, focus rings, loading/empty/error states, unit and contract tests, CI workflow and docs. Real mobile, microphone and offline checks still needed. Git history not yet created on user's repository. |
| G1 Redis two-instance scale-out | Optional Redis two-worker Compose topology and CI test implemented. Mock bridge ordering passes; actual Redis/container test pending. |
| G2 3 AI innings highlights | Immediate grounded three highlights, optional asynchronous AI ordering, persisted and streamed. Integration test passes. |
| Bonus PWA offline, voice and wickets | App shell and saved public scorecard; browser voice recognition; on-page wicket notification. Browser support and permission needed; true closed-tab Web Push implemented with optional VAPID and HTTPS, real notification delivery pending. |
| Submission | GitHub repository URL + public live URL, actual hosted load test, own walkthrough, truthful AI assistance disclosure, submit before portal closes. |

## Verified locally (23 Dec 2026)
- 10 automated tests passed, including exact API contract, scoring, role enforcement, prediction locking, chat rate limit, Q&A refusal, replay, logout, mock provider, 429 recovery and cached style using the current ball data.
- 50 WebSocket clients, four consecutive balls: maximum 4.77, 4.53, 4.42 and 4.28 ms on same host. Replay passed.
- Served app shell, service worker, manifest, all icons, and persisted a 3-highlight innings summary via both WebSocket and REST.
- Local provider verification in V2: user saw `LLM provider verified: openai/gpt-oss-20b` and confirmed live answers.
- Results are local, not an official judge score or hosted guarantee.

## Tomorrow's submission order
1. Extract the final ZIP separately. Review README, source, and this checklist. Create your own Git repository and commit the actual source; exclude .venv, DB files and API keys.
2. Deploy one always-on service using Dockerfile or Python server.py with persistent storage, environment secrets, HTTPS, WebSockets and the /api/health check.
3. Run python load.py https://YOUR-PUBLIC-HOST; test reconnection, prediction, fan chat, AI and offline/voice on the public URL.
4. Record your own walkthrough; explain seq replay, fixed fact choices and 100k-fan bottlenecks. Be honest about limitations and AI assistance.
5. Check both links before submitting. Official portal closes Sun 27 Dec, 11:59 PM IST according to the supplied screenshot; submit early.

Never publish a Groq API key, password, account token or local database. Rotate any previously shared key.

## V4 optional experience
- Fan voting and Fan Wars: duplicate votes/cheers blocked; winner automatically starts the next round while the `demo` ID and sequence stay stable. Added to the contract integration test.
- Replay Theatre: live stylized canvas replay for fours, sixes and wickets, recent key-moment history, pause/replay/auto controls. Frontend JavaScript syntax checked; actual browser animation needs a visual check.
- Latest 50-client local test: max 12.11, 4.17, 5.54 and 13.78 ms. Replay and innings summary integration passed. These are still same-host tests.

## Additional explicit portal requirements (full copied brief)
- [x] README.md with setup, .env.example, test login instructions, feature notes and AI usage log.
- [x] ARCHITECTURE.md with diagrams, data model and trade-offs.
- [ ] Public GitHub repo created after 21 Dec at 12 AM. Record actual commits; portal requests commits across five days. Do not fabricate or backdate history.
- [ ] Working public link in incognito without the owner's machine; hosting must remain up through **31 January**.
- [ ] Confirm public link and repository before submitting, since links lock after submission.
- [ ] Prepare a truthful three-line (600-character max) summary and personally review/understand the source before accepting the portal declaration.
- [ ] If attempting fresh per-delivery AI all day, configure sufficient provider quota; the free-tier mode is explicitly budget-aware.

## V5 additional prompt alignment
- 13/13 automated tests passed: original contract plus mocked Redis two-worker bridge, authenticated subscription API, push endpoint validation, and fresh per-ball LLM mode mock.
- Latest actual single-instance load test: 50 clients, max 15.32 ms across first four deliveries; ordered replay passed. Summary WebSocket/REST persistence and app shell passed.
- Docker Compose has two application workers, Redis and proxy, and CI has a real two-worker load test. This environment cannot run Docker or install Redis packages; do not claim the live G1 test passed until CI/deployment succeeds.
- Real closed-tab notification requires VAPID setup, HTTPS and browser permission; actual notification delivery not yet verified. Browser voice and offline behavior still need public-device checks.
- Full per-ball external LLM mode is implemented, but sufficient account limits/cost approval remain essential. Free-tier mode cannot guarantee a fresh completion for each ball continuously.
