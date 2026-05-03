"""
Network Measurement Module
Handles traceroute and ping operations for hop-by-hop latency analysis.
"""

import subprocess
import re
import platform
import asyncio
import statistics
from dataclasses import dataclass, field, asdict
from typing import List, Optional


@dataclass
class HopResult:
    """Result for a single hop in the traceroute."""
    hop_number: int
    ip_address: Optional[str] = None
    rtts: List[float] = field(default_factory=list)
    avg_rtt: Optional[float] = None
    min_rtt: Optional[float] = None
    max_rtt: Optional[float] = None
    jitter: Optional[float] = None
    packet_loss: float = 0.0
    timed_out: bool = False
    latency_delta: Optional[float] = None

    def to_dict(self):
        return asdict(self)


@dataclass
class TraceResult:
    """Complete traceroute result."""
    target: str
    target_ip: Optional[str] = None
    hops: List[HopResult] = field(default_factory=list)
    total_hops: int = 0
    completed: bool = False
    error: Optional[str] = None

    def to_dict(self):
        return {
            'target': self.target,
            'target_ip': self.target_ip,
            'hops': [h.to_dict() for h in self.hops],
            'total_hops': self.total_hops,
            'completed': self.completed,
            'error': self.error
        }


def _parse_rtt(rtt_str: str) -> Optional[float]:
    """Parse a single RTT value from tracert output."""
    rtt_str = rtt_str.strip()
    if rtt_str == '*':
        return None
    if '<1' in rtt_str:
        return 0.5
    m = re.search(r'(\d+)', rtt_str)
    return float(m.group(1)) if m else None


# Regex that matches both IPv4 and IPv6 addresses
_IP_PATTERN = r'(\d+\.\d+\.\d+\.\d+|[0-9a-fA-F:]{3,39})'


def _parse_windows_tracert(output: str):
    """Parse Windows tracert output."""
    hops = []
    target_ip = None

    # Match both [IPv4] and [IPv6] in the header
    ip_header = re.search(r'\[([^\]]+)\]', output)
    if ip_header:
        target_ip = ip_header.group(1).strip()

    for line in output.split('\n'):
        hop_match = re.match(
            r'\s*(\d+)\s+'
            r'([<\d]+\s*ms|\*)\s+'
            r'([<\d]+\s*ms|\*)\s+'
            r'([<\d]+\s*ms|\*)\s+'
            r'(.+)$',
            line
        )
        if not hop_match:
            continue

        hop_num = int(hop_match.group(1))
        raw_rtts = [hop_match.group(i) for i in (2, 3, 4)]
        target_part = hop_match.group(5).strip()

        rtts = []
        timeouts = 0
        for r in raw_rtts:
            val = _parse_rtt(r)
            if val is not None:
                rtts.append(val)
            else:
                timeouts += 1

        ip = None
        # Match IPv4 or IPv6
        ip_match = re.search(_IP_PATTERN, target_part)
        if ip_match:
            candidate = ip_match.group(1)
            # Filter out false positives (pure numbers like hop counts)
            if '.' in candidate or ':' in candidate:
                ip = candidate

        hop = HopResult(
            hop_number=hop_num,
            ip_address=ip,
            rtts=rtts,
            avg_rtt=round(statistics.mean(rtts), 2) if rtts else None,
            min_rtt=min(rtts) if rtts else None,
            max_rtt=max(rtts) if rtts else None,
            jitter=round(statistics.stdev(rtts), 2) if len(rtts) > 1 else 0.0,
            packet_loss=round((timeouts / 3) * 100, 1),
            timed_out=(timeouts == 3)
        )
        hops.append(hop)

    return target_ip, hops


