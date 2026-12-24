# Krikbuzz Live — architecture

## System overview

```mermaid
flowchart LR
    Fan["Browser / mobile PWA"] -->|"HTTPS REST, bearer token"| API["aiohttp REST API"]
    Fan <-->|"WebSocket /ws?matchId=demo&since=seq"| Hub["WebSocket hub"]
    Clock["2.5-second simulator"] --> Match["Deterministic cricket state engine"]
    Match -->|"commit delivery and points"| DB[("SQLite persistent volume")]
    API <-->|"users, sessions, predictions, chat, votes"| DB
    Match -->|"after commit: broadcast ball"| Hub
    Match -.->|"asynchronous enrichment"| AI["LLM adapter and factual guardrails"]
    API -->|"Q&A and moderation"| AI
    AI <-->|"constrained intent / style"| Provider["Groq-compatible LLM"]
    AI -.->|"commentary or summary update"| Hub
    Fan --> Cache["Service worker shell + local public scorecard"]
```

The `demo` match is always present. A single configured leader owns the simulator. Default setup is one process; optional Compose mode places two API/WebSocket processes on a single host with a shared SQLite WAL volume and Redis pub/sub. Each round starts automatically, including the next fan-voted fixture. The score is a simulation, not a real cricket feed.

## Data model

| Table | Key | Purpose |
|---|---|---|
| users | email | display name, scrypt salt/hash, fan/admin role |
| sessions | token hash | email and expiry. Raw token is returned only at login. |
| balls | seq | Ordered immutable delivery facts as JSON, plus optional commentary enrichment |
| picks | email, round, innings, over | Unique runs-bucket prediction and settled points |
| chat | id | Persisted moderated text and display name |
| summaries | round, innings | Latest three grounded innings highlights |
| fixture_votes | email, round | Unique next-match vote |
| fan_sides | email, round | Unique current-match fan faction |

A delivery includes its global sequence, round, innings, legal-ball count, over, ball, runs, wickets, extras, batter, bowler, scorecard totals, commentary, source label and timestamp. The score engine counts wides/no-balls as extras without consuming legal balls, swaps strike on legal odd runs and over boundaries, closes an innings at 120 legal balls/10 wickets or completed chase, and resets per-innings figures. Player and match data are illustrative.

## Delivery ordering and reconnect

```mermaid
sequenceDiagram
    participant S as Simulator
    participant D as SQLite
    participant H as WebSocket hub
    participant F as Fan
    S->>D: Commit ball #100 and any prediction settlement
    S->>H: Broadcast #100
    H->>F: Ball #100
    Note over F: Client loses connection
    S->>D: Commit #101, #102
    F->>H: Reconnect since=100
    Note over H: Capture high-water mark and register live queue without yielding
    H->>D: SELECT seq > 100 and seq <= mark ORDER BY seq
    H->>F: Replay #101, #102 in order
    S->>D: Commit #103
    S->>H: Enqueue #103
    H->>F: Drain live queue: #103
```

A cursor is a ball sequence, not a chat or commentary message ID. The hub uses a bounded queue for each client; a slow consumer is disconnected instead of blocking other clients and can recover by replay. Stored replay reads are batched. The UI checks sequence continuity and reconnects on a gap. A fresh viewer fetches the latest state and recent feed before subscribing. The PWA saves only public match snapshots for offline reading.

## AI safety and availability

1. Ball delivery is committed and broadcast before any hosted AI call.
2. Commentary uses finite, factual candidate lines or validated, cached event styles. All numbers, names and outcomes are substituted from the recorded delivery by Python.
3. Q&A derives a finite fact dictionary from the current recorded state. The model selects a key, and deterministic question patterns can override it. Unavailable or unrelated data trigger a refusal. The model never directly supplies statistics.
4. Chat applies a basic local abuse filter and hosted moderation; a model response outside the allowed keys cannot bypass the decision. On provider unavailability, unclassified chat returns a temporary 503 rather than incorrectly calling it abuse.
5. Credentials are server-only environment secrets. Rate-limit cooldown and per-process request budgets protect the demo from repeated provider errors. The default free-tier mode reuses validated event styles and falls back to factual commentary. A full per-ball LLM mode is available for sufficient quotas; it attempts a hosted call per delivery, but delivery continues through outages. A continuous 2.5-second stream requires about 34,560 calls/day before fan interactions, which exceeds typical free quotas.

