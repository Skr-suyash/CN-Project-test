/**
 * NetPulse — Network Path Visualization
 * Draws an SVG-based hop-by-hop network path with color coding.
 */

const VIZ_CONFIG = {
    nodeRadius: 18,
    nodeSpacing: 95,
    height: 140,
    paddingX: 50,
    paddingY: 30,
    lineWidth: 3,
    colors: {
        low: '#22c55e',
        moderate: '#f59e0b',
        high: '#ef4444',
        critical: '#dc2626',
        timeout: '#475569',
        line: '#1e293b',
        lineActive: '#334155',
        text: '#94a3b8',
        textBright: '#f1f5f9'
    }
};

function getDeltaColor(delta) {
    if (delta === null || delta === undefined) return VIZ_CONFIG.colors.timeout;
    if (delta < 5) return VIZ_CONFIG.colors.low;
    if (delta < 20) return '#4ade80';
    if (delta < 50) return VIZ_CONFIG.colors.moderate;
    if (delta < 100) return VIZ_CONFIG.colors.high;
    return VIZ_CONFIG.colors.critical;
}

function getSeverityColor(severity) {
    const map = {
        'LOW': VIZ_CONFIG.colors.low,
        'MODERATE': VIZ_CONFIG.colors.moderate,
        'HIGH': VIZ_CONFIG.colors.high,
        'CRITICAL': VIZ_CONFIG.colors.critical
    };
    return map[severity] || VIZ_CONFIG.colors.text;
}

