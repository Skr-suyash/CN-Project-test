# NetPulse — Network Congestion Analyzer

## Complete Implementation Plan & Technical Documentation

> **Detect → Diagnose → Recommend**
>
> A real-time network congestion detection tool that locates bottlenecks on a user's network path, attributes them to specific network segments, and provides actionable recommendations to improve performance.

---

## 1. Problem Statement

Existing network diagnostic tools (ping, traceroute, mtr) show raw latency data but leave interpretation to the user. No consumer-grade tool answers the question: **"My internet is slow — what should I actually DO about it?"**

NetPulse bridges this gap by automating the full diagnostic pipeline:

```
Raw Measurement → Bottleneck Localization → Segment Attribution → Actionable Advice
```

### Research Foundation

| Paper | Contribution | How We Use It |
|-------|-------------|---------------|
| Pathneck (SIGCOMM 2004) | Per-hop bottleneck localization using Recursive Packet Train | Core concept: identify which hop adds the most latency |
| Shared Bottleneck Detection (PMC) | SVD-based bottleneck identification | Validates our latency-delta approach |
| Improved RNN for Bottleneck Detection (IEEE 2025) | ML-based real-time detection | Future: Phase 4 prediction model |
| Deep Learning on Network Traffic Prediction (ACM 2024) | Time-series forecasting for congestion | Future: Phase 3-4 pattern detection |

### Novel Contribution

> Papers detect and predict. **Nobody has built the translation layer** from "Hop 3 is congested" → "here's what you should do right now." That's the gap NetPulse fills.

---

## 2. System Architecture

```mermaid
graph TB
    subgraph Frontend ["Frontend (Browser Dashboard)"]
        UI["index.html — Dashboard UI"]
        API_CLIENT["api.js — API Client"]
        VIZ["visualization.js — Network Path SVG"]
        APP["app.js — App Orchestration"]
    end

    subgraph Backend ["Backend (FastAPI Server)"]
        SERVER["app.py — FastAPI Server"]
        MEASURE["measurement.py — Traceroute & Ping"]
        ATTRIB["attribution.py — Bottleneck Classifier"]
        RECOM["recommender.py — Recommendation Engine"]
    end

    subgraph OS ["Operating System"]
        TRACERT["tracert / traceroute"]
        PING["ping"]
    end

    UI --> API_CLIENT
    API_CLIENT -->|POST /api/analyze| SERVER
    SERVER -->|Step 1| MEASURE
    SERVER -->|Step 2| ATTRIB
    SERVER -->|Step 3| RECOM
    MEASURE -->|subprocess| TRACERT
    MEASURE -->|subprocess| PING
    SERVER -->|JSON response| API_CLIENT
    API_CLIENT --> APP
    APP --> VIZ
    APP --> UI
```

### Project File Structure

```
cn_project/
├── app.py                  # FastAPI server + API endpoints
├── measurement.py          # Traceroute & ping measurement engine
├── attribution.py          # Bottleneck classification & health scoring
├── recommender.py          # Rule-based recommendation engine
├── requirements.txt        # Python dependencies (fastapi, uvicorn)
└── static/                 # Frontend dashboard
    ├── index.html           # Dashboard HTML structure
    ├── css/
    │   └── styles.css       # Design system (dark glassmorphism theme)
    └── js/
        ├── api.js           # Backend API client
        ├── visualization.js # SVG network path renderer
        └── app.js           # UI orchestration & state management
```

---

## 3. Phase 1 — Current Implementation (COMPLETED ✅)

### 3.1 Measurement Engine ([measurement.py](file:///c:/Users/LENOVO/Desktop/cn_project/measurement.py))

The measurement module is the data collection layer. It wraps the OS-level `tracert` (Windows) / `traceroute` (Linux) command and parses the output into structured data.

#### How Traceroute Works (Network Concept)

Traceroute exploits the **TTL (Time-To-Live)** field in IP packets:

```
1. Send packet with TTL=1  → First router decrements TTL to 0 → Sends back ICMP "Time Exceeded"
2. Send packet with TTL=2  → Second router does the same
3. Send packet with TTL=3  → Third router...
...
N. Send packet with TTL=N  → Destination reached → Sends back ICMP "Echo Reply"
```

