"""
Extended Diagnostics Module
Measurements BEYOND traceroute — this is what differentiates NetPulse
from being "just a traceroute wrapper."

Modules:
  1. DNS Latency Comparator — tests multiple DNS providers
  2. Wi-Fi Signal Diagnostics — reads adapter info from OS
  3. Bandwidth Estimator — measures actual download throughput
  4. Protocol Probe — detects TCP vs ICMP latency differences (throttling detection)
"""

import subprocess
import re
import platform
import asyncio
import time
import statistics
from typing import List, Optional
from dataclasses import dataclass, asdict


# ═══════════════════════════════════════════════════════════════════════════════
# 1. DNS LATENCY COMPARATOR
# ═══════════════════════════════════════════════════════════════════════════════

DNS_PROVIDERS = {
    'Current (System)': None,  # Uses system default
    'Google': '8.8.8.8',
    'Cloudflare': '1.1.1.1',
    'OpenDNS': '208.67.222.222',
    'Quad9': '9.9.9.9',
}


async def measure_dns_latency(domain: str = "google.com", server: str = None, count: int = 3) -> dict:
    """
    Measure DNS resolution time to a specific DNS server.
    Uses nslookup subprocess since it's available on all platforms.
    """
    system = platform.system().lower()

    if server:
        cmd = ['nslookup', domain, server]
    else:
        cmd = ['nslookup', domain]

    rtts = []
    for _ in range(count):
        try:
            start = time.perf_counter()
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=10)
            elapsed = (time.perf_counter() - start) * 1000  # Convert to ms
            output = stdout.decode('utf-8', errors='replace')

            # Check if resolution succeeded (look for "Address:" in output)
            if 'Address' in output and process.returncode == 0:
                rtts.append(round(elapsed, 2))
        except (asyncio.TimeoutError, Exception):
            pass

    if rtts:
        return {
            'server': server or 'System Default',
            'resolved': True,
            'avg_ms': round(statistics.mean(rtts), 2),
            'min_ms': round(min(rtts), 2),
            'max_ms': round(max(rtts), 2),
            'measurements': rtts
        }
    else:
        return {
            'server': server or 'System Default',
            'resolved': False,
            'avg_ms': None,
            'min_ms': None,
            'max_ms': None,
            'measurements': []
        }


async def compare_dns_providers(domain: str = "google.com") -> dict:
    """
    Compare DNS resolution speed across multiple providers.
    Returns ranked results and a recommendation.
    """
    tasks = {}
    for name, server in DNS_PROVIDERS.items():
        tasks[name] = measure_dns_latency(domain, server)

    results = {}
    for name, task in tasks.items():
        results[name] = await task

    # Rank by speed
    valid = [(name, r) for name, r in results.items() if r['resolved'] and r['avg_ms']]
    ranked = sorted(valid, key=lambda x: x[1]['avg_ms'])

    # Generate recommendation
    recommendation = None
    if len(ranked) >= 2:
        system_result = results.get('Current (System)')
        fastest_name, fastest_result = ranked[0]

        if system_result and system_result['resolved'] and system_result['avg_ms']:
            improvement = system_result['avg_ms'] - fastest_result['avg_ms']
            if improvement > 20 and fastest_name != 'Current (System)':
                recommendation = {
                    'action': f'Switch DNS to {fastest_name} ({DNS_PROVIDERS.get(fastest_name, "N/A")})',
                    'improvement': f'{round(improvement)}ms faster per DNS lookup',
                    'impact': 'HIGH' if improvement > 50 else 'MEDIUM'
                }
            else:
                recommendation = {
                    'action': 'Your current DNS is already optimal',
                    'improvement': 'No significant improvement available',
                    'impact': 'NONE'
                }

    return {
        'results': results,
        'ranking': [{'name': n, 'avg_ms': r['avg_ms']} for n, r in ranked],
        'fastest': ranked[0][0] if ranked else None,
        'recommendation': recommendation
    }


# ═══════════════════════════════════════════════════════════════════════════════
# 2. WI-FI SIGNAL DIAGNOSTICS
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class WiFiInfo:
    """Wi-Fi adapter diagnostics."""
    connected: bool = False
    ssid: Optional[str] = None
    bssid: Optional[str] = None
    signal_strength: Optional[int] = None  # Percentage
    signal_dbm: Optional[int] = None       # dBm (estimated)
    channel: Optional[int] = None
    band: Optional[str] = None             # "2.4GHz" or "5GHz"
    radio_type: Optional[str] = None       # 802.11ac, 802.11ax, etc.
    rx_rate: Optional[float] = None        # Receive rate Mbps
    tx_rate: Optional[float] = None        # Transmit rate Mbps
    auth_type: Optional[str] = None
    issues: List[str] = None               # Detected issues
    recommendations: List[dict] = None     # Wi-Fi specific recommendations

    def to_dict(self):
        return asdict(self)


