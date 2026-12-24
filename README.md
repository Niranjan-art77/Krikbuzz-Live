# Krikbuzz Live V5 | Fan Arena

A simulated T20 match centre for Round 2. Python 3.12 (cloud tests) / 3.15 (Windows local setup), aiohttp, native WebSockets, SQLite and browser JavaScript. One service hosts both the site and the API.

## Run on Windows

Extract the ZIP. Open PowerShell in the folder containing server.py. Install Python 3.12 if needed.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server.py
```

Open http://localhost:8080 and select Sign in → Create account. Use a display name, email and a password of at least six characters. Public viewers can watch and ask questions. Fans can predict and chat. On macOS/Linux use python3.12 and .venv/bin/python instead. Stop with Ctrl+C.

## Enable and verify AI before submitting

Without credentials the demo uses local commentary, simple question patterns and a basic word filter. This is only a development fallback. Configure these environment variables on the server and restart.

- LLM_KEY holds your private provider key. Never add it to Git or the browser.
- LLM_URL defaults to https://api.groq.com/openai/v1/chat/completions and accepts an OpenAI-compatible chat completions endpoint.
- LLM_MODEL defaults to openai/gpt-oss-20b. Choose a model available to your account. The client requests low reasoning effort and a 256-token completion cap for GPT-OSS.

For local PowerShell, load the provider key privately into the process environment before starting; never paste into an ordinary visible prompt. Check the terminal for `LLM provider verified` and the app's per-delivery commentary source label (AI, AI style, or Live facts). In the default budget-aware mode, the LLM selects a validated phrasing style for recorded event and innings phase; the style can be reused with the current delivery's actual numbers and player names. New styles are requested when viewers are connected, up to the free-tier budget. Every delivery has immediate commentary. Model selections for repeated questions and moderation may also be cached, but numbers are always read from the current state.

Free defaults: 8 total requests/minute, 90/day, up to one background request/minute and 30/day. Quotas vary by account and counters reset with each process. 429 triggers a Retry-After pause; accepted model output is restricted to enumerated keys. AI moderation returns 503 if temporarily unavailable rather than falsely labeling clean messages as abusive. Known abusive messages return 422 immediately.

**Literal per-ball LLM mode:** for a provider account with adequate limits, set `LLM_FULL_COMMENTARY=1`, `LLM_REQUESTS_PER_MINUTE=60`, `LLM_REQUESTS_PER_DAY=50000`. This attempts one model call per delivery, including when no fan is connected, while the immediate factual line keeps WebSocket delivery non-blocking. A continuous 2.5-second feed needs about 34,560 calls/day before Q&A and chat; only enable this mode if your provider quota and spending limit support it. Do not upgrade without the account owner's approval. Free mode cannot guarantee a fresh hosted LLM completion for every ball forever. In both modes, provider outages fall back to factual lines. Check real provider status and test clean chat, blocked insults, grounded questions and unsupported questions before submitting. Chat text and questions are sent to the provider. Use test data.


## Deploy

1. Review the code and competition disclosure rules. Commit the extracted files including dotfiles to your own Git repository. Keep credentials and databases out. Set the service root to the directory with Dockerfile.
2. Use one always-on Docker web service with WebSocket upgrades, HTTPS and a persistent writable disk at /data. Set the LLM variables as private service secrets. The app reads PORT and uses /api/health. For a native Python service install requirements.txt, run python server.py and set DB to a persistent file path.
3. To provision an admin, set ADMIN_EMAIL and ADMIN_PASSWORD before first launch using a fresh email and a strong unique password. Existing accounts are never promoted. Remove these bootstrap secrets after creation. Login through the normal API. Admin simulate adds one immediate delivery.
4. Test the public URL from a second network. Open two tabs, submit a prediction, try a duplicate, watch points settle, send chat and disconnect one tab briefly. On a supported HTTPS browser allow microphone access and try the Mic button. Voice depends on browser speech recognition and may use its cloud service.
5. Run the checks below and keep evidence. Check the portal for required links, video, AI disclosure and deadline. Use the actual deployed root URL and accessible repository. Do not submit localhost.

## Checks

Use the virtual environment Python in a second terminal. The unit tests use an isolated in-memory database and a mock model endpoint.

```sh
python -m unittest -v
python load.py
python load.py https://YOUR-DEPLOYED-HOST
```

The load script watches 50 clients for four deliveries, then reconnects from an older cursor and checks ordering into the next live ball. The first sample can include setup replay. Subsequent samples enforce the one-second limit. Synchronize clocks for remote timing. Only run against your service.

## API guide

All POST bodies use JSON. Use Authorization Bearer followed by the token for protected routes. The only match ID is demo. Replace M below with /api/matches/demo.

| Route | Input or response |
|---|---|
| GET /api/health | {"status":"ok"} |
| POST /api/auth/signup and /api/auth/login | email, password, plus name for signup. Returns token, user |
| GET /api/matches | matches array with latest snapshot |
| GET M/balls?since=42 | balls with seq greater than 42 in order |
| WS /ws?matchId=demo&since=42 | ball, chat, leaderboard, summary and optional commentary events. Only ball advances the cursor |
| POST M/predictions | innings and over are 1-based integers. bucket is 0-5, 6-10 or 11+. Optional round guards against stale picks. Conflicts return 409 |
| GET M/leaderboard | leaderboard array, cumulative across demo rounds |
| GET M/summaries | latest four innings summaries, each containing exactly three grounded highlights |
| POST M/chat and GET M/chat | text, or recent chat history. Five attempts per fan in ten seconds. 422 blocked, 429 throttled |
| POST M/ask | question returns answer |
| POST M/simulate | admin only |

## Walkthrough practice

**How do missed balls come back?** Last ball seq ni browser gurthupettukuntundi. Reconnect ayyaka aa seq tarvatha unna balls first vastayi. The server takes a high-water mark and registers a queue without yielding. It replays committed rows through that mark, then drains newer events in order. Slow clients with a full queue disconnect and can replay. A fresh page loads the latest 18 deliveries. The sequence continues across rounds.

**How do you prevent invented scores?** Model ki numbers rayamani cheppamu. It picks an intent from a fixed list. The server renders stored facts or refuses. The model can still misclassify a question. Commentary uses constrained selection from grounded lines for the same ball. An immediate local or cached AI-style factual line goes out first, and the model can update it asynchronously. A full per-ball provider mode is available when quota permits. The simulator tracks extras, legal deliveries, strike, wickets and chase completion. It simplifies cricket rules such as free hits and dismissals.

**How are predictions locked?** The server derives the next over from committed state, including innings transitions. The first delivery locks that over even if it is a wide. A composite primary key prevents duplicates. A completed or terminal partial over awards 10 for exact, 3 for adjacent or 0 otherwise. A pick for a future over that never starts earns no points.

**What breaks at 100,000 fans?** One process faces socket, memory and outbound bandwidth pressure. SQLite writes and full leaderboard broadcasts become bottlenecks. Measure queue depth, event loop lag and p99 delay. Next steps would be one simulator leader, durable database replay, Redis pub/sub to multiple WebSocket servers, shared rate limits and incremental leaderboard updates. Never start multiple independent simulators on this database.

## Scope

Default setup is a single instance. Optional Redis two-worker Compose mode and opt-in server-sent Web Push are included; live verification requires the additional runtime services and HTTPS. In-page wicket notifications remain available without push configuration. The PWA caches the app shell and the last recorded public scorecard only; it does not cache credentials or perform actions offline. Innings summaries contain three fact-only highlights, with optional asynchronous LLM ordering. Sessions expire after 24 hours and sign-out revokes the current server token. Auth and questions have per-IP throttles. Before wider public use, add distributed rate limits, proxy-aware identity, monitoring and a history retention plan. The updated UI has detailed innings batting and bowling tables, a recorded over-run chart, run-rate/projection indicators, latest-ball event animations, live connection information, theme switching, quick grounded questions, and a saved offline public scorecard. These are simulation statistics, not a real-world match feed.

## V3 bonus features and verification

- Match intelligence: all figures come from the same server state as the scoreboard; a 20-over run projection is an arithmetic extrapolation, not a prediction.
- Detailed scorecard: includes runs, legal deliveries faced, boundaries, wickets, economy and extras; simplified dismissal/extra rules match the original simulator.
- Innings highlights: three deterministic factual statements are immediately available after each innings. If an LLM is configured, it may reorder the statements asynchronously without changing their numbers. Results are persisted and sent to connected clients. No generated statistics are trusted.
- Installable web app manifest with icons and an offline app shell. The last public score and feed are stored locally. Offline actions are disabled, and reconnect requests replay missing ball sequences. No tokens or API responses are cached by the service worker.
- Mobile first layout, tab navigation, keyboard focus rings, reduced-motion handling, light/dark themes, quick Q&A and on-page wicket alerts, plus configurable remote Web Push.
- Local Groq provider and Q&A were verified by the project owner on V2. V3 needs HTTPS, persistent disk, deployment verification, public-link load testing and microphone/offline browser testing. Do not state that 50-client performance on localhost guarantees the same on a hosted link.

## AI-assistance disclosure / review before submission

The original project ZIP and this V2 enhancement were prepared with AI coding assistance. Review every change, run the project yourself, verify outputs against the task brief, and make your own substantive choices before submitting. Disclose the AI tools and how you used and checked them. The event requires a solo build and an honest personal walkthrough.

Things to explain in your own words: sequence and replay; why the LLM only chooses among factual outputs; how summary and commentary avoid blocking the ball feed; what the offline cache stores and what happens when the server reconnects; limits of a single-process SQLite design.

The updated question engine supports named-player current match figures, over totals, extras, chase, required rate, projected score and other recorded stats. Out-of-scope questions are refused; API keys must never be added to Git.

## Fan-driven match rotation and Replay Theatre (V4)

The very first round starts as India vs Australia, and the contract's `demo` match ID, 2.5-second clock and global sequence never change. Fans may vote once per round for India–Australia, India–England, India–New Zealand, Australia–South Africa or India–Pakistan. The highest count decides the next round; deterministic ties and no-vote rounds use India–Australia where applicable (otherwise fixture order breaks the tie). The vote locks at the final delivery. Fan wars count one selected side per registered fan for the current round, with live crowd percentages; they do not alter the match score or prediction points.

The Replay Theatre generates a short, original canvas animation for each recorded wicket, four or six. Play, pause, replay and auto-play are available, including a recent 16-event history on reconnect. This is a stylized simulation, not camera footage or measurements. No external footage, assets or sports rights are required. A reduced-motion preference disables automatic animation. Match rosters are illustrative, not verified current national team selections.

New APIs: GET /api/matches/demo/arena; POST /api/matches/demo/vote {round,fixture}; POST /api/matches/demo/cheer {round,team}; GET /api/matches/demo/moments. Arena events travel over the existing WebSocket without incrementing ball sequence. Auth, duplicate checks and round locking are server enforced. Vote and side counting are persisted in SQLite.

## Test logins

Public fans can create their own account in the app. For local-only test automation, set a fresh disposable database and a temporary test admin before the first startup. Example:

```powershell
$env:DB = "local-test.db"
$env:ADMIN_EMAIL = "admin@example.test"
$env:ADMIN_PASSWORD = "temporary-test-password"
.\.venv\Scripts\python.exe server.py
```

This test-only credential is deliberately documented for a disposable local database. **Do not use it on the public deployment**, and never publish a real admin password. For the live demo, testers can sign up as fans and access the public scoreboard without login. If an actual seeded evaluator account is required, provision a dedicated non-admin fan account and share only through the competition's authorized process. To check the local admin simulation endpoint, run `python verify_v2.py http://localhost:8080` with the disposable database above. Delete/reset the test DB only if you deliberately want a fresh test; never commit it.