Each hop sends 3 probe packets, giving us 3 RTT measurements per hop.

#### Data Flow

```mermaid
sequenceDiagram
    participant App as app.py
    participant Meas as measurement.py
    participant OS as tracert (OS)

    App->>Meas: run_traceroute("google.com")
    Meas->>OS: subprocess: tracert -d -h 30 -w 3000 google.com
    OS-->>Meas: Raw text output (13 lines of hop data)
    Meas->>Meas: _parse_windows_tracert(output)
    Note over Meas: Regex extracts: hop#, RTT1, RTT2, RTT3, IP
    Meas->>Meas: _compute_deltas(hops)
    Note over Meas: Delta[i] = avg_rtt[i] - avg_rtt[i-1]
    Meas-->>App: TraceResult (list of HopResult objects)
```

#### Parsing Logic

The parser handles both IPv4 and IPv6 addresses. For each line of tracert output:

```
  3   297 ms     *      114 ms  fc00:0:2:332::1
  │    │         │        │      │
  │    RTT1     timeout  RTT3   IP address (IPv4 or IPv6)
  hop number
```

**Regex pattern** (line 80-85 of measurement.py):
```python
r'\s*(\d+)\s+'        # Hop number
r'([<\d]+\s*ms|\*)\s+' # RTT 1 (or * for timeout)
r'([<\d]+\s*ms|\*)\s+' # RTT 2
r'([<\d]+\s*ms|\*)\s+' # RTT 3
r'(.+)$'              # IP address or "Request timed out"
```

#### Key Computations

| Metric | Formula | Purpose |
|--------|---------|---------|
| **avg_rtt** | `mean(RTT1, RTT2, RTT3)` | Average round-trip time to this hop |
| **jitter** | `stdev(RTT1, RTT2, RTT3)` | Variability — high jitter = unstable link |
| **packet_loss** | `(timeouts / 3) × 100%` | What % of probes got no response |
| **latency_delta** | `avg_rtt[i] - avg_rtt[i-1]` | **The key metric** — how much latency THIS hop adds |

#### Worked Example (From Actual Run)

```
Raw tracert output:
  1     2 ms     2 ms     2 ms  2401:4900:bd2f:cf2e::50
  2     *        *        *     Request timed out.
  3   297 ms     *      114 ms  fc00:0:2:332::1

Parsed HopResult for Hop 3:
  hop_number: 3
  ip_address: "fc00:0:2:332::1"
  rtts: [297.0, 114.0]        ← * excluded
  avg_rtt: 205.5 ms           ← mean(297, 114)
  jitter: 129.4 ms            ← stdev(297, 114)
  packet_loss: 33.3%          ← 1 timeout out of 3
  latency_delta: 203.5 ms     ← 205.5 - 2.0 (hop 1's avg)
```

> [!IMPORTANT]
> The **latency_delta** is the most critical metric. It isolates how much delay a specific hop contributes, independent of accumulated delay from previous hops.

---

### 3.2 Bottleneck Attribution ([attribution.py](file:///c:/Users/LENOVO/Desktop/cn_project/attribution.py))

The attribution module takes the parsed hop data and answers: **"WHERE is the bottleneck, HOW bad is it, and WHAT kind of network segment is it?"**

#### Network Segment Classification

Each hop is classified by its position in the path:

```
Hop 1        → LOCAL       (Your device → Router/AP)
Hop 2-3      → GATEWAY     (Router → Campus or ISP gateway)
Hop 4-7      → ISP         (ISP internal routing)
Hop 8+       → INTERNET    (Backbone, CDN, remote servers)
```

> [!NOTE]
> This mapping is a heuristic based on typical network topologies. In practice, the exact boundaries vary by network. The key insight is that **the user's ability to take action decreases as hop number increases**.

#### Bottleneck Detection Algorithm

