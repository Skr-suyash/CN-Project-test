/**
 * NetPulse — Main Application Logic
 * Orchestrates UI state, API calls, and rendering.
 */

// ─── DOM References ───────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);

const els = {
    targetInput: $('targetInput'),
    analyzeBtn: $('analyzeBtn'),
    searchSection: $('searchSection'),
    loadingSection: $('loadingSection'),
    resultsSection: $('resultsSection'),
    errorSection: $('errorSection'),
    loadingTarget: $('loadingTarget'),
    // Loading steps
    step1: $('step1'),
    step2: $('step2'),
    step3: $('step3'),
    // Health
    healthBanner: $('healthBanner'),
    healthCircle: $('healthCircle'),
    healthValue: $('healthValue'),
    healthStatus: $('healthStatus'),
    healthLatency: $('healthLatency'),
    healthSummary: $('healthSummary'),
    // Path
    pathViz: $('pathViz'),
    hopCount: $('hopCount'),
    // Bottleneck
    bottleneckContent: $('bottleneckContent'),
    // Recommendations
    recsContent: $('recsContent'),
    fixableBadge: $('fixableBadge'),
    // Table
    hopsTableBody: $('hopsTableBody'),
    // Diagnostics
    wifiContent: $('wifiContent'),
    wifiBandBadge: $('wifiBandBadge'),
    dnsContent: $('dnsContent'),
    dnsFastestBadge: $('dnsFastestBadge'),
    // Error
    errorMessage: $('errorMessage'),
};


// ─── State ────────────────────────────────────────────────────────────────────
let isAnalyzing = false;
let currentResult = null;


// ─── UI Helpers ───────────────────────────────────────────────────────────────

function showSection(name) {
    els.loadingSection.classList.add('hidden');
    els.resultsSection.classList.add('hidden');
    els.errorSection.classList.add('hidden');

    if (name === 'loading') els.loadingSection.classList.remove('hidden');
    if (name === 'results') els.resultsSection.classList.remove('hidden');
    if (name === 'error') els.errorSection.classList.remove('hidden');
}

function setLoading(loading) {
    isAnalyzing = loading;
    els.analyzeBtn.disabled = loading;
    els.targetInput.disabled = loading;

    if (loading) {
        els.analyzeBtn.querySelector('.btn-text').textContent = 'Analyzing...';
    } else {
        els.analyzeBtn.querySelector('.btn-text').textContent = 'Analyze';
    }
}

function advanceStep(stepNum) {
    // Mark previous steps as done
    for (let i = 1; i < stepNum; i++) {
        const s = els[`step${i}`];
        s.classList.remove('active');
        s.classList.add('done');
    }
    // Mark current as active
    const current = els[`step${stepNum}`];
    if (current) {
        current.classList.add('active');
    }
}

function resetSteps() {
    for (let i = 1; i <= 3; i++) {
        const s = els[`step${i}`];
        s.classList.remove('active', 'done');
    }
    els.step1.classList.add('active');
}


// ─── Set Target from Preset ──────────────────────────────────────────────────

function setTarget(target) {
    els.targetInput.value = target;
    els.targetInput.focus();
}


// ─── Main Analysis ───────────────────────────────────────────────────────────

async function startAnalysis() {
    const target = els.targetInput.value.trim();
    if (!target || isAnalyzing) return;

    setLoading(true);
    resetSteps();
    showSection('loading');
    els.loadingTarget.textContent = target;

    try {
        // Simulate step progression (actual work happens in one API call)
        const stepTimer1 = setTimeout(() => advanceStep(2), 3000);
        const stepTimer2 = setTimeout(() => advanceStep(3), 6000);

        const result = await analyzeTarget(target);

        clearTimeout(stepTimer1);
        clearTimeout(stepTimer2);

        // Mark all steps done
        advanceStep(4);

        currentResult = result;

        // Small delay for UX
        await new Promise(r => setTimeout(r, 400));

        renderResults(result);
        showSection('results');

    } catch (error) {
        console.error('Analysis failed:', error);
        els.errorMessage.textContent = error.message || 'Network analysis failed. Make sure you have admin privileges for traceroute.';
        showSection('error');
    } finally {
        setLoading(false);
    }
}


// ─── Reset ───────────────────────────────────────────────────────────────────

function resetUI() {
    showSection(null);
    els.targetInput.value = '';
    els.targetInput.disabled = false;
    els.targetInput.focus();
    setLoading(false);
}


// ─── Render Results ──────────────────────────────────────────────────────────