## AI usage log

| Date | Tool / activity | Output and verification |
|---|---|---|
| 22–23 Dec 2026 | ChatGPT coding assistance | Initial simulator, API, state persistence and WebSocket design; contract and local load checks. |
| 23 Dec 2026 | ChatGPT coding assistance | V2 UI, scorecard, analytics, offline shell, voice and notifications; local app opened by Niranjan. |
| 23 Dec 2026 | Groq GPT-OSS 20B + ChatGPT coding assistance | Grounded Q&A, commentary selection, moderation, rate-limit recovery, mocked tests and user-observed successful live provider response. |
| 23 Dec 2026 | ChatGPT coding assistance | V3 stability, V4 fixture votes, fan wars and schematic Replay Theatre; local contract, load and syntax checks. |
| 23 Dec 2026 | ChatGPT coding assistance | V5 optional Redis bridge, VAPID Web Push, two-worker Compose config, mocked integration tests and public verification plan. |
| Before submitting | Project owner | Review and understand source, run public tests, independently assess behavior and record further changes here honestly. |

The AI assistance is disclosed; it does not replace the entrant's own understanding or decisions. Do not claim authorship of work you did not perform or represent a mocked AI test as production verification.

## V5: optional Redis scale-out and true wicket push

**Local single-worker run:** The usual `python server.py` command still works with only requirements.txt. Redis and Web Push are optional and require additional dependencies. Do not set SIMULATOR=0 or REDIS_URL in an ordinary single-worker setup.