```python
# Step 1: Filter out timed-out hops (no data to analyze)
valid_hops = [h for h in hops if h.latency_delta is not None and not h.timed_out]

# Step 2: Sort by latency_delta (descending)
sorted_hops = sorted(valid_hops, key=lambda h: h.latency_delta, reverse=True)

# Step 3: Primary bottleneck = hop with LARGEST latency delta
primary_bottleneck = sorted_hops[0]

# Step 4: Secondary bottlenecks = next 2 highest (if significant)
secondary = [h for h in sorted_hops[1:3] if h.latency_delta >= 5ms]
```

#### Severity Classification

| Severity | Latency Delta Threshold | Meaning |
|----------|------------------------|---------|
| **CRITICAL** | ≥ 100ms | Severe congestion, major impact |
| **HIGH** | ≥ 50ms | Noticeable degradation |
| **MODERATE** | ≥ 20ms | Mild impact, worth addressing |
| **LOW** | < 20ms | Minimal impact |

#### Health Score Algorithm

The health score (0-100) is a weighted composite:

```python
score = 100

# Penalty for total end-to-end latency
if total_latency > 200ms:  score -= 40
elif total_latency > 100ms: score -= 25
elif total_latency > 50ms:  score -= 10

# Penalty for packet loss
if max_packet_loss > 20%:  score -= 30
elif max_packet_loss > 5%:  score -= 15
elif max_packet_loss > 0%:  score -= 5

# Penalty for bottleneck severity
severity_penalties = {CRITICAL: -25, HIGH: -15, MODERATE: -5, LOW: 0}
score += severity_penalties[bottleneck_severity]

# Final mapping
score >= 80 → GOOD
score >= 60 → FAIR
score >= 35 → POOR
score < 35  → CRITICAL
```

#### Output Structure

```json
{
  "bottleneck": {
    "hop_number": 3,
    "ip_address": "fc00:0:2:332::1",
    "category": "GATEWAY",
    "category_label": "Campus/LAN Gateway",
    "latency_delta": 138.5,
    "severity": "CRITICAL",
    "contribution_pct": 72.3
  },
  "health_score": 20,
  "network_health": "CRITICAL",
  "total_latency": 191.67
}
```

---

### 3.3 Recommendation Engine ([recommender.py](file:///c:/Users/LENOVO/Desktop/cn_project/recommender.py))

The recommendation engine is the **novel contribution** of this project. It maps bottleneck attribution to actionable user advice using a rule-based decision system.

#### Decision Logic

```mermaid
graph TD
    A["Bottleneck Category?"] --> B["LOCAL (Hop 1)"]
    A --> C["GATEWAY (Hop 2-3)"]
    A --> D["ISP (Hop 4-7)"]
    A --> E["INTERNET (Hop 8+)"]

    B --> B1["Switch to 5GHz Wi-Fi"]
    B --> B2["Move closer to AP"]
    B --> B3["Use Ethernet"]
    B --> B4["Disconnect unused devices"]

    C --> C1["Avoid peak hours"]
    C --> C2["Try different SSID"]
    C --> C3["Use VPN"]
    C --> C4["Switch DNS"]

    D --> D1["Schedule off-peak downloads"]
    D --> D2["Try different DNS"]
    D --> D3["Use CDN-aware tools"]

    E --> E1["Use closer server region"]
    E --> E2["Enable QUIC/HTTP3"]
    E --> E3["Outside your control"]

    style B fill:#0ea5e9,color:#fff
    style C fill:#8b5cf6,color:#fff
    style D fill:#f59e0b,color:#000
    style E fill:#64748b,color:#fff
```

#### Severity-Based Filtering

Not all recommendations are shown in every situation:

| Bottleneck Severity | Recommendations Shown |
|--------------------|-----------------------|
| CRITICAL / HIGH | All (HIGH + MEDIUM + LOW priority) |
| MODERATE | HIGH + MEDIUM priority only |
| LOW | HIGH priority only |

#### Fixability Indicator

```python
can_fix = category in ('LOCAL', 'GATEWAY')
# LOCAL and GATEWAY issues → user CAN take direct action
# ISP and INTERNET issues → limited control, workarounds only
```

This drives the green "✓ You Can Fix This" or amber "Limited Control" badge on the dashboard.

#### Packet Loss Warnings

Independent of bottleneck category, the engine checks for packet loss:
- **> 5%**: Warning about real-time app degradation
- **> 20%**: Critical alert about near-unusable network