function renderNetworkPath(container, hops, bottleneckHop) {
    if (!hops || hops.length === 0) {
        container.innerHTML = '<p style="color: var(--text-muted); text-align: center; padding: 2rem;">No hop data to visualize.</p>';
        return;
    }

    const nodeCount = hops.length + 1; // +1 for "You" node at start
    const totalWidth = Math.max(
        container.clientWidth,
        (nodeCount) * VIZ_CONFIG.nodeSpacing + VIZ_CONFIG.paddingX * 2
    );
    const { height, paddingX, paddingY, nodeRadius, nodeSpacing } = VIZ_CONFIG;

    const cy = height / 2;
    const startX = paddingX + nodeRadius;

    // Build SVG
    let svg = `<svg class="path-svg" viewBox="0 0 ${totalWidth} ${height}" width="${totalWidth}" height="${height}" xmlns="http://www.w3.org/2000/svg">`;

    // Defs for glow filters and gradients
    svg += `
    <defs>
        <filter id="glow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur in="SourceGraphic" stdDeviation="4" result="blur"/>
            <feComposite in="SourceGraphic" in2="blur" operator="over"/>
        </filter>
        <filter id="bottleneckGlow" x="-80%" y="-80%" width="260%" height="260%">
            <feGaussianBlur in="SourceGraphic" stdDeviation="8" result="blur"/>
            <feComposite in="SourceGraphic" in2="blur" operator="over"/>
        </filter>
        <linearGradient id="pathGrad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stop-color="#06b6d4"/>
            <stop offset="100%" stop-color="#8b5cf6"/>
        </linearGradient>
    </defs>`;

    // Draw connection lines first (behind nodes)
    for (let i = 0; i < nodeCount - 1; i++) {
        const x1 = startX + i * nodeSpacing;
        const x2 = startX + (i + 1) * nodeSpacing;
        const hop = i === 0 ? null : hops[i - 1];
        const nextHop = hops[i];
        const color = nextHop ? getDeltaColor(nextHop.latency_delta) : VIZ_CONFIG.colors.lineActive;
        const opacity = nextHop && nextHop.timed_out ? 0.2 : 0.6;

        svg += `<line x1="${x1}" y1="${cy}" x2="${x2}" y2="${cy}" 
                    stroke="${color}" stroke-width="${VIZ_CONFIG.lineWidth}" 
                    stroke-opacity="${opacity}" stroke-linecap="round">
                    <animate attributeName="stroke-opacity" values="${opacity * 0.5};${opacity};${opacity * 0.5}" dur="3s" repeatCount="indefinite"/>
                </line>`;
    }

    // Draw "You" node
    svg += `
    <g transform="translate(${startX}, ${cy})">
        <circle r="${nodeRadius}" fill="rgba(6, 182, 212, 0.15)" stroke="#06b6d4" stroke-width="2" filter="url(#glow)"/>
        <text y="1" text-anchor="middle" fill="${VIZ_CONFIG.colors.textBright}" font-size="11" font-weight="600" font-family="Inter, sans-serif">You</text>
        <text y="${nodeRadius + 16}" text-anchor="middle" fill="${VIZ_CONFIG.colors.text}" font-size="9" font-family="JetBrains Mono, monospace">Device</text>
    </g>`;

    // Draw hop nodes
    hops.forEach((hop, i) => {
        const x = startX + (i + 1) * nodeSpacing;
        const isBottleneck = bottleneckHop && hop.hop_number === bottleneckHop;
        const color = hop.timed_out ? VIZ_CONFIG.colors.timeout : getDeltaColor(hop.latency_delta);
        const fillOpacity = hop.timed_out ? 0.05 : 0.15;
        const strokeWidth = isBottleneck ? 3 : 2;
        const filter = isBottleneck ? 'url(#bottleneckGlow)' : 'url(#glow)';
        const r = isBottleneck ? nodeRadius + 4 : nodeRadius;

        // Bottleneck pulse animation
        let pulseAnim = '';
        if (isBottleneck) {
            pulseAnim = `<circle r="${r + 8}" fill="none" stroke="${color}" stroke-width="1.5" opacity="0.4">
                <animate attributeName="r" values="${r + 2};${r + 14}" dur="1.5s" repeatCount="indefinite"/>
                <animate attributeName="opacity" values="0.5;0" dur="1.5s" repeatCount="indefinite"/>
            </circle>`;
        }

        // Node label
        const label = hop.timed_out ? '✕' : (hop.avg_rtt !== null ? `${Math.round(hop.avg_rtt)}` : '?');
        const labelUnit = hop.timed_out ? '' : 'ms';
        let ipLabel = '* * *';
        if (hop.ip_address) {
            const ip = hop.ip_address;
            if (ip.includes(':')) {
                // IPv6: show abbreviated form (last 2 groups or ::suffix)
                const parts = ip.split(':').filter(p => p !== '');
                ipLabel = parts.length > 2 ? '::' + parts.slice(-2).join(':') : ip;
                if (ipLabel.length > 12) ipLabel = ipLabel.slice(-12);
            } else {
                // IPv4: show last 2 octets
                ipLabel = ip.split('.').slice(-2).join('.');
            }
        }

        svg += `
        <g transform="translate(${x}, ${cy})">
            ${pulseAnim}
            <circle r="${r}" fill="${color}" fill-opacity="${fillOpacity}" stroke="${color}" stroke-width="${strokeWidth}" filter="${filter}" style="cursor: pointer;">
                <title>Hop ${hop.hop_number}: ${hop.ip_address || 'timeout'} (${hop.avg_rtt || '--'}ms)</title>
            </circle>
            <text y="-2" text-anchor="middle" fill="${VIZ_CONFIG.colors.textBright}" font-size="${isBottleneck ? 13 : 11}" font-weight="${isBottleneck ? 700 : 500}" font-family="JetBrains Mono, monospace">${label}</text>
            <text y="8" text-anchor="middle" fill="${color}" font-size="7" font-weight="400" font-family="Inter, sans-serif">${labelUnit}</text>
            <text y="${r + 16}" text-anchor="middle" fill="${VIZ_CONFIG.colors.text}" font-size="8.5" font-family="JetBrains Mono, monospace">${ipLabel}</text>
            <text y="-${r + 6}" text-anchor="middle" fill="${color}" font-size="8" font-weight="600" font-family="Inter, sans-serif">${isBottleneck ? '⚠ BOTTLENECK' : 'Hop ' + hop.hop_number}</text>
        </g>`;
    });

    svg += '</svg>';
    container.innerHTML = svg;
}
