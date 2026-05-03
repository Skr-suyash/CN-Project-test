"""
NetPulse — Network Congestion Analyzer API
FastAPI backend serving measurement, attribution, and recommendation endpoints.
"""

import os
import re
import asyncio
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, field_validator
from measurement import run_traceroute, ping_hop
from attribution import classify_bottleneck
from recommender import generate_recommendations
from diagnostics import (
    compare_dns_providers, get_wifi_diagnostics,
    estimate_bandwidth, detect_throttling
)


app = FastAPI(title="NetPulse", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent / "static"


# ─── Request / Response Models ─────────────────────────────────────────────────

class AnalyzeRequest(BaseModel):
    target: str
    max_hops: int = 30

    @field_validator('target')
    @classmethod
    def validate_target(cls, v):
        v = v.strip()
        if not v:
            raise ValueError('Target cannot be empty')
        # Basic safety check — only allow hostnames and IPs
        if not re.match(r'^[a-zA-Z0-9._\-]+$', v):
            raise ValueError('Invalid target format')
        return v


class PingRequest(BaseModel):
    ip: str


# ─── API Endpoints ─────────────────────────────────────────────────────────────

@app.get("/api/health")
async def health_check():
    return {"status": "ok", "service": "NetPulse"}


@app.post("/api/trace")
async def trace_route(req: AnalyzeRequest):
    """Run traceroute only and return raw hop data."""
    result = await run_traceroute(req.target, max_hops=req.max_hops)
    if result.error:
        raise HTTPException(status_code=500, detail=result.error)
    return result.to_dict()


@app.post("/api/analyze")
async def full_analysis(req: AnalyzeRequest):
    """
    Full pipeline: Traceroute + Diagnostics → Attribution → Recommendations.
    Runs traceroute, Wi-Fi diagnostics, and DNS comparison CONCURRENTLY.
    """
    # Step 1: Run measurements in parallel
    trace_task = run_traceroute(req.target, max_hops=req.max_hops)
    wifi_task = get_wifi_diagnostics()
    dns_task = compare_dns_providers(req.target)

    trace, wifi_info, dns_info = await asyncio.gather(
        trace_task, wifi_task, dns_task
    )

    if trace.error:
        raise HTTPException(status_code=500, detail=trace.error)

    trace_data = trace.to_dict()

    # Step 2: Attribute bottleneck
    attribution = classify_bottleneck(trace_data['hops'])
    attr_data = attribution.to_dict()

    # Step 3: Generate recommendations (merge Wi-Fi and DNS recs)
    recommendations = generate_recommendations(attr_data)

    # Inject Wi-Fi recommendations into primary actions
    if wifi_info.recommendations:
        for wr in wifi_info.recommendations:
            recommendations['primary_actions'].insert(0, wr)

    # Inject DNS recommendation
    if dns_info.get('recommendation') and dns_info['recommendation'].get('impact') != 'NONE':
        dns_rec = dns_info['recommendation']
        recommendations['primary_actions'].append({
            'icon': '🌐', 'priority': dns_rec.get('impact', 'MEDIUM'),
            'title': dns_rec['action'],
            'detail': dns_rec['improvement']
        })

    return {
        'trace': trace_data,
        'attribution': attr_data,
        'recommendations': recommendations,
        'wifi': wifi_info.to_dict(),
        'dns': dns_info
    }


@app.post("/api/ping")
async def ping_target(req: PingRequest):
    """Ping a specific IP for detailed latency stats."""
    result = await ping_hop(req.ip)
    return result


@app.post("/api/bandwidth")
async def bandwidth_test():
    """Run a bandwidth estimation test (downloads small file from CDN)."""
    result = await asyncio.get_event_loop().run_in_executor(None, _run_bandwidth)
    return result


def _run_bandwidth():
    import asyncio as _aio
    loop = _aio.new_event_loop()
    try:
        return loop.run_until_complete(estimate_bandwidth())
    finally:
        loop.close()


@app.post("/api/throttling")
async def throttling_test(req: AnalyzeRequest):
    """Detect protocol-based throttling by comparing ICMP vs TCP latency."""
    result = await detect_throttling(req.target)
    return result


# ─── Serve Frontend ────────────────────────────────────────────────────────────

# Serve static assets (CSS, JS)
if STATIC_DIR.exists():
    app.mount("/css", StaticFiles(directory=str(STATIC_DIR / "css")), name="css")
    app.mount("/js", StaticFiles(directory=str(STATIC_DIR / "js")), name="js")

    @app.get("/")
    async def serve_index():
        return FileResponse(str(STATIC_DIR / "index.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")
