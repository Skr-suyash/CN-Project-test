"""
Bottleneck Attribution Module
Classifies which network segment is causing congestion based on hop-by-hop latency data.
"""

from typing import List, Optional
from dataclasses import dataclass, asdict


# Hop classification ranges
HOP_CATEGORIES = {
    'LOCAL':    {'range': (1, 1),  'label': 'Local Network',       'desc': 'Your device → Router/Access Point'},
    'GATEWAY':  {'range': (2, 3),  'label': 'Campus/LAN Gateway',  'desc': 'Router → Campus or ISP gateway'},
    'ISP':      {'range': (4, 7),  'label': 'ISP Network',         'desc': 'ISP internal routing infrastructure'},
    'INTERNET': {'range': (8, 99), 'label': 'Internet Backbone',   'desc': 'CDN, backbone, and remote servers'},
}

# Severity thresholds for latency delta (ms)
SEVERITY_THRESHOLDS = {
    'CRITICAL': 100,
    'HIGH':     50,
    'MODERATE':  20,
    'LOW':       5,
}


@dataclass
class BottleneckInfo:
    """Information about a detected bottleneck."""
    hop_number: int
    ip_address: Optional[str]
    category: str
    category_label: str
    category_desc: str
    latency_delta: float
    avg_rtt: float
    severity: str
    packet_loss: float
    contribution_pct: float  # What % of total latency this hop adds

    def to_dict(self):
        return asdict(self)


@dataclass
class AttributionResult:
    """Full attribution analysis result."""
    bottleneck: Optional[BottleneckInfo]
    secondary_bottlenecks: List[BottleneckInfo]
    hop_categories: List[dict]  # Each hop with its category
    total_latency: float
    network_health: str  # GOOD, FAIR, POOR, CRITICAL
    health_score: int  # 0-100
    summary: str

    def to_dict(self):
        return {
            'bottleneck': self.bottleneck.to_dict() if self.bottleneck else None,
            'secondary_bottlenecks': [b.to_dict() for b in self.secondary_bottlenecks],
            'hop_categories': self.hop_categories,
            'total_latency': self.total_latency,
            'network_health': self.network_health,
            'health_score': self.health_score,
            'summary': self.summary
        }


def _get_category(hop_number: int) -> tuple:
    """Get the category for a hop number."""
    for cat_key, cat_info in HOP_CATEGORIES.items():
        low, high = cat_info['range']
        if low <= hop_number <= high:
            return cat_key, cat_info['label'], cat_info['desc']
    return 'INTERNET', HOP_CATEGORIES['INTERNET']['label'], HOP_CATEGORIES['INTERNET']['desc']


def _get_severity(delta: float) -> str:
    """Classify the severity based on latency delta."""
    if delta >= SEVERITY_THRESHOLDS['CRITICAL']:
        return 'CRITICAL'
    elif delta >= SEVERITY_THRESHOLDS['HIGH']:
        return 'HIGH'
    elif delta >= SEVERITY_THRESHOLDS['MODERATE']:
        return 'MODERATE'
    else:
        return 'LOW'


def _compute_health(total_latency: float, max_loss: float, bottleneck_severity: str) -> tuple:
    """Compute overall network health score and label."""
    score = 100

    # Penalize for total latency
    if total_latency > 200:
        score -= 40
    elif total_latency > 100:
        score -= 25
    elif total_latency > 50:
        score -= 10

    # Penalize for packet loss
    if max_loss > 20:
        score -= 30
    elif max_loss > 5:
        score -= 15
    elif max_loss > 0:
        score -= 5

    # Penalize for bottleneck severity
    severity_penalty = {'CRITICAL': 25, 'HIGH': 15, 'MODERATE': 5, 'LOW': 0}
    score -= severity_penalty.get(bottleneck_severity, 0)

    score = max(0, min(100, score))

    if score >= 80:
        label = 'GOOD'
    elif score >= 60:
        label = 'FAIR'
    elif score >= 35:
        label = 'POOR'
    else:
        label = 'CRITICAL'

    return score, label