function renderResults(data) {
    renderHealthBanner(data.attribution);
    renderNetworkPathViz(data.trace, data.attribution);
    renderBottleneck(data.attribution, data.recommendations);
    renderRecommendations(data.recommendations);
    renderHopsTable(data.attribution.hop_categories, data.attribution.bottleneck);
    if (data.wifi) renderWiFiDiagnostics(data.wifi);
    if (data.dns) renderDNSComparison(data.dns);
}


// ─── Health Banner ───────────────────────────────────────────────────────────

function renderHealthBanner(attr) {
    const score = attr.health_score;
    const circumference = 2 * Math.PI * 52; // r=52

    // Animate ring
    const offset = circumference - (score / 100) * circumference;
    els.healthCircle.style.strokeDasharray = circumference;
    els.healthCircle.style.strokeDashoffset = circumference;

    // Color based on health
    let color;
    if (score >= 80) color = '#22c55e';
    else if (score >= 60) color = '#f59e0b';
    else if (score >= 35) color = '#ef4444';
    else color = '#dc2626';

    els.healthCircle.style.stroke = color;
    els.healthValue.style.color = color;
    els.healthStatus.style.color = color;

    // Trigger animation
    requestAnimationFrame(() => {
        requestAnimationFrame(() => {
            els.healthCircle.style.strokeDashoffset = offset;
        });
    });

    // Counter animation for score
    animateCounter(els.healthValue, 0, score, 1200);

    els.healthStatus.textContent = attr.network_health;
    els.healthLatency.textContent = `Total: ${attr.total_latency}ms`;
    els.healthSummary.textContent = attr.summary;
}

function animateCounter(element, start, end, duration) {
    const startTime = performance.now();
    function update(currentTime) {
        const elapsed = currentTime - startTime;
        const progress = Math.min(elapsed / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3); // ease-out cubic
        const current = Math.round(start + (end - start) * eased);
        element.textContent = current;
        if (progress < 1) requestAnimationFrame(update);
    }
    requestAnimationFrame(update);
}


// ─── Network Path Viz ────────────────────────────────────────────────────────

function renderNetworkPathViz(trace, attr) {
    const bottleneckHop = attr.bottleneck ? attr.bottleneck.hop_number : null;
    els.hopCount.textContent = `${trace.total_hops} hops`;
    renderNetworkPath(els.pathViz, trace.hops, bottleneckHop);
}


// ─── Bottleneck Card ─────────────────────────────────────────────────────────

function renderBottleneck(attr, recs) {
    const bn = attr.bottleneck;

    if (!bn) {
        els.bottleneckContent.innerHTML = `
            <div class="bottleneck-hero">
                <div class="bottleneck-icon">✅</div>
                <div class="bottleneck-category">No Bottleneck</div>
                <div class="bottleneck-hop">All hops performing normally</div>
            </div>`;
        return;
    }

    const icon = recs.bottleneck_icon || '⚠️';

    els.bottleneckContent.innerHTML = `
        <div class="bottleneck-hero">
            <div class="bottleneck-icon">${icon}</div>
            <div class="bottleneck-category">${bn.category_label}</div>
            <div class="bottleneck-hop">
                Hop ${bn.hop_number} · ${bn.ip_address || 'Unknown IP'} · 
                <span class="severity-badge severity-${bn.severity}">${bn.severity}</span>
            </div>
            <div class="bottleneck-stats">
                <div class="bottleneck-stat">
                    <div class="bottleneck-stat__value" style="color: ${getSeverityColor(bn.severity)}">+${bn.latency_delta}ms</div>
                    <div class="bottleneck-stat__label">Latency Added</div>
                </div>
                <div class="bottleneck-stat">
                    <div class="bottleneck-stat__value">${bn.contribution_pct}%</div>
                    <div class="bottleneck-stat__label">of Total Latency</div>
                </div>
                <div class="bottleneck-stat">
                    <div class="bottleneck-stat__value">${bn.avg_rtt}ms</div>
                    <div class="bottleneck-stat__label">Avg RTT</div>
                </div>
                <div class="bottleneck-stat">
                    <div class="bottleneck-stat__value">${bn.packet_loss}%</div>
                    <div class="bottleneck-stat__label">Packet Loss</div>
                </div>
            </div>
        </div>`;
}


// ─── Recommendations ─────────────────────────────────────────────────────────

