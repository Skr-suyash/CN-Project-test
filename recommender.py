"""
Recommendation Engine
Maps bottleneck attribution to actionable user advice.
"""

from typing import List, Optional


# ─── Recommendation Database ───────────────────────────────────────────────────

RECOMMENDATIONS = {
    'LOCAL': {
        'icon': '📡',
        'actions': [
            {
                'priority': 'HIGH',
                'title': 'Switch to 5GHz Wi-Fi Band',
                'detail': 'Your device-to-router link is the bottleneck. 5GHz offers less interference and higher throughput than 2.4GHz. Look for SSIDs ending in "_5G" or "_5GHz".',
                'type': 'immediate',
                'icon': '📶'
            },
            {
                'priority': 'HIGH',
                'title': 'Move Closer to Your Access Point',
                'detail': 'Wi-Fi signal degrades with distance and walls. Try moving within line-of-sight of your router or access point.',
                'type': 'immediate',
                'icon': '🚶'
            },
            {
                'priority': 'MEDIUM',
                'title': 'Use a Wired (Ethernet) Connection',
                'detail': 'If available, plug in an Ethernet cable. Wired connections eliminate Wi-Fi interference entirely and reduce latency by 5-20ms.',
                'type': 'immediate',
                'icon': '🔌'
            },
            {
                'priority': 'MEDIUM',
                'title': 'Disconnect Unused Devices',
                'detail': 'Other devices on your network compete for bandwidth. Disconnect or pause devices not in active use.',
                'type': 'immediate',
                'icon': '📱'
            },
            {
                'priority': 'LOW',
                'title': 'Check for Background Downloads',
                'detail': 'OS updates, cloud sync (OneDrive, Google Drive), and streaming services consume bandwidth silently. Pause them during important tasks.',
                'type': 'immediate',
                'icon': '⬇️'
            },
        ]
    },
    'GATEWAY': {
        'icon': '🏢',
        'actions': [
            {
                'priority': 'HIGH',
                'title': 'Avoid Peak Usage Hours',
                'detail': 'Campus/LAN gateway congestion typically peaks during 10am-2pm and 6pm-9pm. Schedule heavy downloads for off-peak hours (late night or early morning).',
                'type': 'scheduling',
                'icon': '🕐'
            },
            {
                'priority': 'HIGH',
                'title': 'Try a Different Network/SSID',
                'detail': 'If multiple Wi-Fi networks are available (e.g., different buildings, guest vs. main), try connecting to a less congested one.',
                'type': 'immediate',
                'icon': '🔄'
            },
            {
                'priority': 'MEDIUM',
                'title': 'Use a VPN to Bypass Local Throttling',
                'detail': 'Some campus networks throttle specific traffic types. A VPN encrypts your traffic, preventing deep packet inspection throttling.',
                'type': 'immediate',
                'icon': '🔒'
            },
            {
                'priority': 'MEDIUM',
                'title': 'Switch to Google DNS (8.8.8.8)',
                'detail': 'Campus DNS servers are often overloaded. Manually set your DNS to 8.8.8.8 (Google) or 1.1.1.1 (Cloudflare) for faster lookups.',
                'type': 'config',
                'icon': '🌐'
            },
            {
                'priority': 'LOW',
                'title': 'Report to Network Admin',
                'detail': 'Persistent gateway congestion may indicate infrastructure issues. Report to your campus IT help desk with this analysis.',
                'type': 'escalation',
                'icon': '📧'
            },
        ]
    },
    'ISP': {
        'icon': '🏗️',
        'actions': [
            {
                'priority': 'HIGH',
                'title': 'Schedule Downloads for Off-Peak',
                'detail': 'ISP congestion follows predictable patterns. Run large downloads/updates between 11pm-7am when ISP load is minimal.',
                'type': 'scheduling',
                'icon': '🌙'
            },
            {
                'priority': 'MEDIUM',
                'title': 'Try a Different DNS Provider',
                'detail': 'Your ISP\'s DNS may add unnecessary latency. Switch to: Google DNS (8.8.8.8), Cloudflare (1.1.1.1), or OpenDNS (208.67.222.222).',
                'type': 'config',
                'icon': '🌐'
            },
            {
                'priority': 'MEDIUM',
                'title': 'Use a CDN-Aware Download Manager',
                'detail': 'Download managers can pick closer CDN mirrors and resume interrupted transfers, working around ISP bottlenecks.',
                'type': 'tool',
                'icon': '⚡'
            },
            {
                'priority': 'LOW',
                'title': 'Consider a VPN with Optimized Routing',
                'detail': 'Some VPNs route traffic through less congested paths, potentially bypassing ISP bottlenecks. Test with different VPN server locations.',
                'type': 'config',
                'icon': '🛡️'
            },
            {
                'priority': 'LOW',
                'title': 'Contact Your ISP',
                'detail': 'If congestion persists at the same ISP hop, it may be a peering issue. ISPs sometimes have dedicated support for routing complaints.',
                'type': 'escalation',
                'icon': '📞'
            },
        ]
    },
    'INTERNET': {
        'icon': '🌍',
        'actions': [
            {
                'priority': 'HIGH',
                'title': 'Use a Closer Server/Region',
                'detail': 'Many services let you choose a server region. Pick one geographically closer to reduce backbone traversal.',
                'type': 'immediate',
                'icon': '📍'
            },
            {
                'priority': 'MEDIUM',
                'title': 'Enable QUIC/HTTP3 if Available',
                'detail': 'QUIC (HTTP/3) handles packet loss better than TCP. Chrome and Firefox support it. Check your browser settings.',
                'type': 'config',
                'icon': '🚀'
            },
            {
                'priority': 'MEDIUM',
                'title': 'Try Off-Peak Hours',
                'detail': 'Internet backbone congestion often correlates with regional peak hours. Try again during different times.',
                'type': 'scheduling',
                'icon': '🕐'
            },
            {
                'priority': 'LOW',
                'title': 'Use a CDN-Optimized Service',
                'detail': 'Services with good CDN coverage (Cloudflare, Akamai) will route you through closer edge nodes automatically.',
                'type': 'info',
                'icon': '☁️'
            },
            {
                'priority': 'LOW',
                'title': 'This Is Largely Outside Your Control',
                'detail': 'Internet backbone congestion involves transit providers and peering agreements. The above steps may help, but this issue often resolves on its own.',
                'type': 'info',
                'icon': 'ℹ️'
            },
        ]
    }
}