The provider sees fan question/chat content and the minimum needed recorded data; do not submit private information in the demo. No real user secrets or API keys belong in Git.

## Predictions and fan voting

The server derives the next valid over from authoritative match state. The first delivery, including an illegal delivery, closes that over's prediction window. An indexed unique key prevents duplicate predictions. Settlement occurs on a completed or terminal partial over, awarding 10 exact / 3 adjacent / 0 otherwise. The next fixture vote is counted once per fan, and the vote closes when the round finishes. Fan factions are independent of cricket scoring.

## Deployment and scalability trade-offs

- Single Python service and SQLite WAL provide a small, reproducible deployment with no required external database. Keep a persistent disk and one process. Do not run multiple simulator leaders or share SQLite over a network filesystem.
- 50-client local tests passed, but hosted latency must be measured against the public HTTPS endpoint.
- At 100,000 fans, socket memory, egress bandwidth, full fan-out and read/write pressure become bottlenecks. A production design would use one durable simulator/event producer, a durable shared database, Redis pub/sub (or a durable stream for replay) between stateless WebSocket workers, per-worker backpressure, shared rate limits and incremental leaderboard counters. Two-worker same-host Redis scale-out is implemented as an optional Compose mode, with mocked bridge tests and a pending real container integration run. Multi-host deployment is not implemented.
- SQLite history grows over time. Use retention/snapshots, disk monitoring and controlled archive/replay in a real deployment. Keep the evaluator-required demo online until January 31.
- Browser offline scores and voice depend on device support; closed-browser Web Push is available when VAPID secrets and HTTPS are configured, but real delivery is pending verification. Replay Theatre is an original schematic animation, not real footage.
- Host on a service with WebSockets, HTTPS and durable disk. A sleeping or ephemeral host can violate the always-live requirement. Set private secrets through the host's dashboard; never publish a seed admin password.

## Evidence and walkthrough

Run the unit/contract suite, then `python load.py https://YOUR-HOST`. The local test used 50 simultaneous connections, checked four consecutive balls and then replay from an older cursor into live traffic. The V4 result was under 14 ms maximum locally. It does not guarantee network latency on another host. See SUBMISSION-CHECKLIST.md for outstanding checks.

## Optional two-worker cluster and Web Push

```mermaid
flowchart TB
    Clients["Fans / HTTPS"] --> Proxy["nginx WebSocket reverse proxy"]
    Proxy --> Leader["Worker A • simulator leader"]
    Proxy --> Follower["Worker B • API + WS"]
    Leader <-->|"publish / subscribe"| Redis[("Redis pub/sub")]
    Follower <-->|"publish / subscribe"| Redis
    Leader <-->|"local shared disk"| DB[("SQLite WAL")]
    Follower <-->|"local shared disk"| DB
    Leader -.->|"nonblocking wicket queue"| Push["VAPID Web Push"]
    Push -.-> Browser["Opted-in browser service worker"]
```

The leader owns sequencing, settlement and wicket push, while either process handles fan requests. Cross-worker fan events use Redis. Server transactions lock prediction/voting state together with writes; the chat rate limit is shared using SQLite. The subscriber skips self-originated messages; sockets ignore duplicate ball sequences after durable replay and disconnect on sequence gaps. Shared local disk is necessary, so this topology is not a horizontally distributed multi-host database. The proxy routes admin simulation to the leader. Real Docker and Redis tests must pass before claiming this as a working live bonus.

Push adds `push_subscriptions(endpoint PRIMARY KEY, email, data)` and `chat_rate(email, ts)`. Subscription routes are token-authenticated, endpoint formats restricted to trusted browser push services, and expired subscriptions removed on 404/410. Only the registered browser receives the wicket notice. The provider request is outside the simulator path. The service worker can render a notification when the web tab is closed. Browser/device settings may still prevent delivery.