def _parse_linux_traceroute(output: str):
    """Parse Linux traceroute output."""
    hops = []
    target_ip = None

    ip_header = re.search(r'\(([^)]+)\)', output)
    if ip_header:
        target_ip = ip_header.group(1).strip()

    for line in output.split('\n')[1:]:
        hop_match = re.match(r'\s*(\d+)\s+(.*)', line)
        if not hop_match:
            continue

        hop_num = int(hop_match.group(1))
        rest = hop_match.group(2)

        if '* * *' in rest:
            hops.append(HopResult(hop_number=hop_num, timed_out=True, packet_loss=100.0))
            continue

        ip_match = re.search(_IP_PATTERN, rest)
        ip = ip_match.group(1) if ip_match and ('.' in ip_match.group(1) or ':' in ip_match.group(1)) else None
        rtts = [float(m) for m in re.findall(r'([\d.]+)\s*ms', rest)]
        timeouts = rest.count('*')

        hop = HopResult(
            hop_number=hop_num,
            ip_address=ip,
            rtts=rtts,
            avg_rtt=round(statistics.mean(rtts), 2) if rtts else None,
            min_rtt=min(rtts) if rtts else None,
            max_rtt=max(rtts) if rtts else None,
            jitter=round(statistics.stdev(rtts), 2) if len(rtts) > 1 else 0.0,
            packet_loss=round((timeouts / 3) * 100, 1),
            timed_out=(len(rtts) == 0)
        )
        hops.append(hop)

    return target_ip, hops


def _compute_deltas(hops: List[HopResult]):
    """Compute incremental latency deltas between consecutive hops."""
    prev_avg = 0.0
    for hop in hops:
        if hop.avg_rtt is not None:
            hop.latency_delta = round(max(0, hop.avg_rtt - prev_avg), 2)
            prev_avg = hop.avg_rtt
        else:
            hop.latency_delta = None


async def run_traceroute(target: str, max_hops: int = 30, timeout_ms: int = 3000) -> TraceResult:
    """Run traceroute to target and return parsed results."""
    system = platform.system().lower()

    if system == 'windows':
        cmd = ['tracert', '-d', '-h', str(max_hops), '-w', str(timeout_ms), target]
    else:
        cmd = ['traceroute', '-n', '-m', str(max_hops), '-w', str(max(1, timeout_ms // 1000)), target]

    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=120)
        output = stdout.decode('utf-8', errors='replace')

        if system == 'windows':
            target_ip, hops = _parse_windows_tracert(output)
        else:
            target_ip, hops = _parse_linux_traceroute(output)

        _compute_deltas(hops)

        return TraceResult(
            target=target,
            target_ip=target_ip,
            hops=hops,
            total_hops=len(hops),
            completed=bool(hops and hops[-1].ip_address == target_ip)
        )

    except asyncio.TimeoutError:
        return TraceResult(target=target, error="Traceroute timed out after 120 seconds")
    except FileNotFoundError:
        return TraceResult(target=target, error="traceroute/tracert command not found")
    except Exception as e:
        return TraceResult(target=target, error=str(e))


async def ping_hop(ip: str, count: int = 5) -> dict:
    """Ping a single IP and return latency statistics."""
    system = platform.system().lower()

    if system == 'windows':
        cmd = ['ping', '-n', str(count), '-w', '2000', ip]
    else:
        cmd = ['ping', '-c', str(count), '-W', '2', ip]

    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=30)
        output = stdout.decode('utf-8', errors='replace')

        rtts = [float(m) for m in re.findall(r'[=<](\d+(?:\.\d+)?)\s*ms', output)]

        if rtts:
            return {
                'ip': ip,
                'alive': True,
                'avg_rtt': round(statistics.mean(rtts), 2),
                'min_rtt': round(min(rtts), 2),
                'max_rtt': round(max(rtts), 2),
                'jitter': round(statistics.stdev(rtts), 2) if len(rtts) > 1 else 0.0,
                'packet_loss': round(((count - len(rtts)) / count) * 100, 1),
                'rtts': rtts
            }
        else:
            return {'ip': ip, 'alive': False, 'packet_loss': 100.0}

    except Exception:
        return {'ip': ip, 'alive': False, 'packet_loss': 100.0}