function renderRecommendations(recs) {
    // Fixable badge
    if (recs.can_fix) {
        els.fixableBadge.textContent = '✓ You Can Fix This';
        els.fixableBadge.className = 'card__badge card__badge--action';
    } else {
        els.fixableBadge.textContent = 'Limited Control';
        els.fixableBadge.className = 'card__badge card__badge--warning';
    }

    let html = '';

    // Packet loss warnings first
    if (recs.packet_loss_warnings && recs.packet_loss_warnings.length > 0) {
        recs.packet_loss_warnings.forEach(w => {
            html += renderRecItem(w);
        });
    }

    // Primary actions
    if (recs.primary_actions && recs.primary_actions.length > 0) {
        recs.primary_actions.forEach(action => {
            html += renderRecItem(action);
        });
    }

    if (!html) {
        html = '<p style="color: var(--text-muted); text-align: center; padding: 1rem;">No specific recommendations.</p>';
    }

    els.recsContent.innerHTML = html;
}

function renderRecItem(action) {
    return `
    <div class="rec-item">
        <span class="rec-item__icon">${action.icon || '💡'}</span>
        <div class="rec-item__body">
            <div class="rec-item__title">${action.title}</div>
            <div class="rec-item__detail">${action.detail}</div>
        </div>
        <span class="rec-item__priority priority-${action.priority}">${action.priority}</span>
    </div>`;
}


// ─── Hops Table ──────────────────────────────────────────────────────────────

function renderHopsTable(hopCategories, bottleneck) {
    if (!hopCategories || hopCategories.length === 0) {
        els.hopsTableBody.innerHTML = '<tr><td colspan="9" style="text-align: center; color: var(--text-muted);">No data</td></tr>';
        return;
    }

    const bottleneckHop = bottleneck ? bottleneck.hop_number : null;
    const maxDelta = Math.max(...hopCategories.map(h => h.latency_delta || 0));

    let html = '';
    hopCategories.forEach(hop => {
        const isBottleneck = hop.hop_number === bottleneckHop;
        const rowClass = isBottleneck ? 'hop-bottleneck' : (hop.timed_out ? 'hop-timeout' : '');
        const delta = hop.latency_delta;
        const deltaWidth = delta !== null && maxDelta > 0 ? Math.max(4, (delta / maxDelta) * 80) : 0;
        const deltaColor = getDeltaColor(delta);

        html += `<tr class="${rowClass}">
            <td>${hop.hop_number}</td>
            <td>${hop.ip_address || '<span style="color:var(--text-muted)">* * *</span>'}</td>
            <td><span class="segment-tag segment-${hop.category}">${hop.category}</span></td>
            <td>${hop.avg_rtt !== null ? hop.avg_rtt : '--'}</td>
            <td>${hop.min_rtt !== null ? hop.min_rtt : '--'}</td>
            <td>${hop.max_rtt !== null ? hop.max_rtt : '--'}</td>
            <td>${hop.jitter !== null && hop.jitter !== undefined ? hop.jitter + 'ms' : '--'}</td>
            <td style="color: ${hop.packet_loss > 0 ? 'var(--color-danger)' : 'inherit'}">${hop.packet_loss}%</td>
            <td>
                <div class="delta-bar">
                    <div class="delta-bar__fill" style="width: ${deltaWidth}px; background: ${deltaColor};"></div>
                    <span style="color: ${deltaColor}">${delta !== null ? '+' + delta + 'ms' : '--'}</span>
                </div>
            </td>
        </tr>`;
    });

    els.hopsTableBody.innerHTML = html;
}

// ─── Wi-Fi Diagnostics ──────────────────────────────────────────────────────