def classify_bottleneck(hops_data: List[dict]) -> AttributionResult:
    """
    Analyze hop data and identify the bottleneck.

    Args:
        hops_data: List of hop dicts from TraceResult.to_dict()['hops']

    Returns:
        AttributionResult with bottleneck info and recommendations context.
    """
    if not hops_data:
        return AttributionResult(
            bottleneck=None,
            secondary_bottlenecks=[],
            hop_categories=[],
            total_latency=0,
            network_health='UNKNOWN',
            health_score=0,
            summary='No hop data available for analysis.'
        )

    # Annotate each hop with its category
    hop_categories = []
    valid_hops = []

    for hop in hops_data:
        cat_key, cat_label, cat_desc = _get_category(hop['hop_number'])
        annotated = {
            **hop,
            'category': cat_key,
            'category_label': cat_label,
            'category_desc': cat_desc
        }
        hop_categories.append(annotated)
        if hop.get('latency_delta') is not None and not hop.get('timed_out'):
            valid_hops.append(annotated)

    # Find total latency (last hop with a valid avg_rtt)
    total_latency = 0
    for hop in reversed(hops_data):
        if hop.get('avg_rtt') is not None:
            total_latency = hop['avg_rtt']
            break

    # Sort by latency delta to find bottlenecks
    sorted_hops = sorted(valid_hops, key=lambda h: h.get('latency_delta', 0), reverse=True)

    max_loss = max((h.get('packet_loss', 0) for h in hops_data), default=0)

    if not sorted_hops:
        return AttributionResult(
            bottleneck=None,
            secondary_bottlenecks=[],
            hop_categories=hop_categories,
            total_latency=total_latency,
            network_health='UNKNOWN',
            health_score=50,
            summary='Could not determine bottleneck — all hops timed out.'
        )

    # Primary bottleneck = hop with largest latency delta
    primary = sorted_hops[0]
    primary_delta = primary.get('latency_delta', 0)
    primary_severity = _get_severity(primary_delta)
    contribution = round((primary_delta / total_latency) * 100, 1) if total_latency > 0 else 0

    bottleneck = BottleneckInfo(
        hop_number=primary['hop_number'],
        ip_address=primary.get('ip_address'),
        category=primary['category'],
        category_label=primary['category_label'],
        category_desc=primary['category_desc'],
        latency_delta=primary_delta,
        avg_rtt=primary.get('avg_rtt', 0),
        severity=primary_severity,
        packet_loss=primary.get('packet_loss', 0),
        contribution_pct=contribution
    )

    # Secondary bottlenecks (next 2 highest deltas, if significant)
    secondary = []
    for hop in sorted_hops[1:3]:
        delta = hop.get('latency_delta', 0)
        if delta >= SEVERITY_THRESHOLDS['LOW']:
            sec_severity = _get_severity(delta)
            sec_contrib = round((delta / total_latency) * 100, 1) if total_latency > 0 else 0
            secondary.append(BottleneckInfo(
                hop_number=hop['hop_number'],
                ip_address=hop.get('ip_address'),
                category=hop['category'],
                category_label=hop['category_label'],
                category_desc=hop['category_desc'],
                latency_delta=delta,
                avg_rtt=hop.get('avg_rtt', 0),
                severity=sec_severity,
                packet_loss=hop.get('packet_loss', 0),
                contribution_pct=sec_contrib
            ))

    health_score, health_label = _compute_health(total_latency, max_loss, primary_severity)

    # Generate summary
    summary = (
        f"Primary bottleneck detected at Hop {bottleneck.hop_number} "
        f"({bottleneck.category_label}) adding {bottleneck.latency_delta}ms "
        f"({bottleneck.contribution_pct}% of total latency). "
        f"Severity: {bottleneck.severity}. "
        f"Overall network health: {health_label} ({health_score}/100)."
    )

    return AttributionResult(
        bottleneck=bottleneck,
        secondary_bottlenecks=secondary,
        hop_categories=hop_categories,
        total_latency=round(total_latency, 2),
        network_health=health_label,
        health_score=health_score,
        summary=summary
    )