---

### 3.4 API Server ([app.py](file:///c:/Users/LENOVO/Desktop/cn_project/app.py))

FastAPI backend that orchestrates the pipeline and serves the frontend.

#### Endpoints

| Method | Endpoint | Purpose | Request Body |
|--------|----------|---------|-------------|
| `GET` | `/api/health` | Health check | — |
| `POST` | `/api/analyze` | **Full pipeline** (trace → attribute → recommend) | `{ "target": "google.com", "max_hops": 30 }` |
| `POST` | `/api/trace` | Traceroute only | `{ "target": "google.com" }` |
| `POST` | `/api/ping` | Ping a specific IP | `{ "ip": "8.8.8.8" }` |
| `GET` | `/` | Serve dashboard HTML | — |

#### Full Pipeline Flow (`POST /api/analyze`)

```python
async def full_analysis(req):
    # Step 1: MEASURE — Run traceroute, parse output
    trace = await run_traceroute(req.target)
    
    # Step 2: ATTRIBUTE — Classify bottleneck
    attribution = classify_bottleneck(trace.hops)
    
    # Step 3: RECOMMEND — Generate actionable advice
    recommendations = generate_recommendations(attribution)
    
    return { trace, attribution, recommendations }
```

#### Input Validation

Target inputs are validated with a regex whitelist (`^[a-zA-Z0-9._\-]+$`) to prevent command injection, since we pass the target to a subprocess shell command.

---

### 3.5 Frontend Dashboard

#### Component Architecture