async def get_wifi_diagnostics() -> WiFiInfo:
    """
    Read Wi-Fi adapter info from the OS.
    Windows: uses 'netsh wlan show interfaces'
    Linux: uses 'iwconfig' or 'nmcli'
    """
    system = platform.system().lower()

    if system == 'windows':
        return await _get_wifi_windows()
    else:
        return await _get_wifi_linux()


async def _get_wifi_windows() -> WiFiInfo:
    """Parse Windows 'netsh wlan show interfaces' output."""
    try:
        process = await asyncio.create_subprocess_exec(
            'netsh', 'wlan', 'show', 'interfaces',
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=10)
        output = stdout.decode('utf-8', errors='replace')

        if 'disconnected' in output.lower() or 'not' in output.lower():
            # Check if actually disconnected
            state_match = re.search(r'State\s*:\s*(.+)', output)
            if state_match and 'disconnect' in state_match.group(1).lower():
                return WiFiInfo(connected=False, issues=['Wi-Fi is disconnected'])

        info = WiFiInfo(connected=True, issues=[], recommendations=[])

        # Parse fields
        patterns = {
            'ssid': r'SSID\s*:\s*(.+)',
            'bssid': r'BSSID\s*:\s*(.+)',
            'signal_strength': r'Signal\s*:\s*(\d+)%',
            'channel': r'Channel\s*:\s*(\d+)',
            'radio_type': r'Radio type\s*:\s*(.+)',
            'rx_rate': r'Receive rate \(Mbps\)\s*:\s*([\d.]+)',
            'tx_rate': r'Transmit rate \(Mbps\)\s*:\s*([\d.]+)',
            'auth_type': r'Authentication\s*:\s*(.+)',
        }

        for field, pattern in patterns.items():
            match = re.search(pattern, output, re.IGNORECASE)
            if match:
                val = match.group(1).strip()
                if field in ('signal_strength', 'channel'):
                    setattr(info, field, int(val))
                elif field in ('rx_rate', 'tx_rate'):
                    setattr(info, field, float(val))
                else:
                    setattr(info, field, val)

        # Determine band from channel number
        if info.channel:
            if info.channel <= 14:
                info.band = '2.4GHz'
            elif info.channel >= 36:
                info.band = '5GHz'

        # Estimate dBm from signal percentage
        if info.signal_strength is not None:
            # Windows signal % ≈ linear mapping: 0% = -100dBm, 100% = -50dBm
            info.signal_dbm = int(-100 + (info.signal_strength / 2))

        # Analyze issues
        _analyze_wifi_issues(info)

        return info

    except Exception as e:
        return WiFiInfo(connected=False, issues=[f'Could not read Wi-Fi info: {str(e)}'])


async def _get_wifi_linux() -> WiFiInfo:
    """Parse Linux iwconfig or nmcli output."""
    try:
        process = await asyncio.create_subprocess_exec(
            'nmcli', '-t', '-f',
            'ACTIVE,SSID,BSSID,SIGNAL,FREQ,CHAN,RATE,SECURITY',
            'dev', 'wifi',
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=10)
        output = stdout.decode('utf-8', errors='replace')

        info = WiFiInfo(connected=False, issues=[], recommendations=[])

        for line in output.strip().split('\n'):
            if line.startswith('yes:') or line.startswith('*'):
                parts = line.split(':')
                if len(parts) >= 7:
                    info.connected = True
                    info.ssid = parts[1] if parts[1] else None
                    info.bssid = parts[2] if parts[2] else None
                    try:
                        info.signal_strength = int(parts[3])
                    except (ValueError, IndexError):
                        pass
                    # Determine band from frequency
                    try:
                        freq = int(parts[4].replace(' MHz', ''))
                        info.band = '5GHz' if freq > 3000 else '2.4GHz'
                    except (ValueError, IndexError):
                        pass
                    try:
                        info.channel = int(parts[5])
                    except (ValueError, IndexError):
                        pass
                break

        if info.connected:
            _analyze_wifi_issues(info)

        return info

    except FileNotFoundError:
        return WiFiInfo(connected=False, issues=['nmcli not found — install NetworkManager'])
    except Exception as e:
        return WiFiInfo(connected=False, issues=[f'Could not read Wi-Fi info: {str(e)}'])