# ─── Packet Loss Specific Recommendations ──────────────────────────────────────

PACKET_LOSS_RECOMMENDATIONS = [
    {
        'priority': 'HIGH',
        'title': 'Significant Packet Loss Detected',
        'detail': 'Packet loss above 5% degrades real-time applications (video calls, gaming). Switch to a wired connection if possible, or move closer to your access point.',
        'type': 'immediate',
        'icon': '⚠️',
        'threshold': 5.0
    },
    {
        'priority': 'CRITICAL',
        'title': 'Severe Packet Loss Detected',
        'detail': 'Packet loss above 20% makes the network nearly unusable. This likely indicates hardware failure or severe congestion. Try a completely different network.',
        'type': 'immediate',
        'icon': '🔴',
        'threshold': 20.0
    }
]


def generate_recommendations(attribution_result: dict) -> dict:
    """
    Generate actionable recommendations based on attribution analysis.

    Args:
        attribution_result: Dict from AttributionResult.to_dict()

    Returns:
        Dict with categorized recommendations and a priority action.
    """
    bottleneck = attribution_result.get('bottleneck')
    if not bottleneck:
        return {
            'primary_actions': [],
            'secondary_actions': [],
            'packet_loss_warnings': [],
            'priority_action': None,
            'summary': 'No bottleneck detected — your network path looks healthy!',
            'bottleneck_category': None,
            'can_fix': False
        }

    category = bottleneck['category']
    severity = bottleneck['severity']

    # Get recommendations for this category
    cat_recs = RECOMMENDATIONS.get(category, RECOMMENDATIONS['INTERNET'])
    all_actions = cat_recs['actions']

    # Filter by severity — show more recommendations for worse situations
    if severity in ('CRITICAL', 'HIGH'):
        primary_actions = all_actions  # Show all
    elif severity == 'MODERATE':
        primary_actions = [a for a in all_actions if a['priority'] in ('HIGH', 'MEDIUM')]
    else:
        primary_actions = [a for a in all_actions if a['priority'] == 'HIGH']

    # Secondary recommendations from secondary bottlenecks
    secondary_actions = []
    for sec_bn in attribution_result.get('secondary_bottlenecks', []):
        sec_cat = sec_bn.get('category', 'INTERNET')
        sec_recs = RECOMMENDATIONS.get(sec_cat, RECOMMENDATIONS['INTERNET'])
        top_action = sec_recs['actions'][0] if sec_recs['actions'] else None
        if top_action:
            secondary_actions.append({
                **top_action,
                'for_hop': sec_bn['hop_number'],
                'for_category': sec_cat
            })

    # Packet loss warnings
    loss_warnings = []
    max_loss = max(
        (h.get('packet_loss', 0) for h in attribution_result.get('hop_categories', [])),
        default=0
    )
    for plr in PACKET_LOSS_RECOMMENDATIONS:
        if max_loss >= plr['threshold']:
            loss_warnings.append(plr)

    # Determine if user can fix this
    can_fix = category in ('LOCAL', 'GATEWAY')

    # Priority action (the single most impactful thing to do right now)
    priority_action = primary_actions[0] if primary_actions else None

    # Build summary
    cat_label = bottleneck.get('category_label', category)
    if can_fix:
        summary = f"Congestion at {cat_label} (Hop {bottleneck['hop_number']}). You can take direct action to improve this."
    else:
        summary = f"Congestion at {cat_label} (Hop {bottleneck['hop_number']}). Limited direct control, but workarounds are available."

    return {
        'primary_actions': primary_actions,
        'secondary_actions': secondary_actions,
        'packet_loss_warnings': loss_warnings,
        'priority_action': priority_action,
        'summary': summary,
        'bottleneck_category': category,
        'bottleneck_icon': cat_recs['icon'],
        'can_fix': can_fix,
        'severity': severity
    }