| File | Responsibility |
|------|---------------|
| [index.html](file:///c:/Users/LENOVO/Desktop/cn_project/static/index.html) | Semantic HTML structure with sections for each UI state |
| [styles.css](file:///c:/Users/LENOVO/Desktop/cn_project/static/css/styles.css) | Design system: CSS variables, glassmorphism, animations |
| [api.js](file:///c:/Users/LENOVO/Desktop/cn_project/static/js/api.js) | Thin fetch wrapper for backend API calls |
| [visualization.js](file:///c:/Users/LENOVO/Desktop/cn_project/static/js/visualization.js) | SVG-based network path renderer |
| [app.js](file:///c:/Users/LENOVO/Desktop/cn_project/static/js/app.js) | UI state machine, DOM updates, event handlers |

#### UI State Machine

```mermaid
stateDiagram-v2
    [*] --> Idle: Page Load
    Idle --> Loading: Click "Analyze"
    Loading --> Results: Analysis Complete
    Loading --> Error: Analysis Failed
    Results --> Loading: New Analysis
    Error --> Idle: "Try Again"
```

#### Network Path Visualization

The SVG visualization renders each hop as a color-coded circular node:

```
[You] ──── [Hop 1] ──── [Hop 2] ──── [⚠ Hop 3] ──── [Hop 4] ──── ... ──── [Target]
 cyan      green       gray/✕       RED (pulse)      green
```

- **Node color** = based on `latency_delta` (green < 5ms, yellow < 50ms, red ≥ 100ms)
- **Bottleneck node** = enlarged with pulsing ring animation
- **Timed-out hops** = displayed as ✕ with gray color
- **Labels** = show RTT in ms inside node, truncated IP below
- **Connection lines** = color matches the next hop's delta, with breathing opacity animation

#### Health Score Ring

An SVG `<circle>` with `stroke-dashoffset` animation:
- The ring fills proportionally to the score (0-100)
- Color transitions: green (≥80) → amber (≥60) → red (≥35) → dark red (<35)
- Score number animates from 0 to final value with ease-out cubic easing

---

## 4. Phase 2 — Historical Logging & Pattern Detection (PLANNED)

### Goal
Run probes in the background at regular intervals, store results in SQLite, and detect recurring congestion patterns.

### New Components

#### 4.1 Database Schema

```sql
-- Store each probe run
CREATE TABLE probe_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    target      TEXT NOT NULL,
    timestamp   DATETIME DEFAULT CURRENT_TIMESTAMP,
    total_hops  INTEGER,
    total_latency REAL,
    health_score INTEGER,
    bottleneck_hop INTEGER,
    bottleneck_category TEXT,
    bottleneck_severity TEXT
);

-- Store per-hop data for each run
CREATE TABLE hop_data (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      INTEGER REFERENCES probe_runs(id),
    hop_number  INTEGER,
    ip_address  TEXT,
    avg_rtt     REAL,
    min_rtt     REAL,
    max_rtt     REAL,
    jitter      REAL,
    packet_loss REAL,
    latency_delta REAL,
    category    TEXT
);

-- Aggregated hourly stats for pattern detection
CREATE TABLE hourly_stats (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    target      TEXT,
    hour_of_day INTEGER,  -- 0-23
    day_of_week INTEGER,  -- 0=Monday, 6=Sunday
    avg_latency REAL,
    avg_health_score REAL,
    congestion_count INTEGER,  -- times health < 60
    sample_count INTEGER
);
```

#### 4.2 Background Scheduler

```python
# New file: scheduler.py
import asyncio
from measurement import run_traceroute
from attribution import classify_bottleneck
from database import store_probe_result

async def background_probe(target: str, interval_minutes: int = 5):
    """Run probes every N minutes and store results."""
    while True:
        trace = await run_traceroute(target)
        attribution = classify_bottleneck(trace.hops)
        await store_probe_result(target, trace, attribution)
        await asyncio.sleep(interval_minutes * 60)
```

#### 4.3 New API Endpoints

| Method | Endpoint | Purpose |
|--------|----------|---------|
| `POST` | `/api/monitor/start` | Start background monitoring for a target |
| `POST` | `/api/monitor/stop` | Stop background monitoring |
| `GET` | `/api/history/{target}` | Get historical probe data |
| `GET` | `/api/patterns/{target}` | Get detected congestion patterns |

#### 4.4 Pattern Detection Algorithm

```python
def detect_patterns(target: str, days: int = 7):
    """Analyze stored data for recurring congestion windows."""
    
    # Query hourly averages grouped by hour-of-day
    hourly_avg = db.query("""
        SELECT hour_of_day, 
               AVG(avg_latency) as avg_lat,
               AVG(avg_health_score) as avg_health,
               SUM(congestion_count) as total_congestion
        FROM hourly_stats 
        WHERE target = ? AND sample_count > 3
        GROUP BY hour_of_day
    """, target)
    
    # Find peak congestion hours (health < 60)
    peak_hours = [h for h in hourly_avg if h.avg_health < 60]
    
    # Find best hours (health > 80)
    best_hours = [h for h in hourly_avg if h.avg_health > 80]
    
    return {
        'peak_congestion_hours': peak_hours,
        'best_hours': best_hours,
        'recommendation': f"Best time for downloads: {format_hours(best_hours)}"
    }
```

---

## 5. Phase 3 — Congestion Heatmap (PLANNED)

### Goal
Visualize congestion patterns as a time-of-day × day-of-week heatmap, giving users a visual "congestion calendar."

### Heatmap Design

```
         Mon   Tue   Wed   Thu   Fri   Sat   Sun
 6 AM    🟢    🟢    🟢    🟢    🟢    🟢    🟢
 8 AM    🟡    🟡    🟡    🟡    🟡    🟢    🟢
10 AM    🔴    🔴    🟠    🔴    🟠    🟢    🟡
12 PM    🔴    🟠    🔴    🟠    🔴    🟡    🟡
 2 PM    🟠    🟠    🟠    🟠    🟠    🟢    🟢
 4 PM    🟡    🟡    🟡    🟡    🟡    🟢    🟡
 6 PM    🔴    🔴    🔴    🔴    🔴    🟠    🔴
 8 PM    🔴    🔴    🔴    🔴    🟠    🟠    🔴
10 PM    🟡    🟡    🟡    🟡    🟡    🟡    🟡
12 AM    🟢    🟢    🟢    🟢    🟢    🟢    🟢
```

### Implementation

- **Frontend**: HTML5 Canvas or SVG grid with color interpolation
- **Data source**: `hourly_stats` table from Phase 2
- **Color scale**: Health score mapped to green (80+) → yellow (60-80) → red (<35)
- **Interaction**: Hover on a cell to see exact stats, click to run a probe at that time

### New Dashboard Section

A new "Congestion Calendar" card will be added below the recommendations panel, showing the weekly heatmap with a summary:

> *"Your campus gateway is congested every weekday between 10am-1pm and 6-9pm. Best time for large downloads: weekday mornings before 8am or after 11pm."*

---

## 6. Phase 4 — Predictive Scheduling Engine (PLANNED)

### Goal
Use historical data to predict future congestion and give time-specific advice like "Schedule your 2GB download for 11:30 PM tonight."

### Prediction Approach

Since we'll only have days (not months) of data, we use **simple statistical methods**, not ML:

```python
def predict_best_window(target: str, duration_minutes: int = 30):
    """Find the best upcoming time window for heavy network use."""
    
    # Get hourly health scores for this day-of-week
    current_dow = datetime.now().weekday()
    current_hour = datetime.now().hour
    
    # Query average health by hour for this day-of-week
    hourly_health = db.query("""
        SELECT hour_of_day, AVG(avg_health_score) as predicted_health
        FROM hourly_stats
        WHERE target = ? AND day_of_week = ?
        GROUP BY hour_of_day
        ORDER BY hour_of_day
    """, target, current_dow)
    
    # Find the next window with health > 75
    for hour_data in hourly_health:
        if hour_data.hour >= current_hour and hour_data.predicted_health > 75:
            return {
                'recommended_time': f"{hour_data.hour}:00",
                'predicted_health': hour_data.predicted_health,
                'confidence': 'HIGH' if sample_count > 7 else 'MEDIUM'
            }
```

### New Dashboard Feature: "Best Time To..." Widget

```
┌─────────────────────────────────────────┐
│  🕐  Best Time For Heavy Tasks          │
│                                         │
│  ⬇️  Large Downloads   → Tonight 11 PM │
│  📹  Video Calls       → Tomorrow 7 AM │
│  🎮  Gaming            → Now (low load) │
│                                         │
│  Based on 5 days of monitoring data     │
│  Confidence: MEDIUM (need more data)    │
└─────────────────────────────────────────┘
```

---

## 7. Technology Stack Summary

| Layer | Technology | Why |
|-------|-----------|-----|
| **Backend** | Python + FastAPI | Async support for subprocess calls, easy API creation |
| **Measurement** | OS subprocess (tracert/ping) | No extra dependencies, works without admin on most setups |
| **Database** | SQLite (Phase 2+) | Zero-config, file-based, perfect for local tool |
| **Frontend** | Vanilla HTML/CSS/JS | No build step, fast iteration, full control |
| **Visualization** | SVG (inline) | Scalable, animatable, no library dependency |
| **Charts** | Chart.js (Phase 2+) | Lightweight, good for time-series |
| **Server** | Uvicorn | Fast ASGI server for FastAPI |

---

## 8. Running The Project

### Prerequisites
- Python 3.8+
- pip

### Setup & Launch

```bash
# Install dependencies
pip install -r requirements.txt

# Start the server
python app.py

# Open dashboard
# → http://127.0.0.1:8000
```

### Verification

To verify accuracy, compare NetPulse output against raw tracert:

```bash
# Run raw tracert
tracert -d google.com

# Compare hop count, RTTs, and bottleneck location
# with NetPulse dashboard results
```

---

## 9. Team Task Distribution (6 People, 5 Days)

| Person | Phase 1 (Day 1-2) | Phase 2 (Day 2-3) | Phase 3-4 (Day 3-4) | Day 5 |
|--------|-------------------|-------------------|---------------------|-------|
| **P1** | Measurement engine | Background scheduler | Pattern detection | Demo prep |
| **P2** | Measurement engine | SQLite integration | Prediction algorithm | Demo prep |
| **P3** | Attribution logic | API endpoints for history | Heatmap visualization | Report |
| **P4** | Recommendation engine | — | "Best Time" widget | Report |
| **P5** | Dashboard frontend | Dashboard: history charts | Dashboard: heatmap | Presentation |
| **P6** | Dashboard frontend | Testing & validation | Testing & edge cases | Presentation |