def _analyze_wifi_issues(info: WiFiInfo):
    """Detect Wi-Fi issues and generate specific recommendations."""
    if info.signal_strength is not None:
        if info.signal_strength < 30:
            info.issues.append('Very weak signal (below 30%)')
            info.recommendations.append({
                'icon': '📡', 'priority': 'HIGH',
                'title': 'Extremely Weak Wi-Fi Signal',
                'detail': f'Signal strength is only {info.signal_strength}%. Move much closer to your access point or remove obstructions.'
            })
        elif info.signal_strength < 50:
            info.issues.append('Weak signal (below 50%)')
            info.recommendations.append({
                'icon': '📶', 'priority': 'MEDIUM',
                'title': 'Weak Wi-Fi Signal',
                'detail': f'Signal at {info.signal_strength}%. Try moving closer to your router for better performance.'
            })

    if info.band == '2.4GHz':
        info.issues.append('Connected on 2.4GHz (slower, more interference)')
        info.recommendations.append({
            'icon': '📶', 'priority': 'HIGH',
            'title': 'Switch to 5GHz Band',
            'detail': f'You are on 2.4GHz (Channel {info.channel}). 5GHz offers 2-3x faster speeds with less interference. Look for a 5GHz SSID.'
        })

    if info.rx_rate is not None and info.rx_rate < 50:
        info.issues.append(f'Low link speed ({info.rx_rate} Mbps)')
        info.recommendations.append({
            'icon': '⚡', 'priority': 'MEDIUM',
            'title': 'Low Wi-Fi Link Speed',
            'detail': f'Your connection is running at {info.rx_rate} Mbps. This may bottleneck downloads. Try 5GHz or Ethernet.'
        })


# ═══════════════════════════════════════════════════════════════════════════════
# 3. BANDWIDTH ESTIMATOR
# ═══════════════════════════════════════════════════════════════════════════════

# Small test files from known fast CDNs (public, no auth needed)
SPEED_TEST_URLS = [
    {
        'name': 'Cloudflare',
        'url': 'https://speed.cloudflare.com/__down?bytes=1000000',  # 1MB
        'size_bytes': 1_000_000
    },
    {
        'name': 'Google (generate_204)',
        'url': 'https://www.google.com/generate_204',
        'size_bytes': 0  # Just measures connection latency
    },
]


async def estimate_bandwidth() -> dict:
    """
    Estimate download bandwidth by fetching small files from known CDNs.
    Uses urllib to avoid external dependencies.
    """
    import urllib.request
    import ssl

    results = []
    ctx = ssl.create_default_context()

    for test in SPEED_TEST_URLS:
        if test['size_bytes'] == 0:
            # Connection latency test only
            try:
                start = time.perf_counter()
                req = urllib.request.Request(test['url'], method='GET')
                req.add_header('User-Agent', 'NetPulse/1.0')
                urllib.request.urlopen(req, timeout=10, context=ctx)
                elapsed = (time.perf_counter() - start) * 1000
                results.append({
                    'name': test['name'],
                    'type': 'latency',
                    'latency_ms': round(elapsed, 2),
                })
            except Exception as e:
                results.append({'name': test['name'], 'type': 'latency', 'error': str(e)})
            continue

        try:
            start = time.perf_counter()
            req = urllib.request.Request(test['url'], method='GET')
            req.add_header('User-Agent', 'NetPulse/1.0')
            response = urllib.request.urlopen(req, timeout=30, context=ctx)
            data = response.read()
            elapsed = time.perf_counter() - start

            actual_size = len(data)
            speed_bps = actual_size * 8 / elapsed  # bits per second
            speed_mbps = speed_bps / 1_000_000

            results.append({
                'name': test['name'],
                'type': 'bandwidth',
                'size_bytes': actual_size,
                'time_seconds': round(elapsed, 3),
                'speed_mbps': round(speed_mbps, 2),
                'speed_label': _format_speed(speed_mbps),
            })
        except Exception as e:
            results.append({'name': test['name'], 'type': 'bandwidth', 'error': str(e)})

    # Overall assessment
    bandwidth_results = [r for r in results if r.get('speed_mbps')]
    avg_speed = statistics.mean([r['speed_mbps'] for r in bandwidth_results]) if bandwidth_results else 0

    assessment = 'Unknown'
    if avg_speed > 50:
        assessment = 'Excellent'
    elif avg_speed > 20:
        assessment = 'Good'
    elif avg_speed > 5:
        assessment = 'Fair'
    elif avg_speed > 0:
        assessment = 'Poor'

    return {
        'tests': results,
        'avg_speed_mbps': round(avg_speed, 2) if avg_speed else None,
        'assessment': assessment,
        'recommendation': _bandwidth_recommendation(avg_speed)
    }


def _format_speed(mbps: float) -> str:
    if mbps >= 1000:
        return f'{mbps/1000:.1f} Gbps'
    elif mbps >= 1:
        return f'{mbps:.1f} Mbps'
    else:
        return f'{mbps*1000:.0f} Kbps'


