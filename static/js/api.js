/**
 * NetPulse — API Client
 * Handles all backend communication.
 */

const API_BASE = '';

async function apiRequest(endpoint, options = {}) {
    const url = `${API_BASE}${endpoint}`;
    const config = {
        headers: { 'Content-Type': 'application/json' },
        ...options
    };

    const response = await fetch(url, config);

    if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || `HTTP ${response.status}: ${response.statusText}`);
    }

    return response.json();
}

/**
 * Run full analysis pipeline: trace → attribute → recommend
 */
async function analyzeTarget(target, maxHops = 30) {
    return apiRequest('/api/analyze', {
        method: 'POST',
        body: JSON.stringify({ target, max_hops: maxHops })
    });
}

/**
 * Run traceroute only
 */
async function traceTarget(target) {
    return apiRequest('/api/trace', {
        method: 'POST',
        body: JSON.stringify({ target })
    });
}

/**
 * Ping a specific IP
 */
async function pingTarget(ip) {
    return apiRequest('/api/ping', {
        method: 'POST',
        body: JSON.stringify({ ip })
    });
}