function renderWiFiDiagnostics(wifi) {
    if (!wifi.connected) {
        els.wifiBandBadge.textContent = 'Not Connected';
        els.wifiBandBadge.className = 'card__badge card__badge--warning';
        els.wifiContent.innerHTML = `
            <div style="text-align:center; padding:1rem;">
                <div style="font-size:2rem; margin-bottom:0.5rem;">🔌</div>
                <p style="color:var(--text-secondary);">Using wired connection or Wi-Fi unavailable</p>
            </div>`;
        return;
    }

    // Band badge
    const bandColor = wifi.band === '5GHz' ? 'card__badge card__badge--action' : 'card__badge card__badge--warning';
    els.wifiBandBadge.textContent = wifi.band || 'Unknown';
    els.wifiBandBadge.className = bandColor;

    // Signal quality
    let signalLabel = 'Unknown';
    let signalColor = 'var(--text-muted)';
    const sig = wifi.signal_strength;
    if (sig !== null) {
        if (sig >= 70) { signalLabel = 'Strong'; signalColor = 'var(--color-success)'; }
        else if (sig >= 50) { signalLabel = 'Fair'; signalColor = 'var(--color-warning)'; }
        else { signalLabel = 'Weak'; signalColor = 'var(--color-danger)'; }
    }

    let issuesHtml = '';
    if (wifi.issues && wifi.issues.length > 0) {
        issuesHtml = wifi.issues.map(i =>
            `<div style="color:var(--color-warning); font-size:0.78rem; margin-top:0.3rem;">⚠ ${i}</div>`
        ).join('');
    }

    els.wifiContent.innerHTML = `
        <div class="bottleneck-stats" style="margin-bottom:0.8rem;">
            <div class="bottleneck-stat">
                <div class="bottleneck-stat__value" style="color:${signalColor}">${sig !== null ? sig + '%' : '--'}</div>
                <div class="bottleneck-stat__label">Signal</div>
            </div>
            <div class="bottleneck-stat">
                <div class="bottleneck-stat__value">${wifi.band || '--'}</div>
                <div class="bottleneck-stat__label">Band</div>
            </div>
            <div class="bottleneck-stat">
                <div class="bottleneck-stat__value">${wifi.channel || '--'}</div>
                <div class="bottleneck-stat__label">Channel</div>
            </div>
            <div class="bottleneck-stat">
                <div class="bottleneck-stat__value">${wifi.rx_rate ? wifi.rx_rate + '' : '--'}</div>
                <div class="bottleneck-stat__label">Speed (Mbps)</div>
            </div>
        </div>
        <div style="font-size:0.82rem; color:var(--text-secondary);">
            <div>📡 <strong>SSID:</strong> ${wifi.ssid || 'Unknown'}</div>
            <div>📻 <strong>Radio:</strong> ${wifi.radio_type || 'Unknown'}</div>
            <div>🔒 <strong>Auth:</strong> ${wifi.auth_type || 'Unknown'}</div>
            ${wifi.signal_dbm !== null ? `<div>📊 <strong>RSSI:</strong> ${wifi.signal_dbm} dBm (${signalLabel})</div>` : ''}
        </div>
        ${issuesHtml}`;
}


// ─── DNS Comparison ─────────────────────────────────────────────────────────

function renderDNSComparison(dns) {
    if (!dns.ranking || dns.ranking.length === 0) {
        els.dnsContent.innerHTML = '<p style="color:var(--text-muted);text-align:center;padding:1rem;">DNS comparison unavailable</p>';
        return;
    }

    els.dnsFastestBadge.textContent = `Fastest: ${dns.fastest || '--'}`;

    const maxMs = Math.max(...dns.ranking.map(r => r.avg_ms || 0));

    let html = '<div style="display:flex; flex-direction:column; gap:0.5rem;">';
    dns.ranking.forEach((entry, i) => {
        const barWidth = maxMs > 0 ? Math.max(8, (entry.avg_ms / maxMs) * 100) : 0;
        const isFirst = i === 0;
        const color = isFirst ? 'var(--color-success)' : (i === 1 ? 'var(--accent-cyan)' : 'var(--text-secondary)');
        const isCurrent = entry.name === 'Current (System)';

        html += `
        <div class="dns-row" style="display:flex; align-items:center; gap:0.6rem; padding:0.4rem 0.5rem; border-radius:6px; background:rgba(255,255,255,0.02);">
            <span style="width:110px; font-size:0.8rem; font-weight:${isFirst ? 600 : 400}; color:${color}; white-space:nowrap;">
                ${isFirst ? '🏆' : '  '} ${entry.name} ${isCurrent ? '(you)' : ''}
            </span>
            <div style="flex:1; height:8px; background:rgba(255,255,255,0.04); border-radius:4px; overflow:hidden;">
                <div style="height:100%; width:${barWidth}%; background:${color}; border-radius:4px; transition:width 0.6s ease-out;"></div>
            </div>
            <span style="font-family:var(--font-mono); font-size:0.78rem; color:${color}; min-width:55px; text-align:right;">
                ${entry.avg_ms}ms
            </span>
        </div>`;
    });
    html += '</div>';

    // Add recommendation if available
    if (dns.recommendation && dns.recommendation.impact !== 'NONE') {
        html += `
        <div style="margin-top:0.8rem; padding:0.6rem; border-radius:8px; background:rgba(6,182,212,0.06); border:1px solid rgba(6,182,212,0.15); font-size:0.8rem;">
            💡 <strong>${dns.recommendation.action}</strong>
            <div style="color:var(--text-secondary); margin-top:0.2rem;">${dns.recommendation.improvement}</div>
        </div>`;
    }

    els.dnsContent.innerHTML = html;
}


// ─── Event Listeners ─────────────────────────────────────────────────────────

els.targetInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') startAnalysis();
});

// Focus input on load
window.addEventListener('DOMContentLoaded', () => {
    els.targetInput.focus();
});