def _bandwidth_recommendation(mbps: float) -> Optional[dict]:
    if mbps < 1:
        return {
            'icon': '🔴', 'priority': 'CRITICAL',
            'title': 'Severely Limited Bandwidth',
            'detail': f'Download speed is only {_format_speed(mbps)}. This is insufficient for most tasks. Try Ethernet or a different network.'
        }
    elif mbps < 5:
        return {
            'icon': '🟠', 'priority': 'HIGH',
            'title': 'Low Bandwidth Detected',
            'detail': f'Download speed is {_format_speed(mbps)}. Video calls and streaming will be affected. Avoid concurrent heavy usage.'
        }
    elif mbps < 20:
        return {
            'icon': '🟡', 'priority': 'MEDIUM',
            'title': 'Moderate Bandwidth',
            'detail': f'Download speed is {_format_speed(mbps)}. Adequate for basic tasks but may struggle with 4K streaming or large downloads.'
        }
    return None


# ═══════════════════════════════════════════════════════════════════════════════
# 4. PROTOCOL PROBE (Throttling Detection)
# ═══════════════════════════════════════════════════════════════════════════════

async def detect_throttling(target: str = "8.8.8.8") -> dict:
    """
    Compare ICMP ping latency vs TCP connection latency to the same host.
    Large discrepancy suggests traffic shaping/throttling.

    If TCP is much slower than ICMP → ISP may be throttling TCP traffic
    If ICMP is much slower than TCP → ICMP is deprioritized (common but harmless)
    """
    # ICMP ping
    icmp_result = await _measure_icmp(target)

    # TCP connection to port 443 (HTTPS)
    tcp_result = await _measure_tcp(target, port=443)

    # Analyze
    if icmp_result['avg_ms'] and tcp_result['avg_ms']:
        diff = tcp_result['avg_ms'] - icmp_result['avg_ms']
        ratio = tcp_result['avg_ms'] / icmp_result['avg_ms'] if icmp_result['avg_ms'] > 0 else 1

        if ratio > 2.0 and diff > 30:
            verdict = 'LIKELY_THROTTLED'
            detail = f'TCP is {ratio:.1f}x slower than ICMP ({diff:.0f}ms difference). Your network may be throttling TCP traffic.'
        elif ratio > 1.5 and diff > 15:
            verdict = 'POSSIBLE_THROTTLING'
            detail = f'TCP is somewhat slower than ICMP ({diff:.0f}ms). Minor traffic shaping possible.'
        else:
            verdict = 'NO_THROTTLING'
            detail = 'TCP and ICMP latencies are consistent. No throttling detected.'
    else:
        verdict = 'INCONCLUSIVE'
        detail = 'Could not measure both protocols. Run as administrator for ICMP.'

    return {
        'icmp': icmp_result,
        'tcp': tcp_result,
        'verdict': verdict,
        'detail': detail,
        'recommendation': {
            'icon': '🔒', 'priority': 'MEDIUM',
            'title': 'Use a VPN to bypass throttling',
            'detail': 'A VPN encrypts your traffic, preventing protocol-based throttling by your ISP or campus network.'
        } if verdict == 'LIKELY_THROTTLED' else None
    }


async def _measure_icmp(target: str, count: int = 4) -> dict:
    """Measure ICMP ping latency."""
    system = platform.system().lower()
    if system == 'windows':
        cmd = ['ping', '-n', str(count), '-w', '2000', target]
    else:
        cmd = ['ping', '-c', str(count), '-W', '2', target]

    try:
        process = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=20)
        output = stdout.decode('utf-8', errors='replace')
        rtts = [float(m) for m in re.findall(r'[=<](\d+(?:\.\d+)?)\s*ms', output)]
        return {
            'protocol': 'ICMP',
            'avg_ms': round(statistics.mean(rtts), 2) if rtts else None,
            'measurements': rtts
        }
    except Exception:
        return {'protocol': 'ICMP', 'avg_ms': None, 'measurements': []}


async def _measure_tcp(target: str, port: int = 443, count: int = 4) -> dict:
    """Measure TCP handshake latency (SYN → SYN-ACK time)."""
    import socket

    rtts = []
    for _ in range(count):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            start = time.perf_counter()
            sock.connect((target, port))
            elapsed = (time.perf_counter() - start) * 1000
            rtts.append(round(elapsed, 2))
            sock.close()
        except Exception:
            pass

    return {
        'protocol': 'TCP',
        'port': port,
        'avg_ms': round(statistics.mean(rtts), 2) if rtts else None,
        'measurements': rtts
    }