**Two-worker Docker deployment:** On a suitable single Linux server with Docker Compose, configure private `.env` values (see .env.example) and run `docker compose up -d --build --wait`. Compose runs a private Redis broker, a leader (one simulator, one push dispatcher), a follower WebSocket/API worker, and an nginx load balancer. It shares a persistent local SQLite volume between the workers; do not use this across machines or a network filesystem. The public reverse proxy must terminate HTTPS and support WebSockets. The dedicated leader admin endpoint is routed to the leader. Configure external TLS on the host before public use. Redis uses internal network only; do not expose it publicly.

```sh
python load_cluster.py http://127.0.0.1:8081 http://127.0.0.1:8082
# Checks 25 connections to each worker, same seq, <1s and cross-worker replay.
```

The actual Redis/Docker run is not verified in the preparation environment: Docker and Redis binaries are absent and package downloads unavailable. The unit suite uses a mocked Redis pub/sub transport to check ordering and duplicate suppression. CI defines a real Compose integration test on GitHub; review its actual result before claiming the two-instance feature works live. The default single-worker load test is real and passed. Redis pub/sub is transient; SQLite is the durable replay log. If a gap is detected, clients disconnect and replay. A multi-host production design needs a shared durable database and distributed leader election, not just SQLite on two machines.

**Real Web Push:** From a Python 3.12 environment with `pip install -r requirements-extra.txt`, run `python generate_vapid.py` once. It writes a private .env.push (ignored by Git). Set the three VAPID environment variables through the host's private settings (or copy them privately into the Compose .env), replacing the subject with a contact email. Keep the same keys across restarts. HTTPS, a supported browser, a signed-in fan, service worker and notification permission are required. Enable wicket alerts on the app. Close the tab, wait for a simulated wicket and confirm a real system notification; test disabling it. Without push config, on-page alerts still work. Never publish the private key or subscription endpoints. The dispatcher is asynchronous, removes expired subscriptions and caps registered devices. Real browser push delivery is not verified until performed on HTTPS with configured credentials. The mocked delivery/validation and authenticated subscription API tests pass.

**Quota warning:** In two-worker mode LLM budgets are per process and consume the same provider account quota unless separate approved providers are configured. Full per-ball AI mode is only for an account with sufficient limits and an approved cost budget. Real LLM provider operation has been seen on V2; V5 attempts each delivery in full mode and the test suite mocks those calls. The free-tier default remains budget-aware.
