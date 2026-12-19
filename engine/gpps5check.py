# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""PS5 connection check (Garage Pro): every reason a PS5 download or send back is known to fail, checked in one go,
each with one plain fix. GET /api/gp/ps5check (app_compare.ps5check_view) runs it; ui/ps5.html shows it.

It reads only: it finds the PS5, asks it the discovery question on UDP 1006 (what the Connect step does), reads the
routes, the network adapters and (Windows) the firewall rules. It changes nothing; the one fix it offers a button for
(the Windows firewall rules) is Save Garage's own POST /api/firewall/allow, on the player's click.

Why each check is here (the reports behind them):
- ps5: no PS5 found. Off, in rest mode with the network off, or on another network.
- network: the PS5 and this computer on two networks (19 Dec 2026: 172.17.0.5 and 192.168.2.77, two routers; the
  download went, every send back ended in NW-102264-5). The PS5 has to connect back to this computer to receive.
- answer: the PS5 found before doesn't answer now (asleep, or its address changed).
- vpn: a VPN or proxy adapter (Save Garage's NW_CHECKS first step: TUN and system proxy modes carry the PS5's connection away).
- firewall: Windows, the inbound rules pairing and sending need, or a Public network (GitHub #333, #345).
- ipv6: no IPv6 on the adapter toward the PS5. Sending back uses it first; Save Garage falls back to IPv4 on its own
  (1.57.0), so this is a note, not a failure.
- saveonps5: always shown before sending: a GTA VI save still on the PS5 makes it refuse (CE-120064-3).

Each check: {'id', 'status': ok | warn | fail | skip, 'data': {...}, 'fix': action id or None}. The page words them.
"""
import ipaddress
import re
import subprocess
import sys

VPN_WORDS = re.compile(r'vpn|tap-|tap |tun|wireguard|wg\d|tailscale|zerotier|nordlynx|openvpn|anyconnect|proton|'
                       r'hamachi|radmin|forticlient|globalprotect|pangp|warp|cloudflare|mullvad|expressvpn|surfshark|'
                       r'clash|v2ray|sing-box|hotspot shield|windscribe|utun', re.I)


def _private(ip):
    try:
        a = ipaddress.ip_address(ip)
        return a.is_private and not a.is_loopback and not a.is_link_local
    except ValueError:
        return False


def same_network(mine, host):
    """Whether two IPv4 addresses share a /24 (what Save Garage's same_subnet checks), or None if either is missing."""
    if not mine or not host:
        return None
    return mine.rsplit('.', 1)[0] == host.rsplit('.', 1)[0]


def vpn_adapters(run=subprocess.run, platform=sys.platform):
    """Names of network adapters that look like a VPN or proxy tunnel and are up with an address. Best effort: [] when
    they can't be read."""
    try:
        if platform == 'win32':
            out = run(['powershell', '-NoProfile', '-Command',
                       "Get-NetAdapter | Where-Object Status -eq 'Up' | ForEach-Object { $_.Name + ' | ' + $_.InterfaceDescription }"],
                      capture_output=True, text=True, timeout=12, stdin=subprocess.DEVNULL,
                      creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
            return sorted({ln.split(' | ')[0].strip() for ln in out.splitlines() if ln.strip() and VPN_WORDS.search(ln)})
        if platform == 'darwin':
            out = run(['/sbin/ifconfig'], capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL).stdout
            names, cur = set(), None
            for ln in out.splitlines():
                m = re.match(r'^(\S+):', ln)
                if m:
                    cur = m.group(1)
                elif cur and cur.startswith(('utun', 'tun', 'tap', 'ppp', 'ipsec')) and re.search(r'\binet \d', ln):
                    names.add(cur)          # a tunnel with an IPv4 address: a VPN (macOS's own utuns carry IPv6 only)
            return sorted(names)
        out = run(['ip', '-o', 'link', 'show', 'up'], capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL).stdout
        return sorted({m.group(1) for m in re.finditer(r'^\d+:\s*([^:@\s]+)', out, re.M) if VPN_WORDS.search(m.group(1))})
    except (OSError, subprocess.SubprocessError):
        return []


def run_checks(console, route_ip, probe, discover, firewall, ipv6, proxy, vpn, platform=sys.platform):
    """The checks, in the order a player fixes them. console: the PS5 in use ({'host', 'name'}) or None; route_ip(host),
    probe(host) -> answer or None, discover() -> [consoles], firewall() -> winfirewall.status or None, ipv6(host) ->
    bool or None, proxy: bool, vpn() -> [names]. Every callable may raise: that check is then skipped."""
    out = []

    def add(cid, status, data=None, fix=None):
        out.append({'id': cid, 'status': status, 'data': data or {}, 'fix': fix})

    found = None
    if console and console.get('host'):
        try:
            found = probe(console['host'])
        except Exception:
            found = None
        if found:
            found = dict(found, host=console['host'])
    if not found:
        try:
            cons = discover() or []
        except Exception:
            cons = []
        if cons:
            found = cons[0]
    if found:
        add('ps5', 'ok', {'name': found.get('name') or (console or {}).get('name') or 'PS5', 'host': found.get('host')})
    elif console and console.get('host'):
        add('ps5', 'fail', {'name': console.get('name') or 'PS5', 'host': console['host'], 'known': True}, 'find')
    else:
        add('ps5', 'fail', {}, 'find')

    host = (found or console or {}).get('host')
    mine = None
    if host:
        try:
            mine = route_ip(host)
        except Exception:
            mine = None
    same = same_network(mine, host)
    if host is None:
        add('network', 'skip')
    elif same is False:
        add('network', 'fail', {'ps5': host, 'pc': mine})
    elif same:
        add('network', 'ok', {'ps5': host, 'pc': mine})
    else:
        add('network', 'skip', {'ps5': host})

    try:
        names = vpn() or []
    except Exception:
        names = []
    if names or proxy:
        add('vpn', 'warn', {'adapters': names[:4], 'proxy': bool(proxy)})
    else:
        add('vpn', 'ok')

    if platform == 'win32':
        try:
            fw = firewall() or {}
        except Exception:
            fw = {}
        if not fw.get('checked'):
            add('firewall', 'skip')
        elif fw.get('needsRules') or fw.get('public'):
            add('firewall', 'fail', {'public': bool(fw.get('public')), 'missing': bool(fw.get('needsRules'))}, 'firewall')
        elif fw.get('thirdParty'):
            add('firewall', 'warn', {'thirdParty': list(fw.get('thirdParty'))[:3]})
        else:
            add('firewall', 'ok')
    else:
        add('firewall', 'skip')

    if host:
        try:
            v6 = ipv6(host)
        except Exception:
            v6 = None
        add('ipv6', 'ok' if v6 else 'warn' if v6 is False else 'skip')
    else:
        add('ipv6', 'skip')

    add('saveonps5', 'info')
    worst = 'fail' if any(c['status'] == 'fail' for c in out) else 'warn' if any(c['status'] == 'warn' for c in out) else 'ok'
    return {'status': worst, 'checks': out}
