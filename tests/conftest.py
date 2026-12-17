# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.56.0: a download decrypts one more save in the background (app.request_decrypt). A test that ends while one still
runs would have it finish during the next test, so each test waits for it to end."""
import os
import sys

import pytest

# 1.57.0: no test asks savegarage.dev for the 3D models' grant (engine/assetgrant.py), even in a checkout that has a
# relay.token; tests/test_assetgate_157.py gives the engine its own asker.
os.environ.setdefault('SAVEGARAGE_ASSET_GRANT_URL', 'off')
# the upstream updater tests run the official update code; tests/test_garagepro_fork.py checks the fork's own mode
os.environ.setdefault('GARAGE_PRO_OFFICIAL_UPDATES', '1')

# Garage Pro: the tests never reach the internet. Every fake (GarlicSaves, the backup service, a PS5, the local worker)
# listens on loopback, so only loopback stays reachable; anything else fails at once with "connection refused" instead
# of calling garlicsaves.com or discord.com for real. GARAGE_PRO_ALLOW_NETWORK=1 turns this off for a manual run.
OFFLINE = os.environ.get('GARAGE_PRO_ALLOW_NETWORK') != '1'
DEAD_PROXY = 'http://127.0.0.1:9'          # the discard port: nothing listens there, so a proxied request is refused
LOOPBACK = '127.0.0.1,localhost,::1,[::1]'

if OFFLINE:
    # child processes (curl, the engine's helper tools, Node) inherit these: curl and urllib honour the proxy variables,
    # Node's fetch does when NODE_USE_ENV_PROXY is set
    for name in ('HTTPS_PROXY', 'HTTP_PROXY', 'ALL_PROXY', 'https_proxy', 'http_proxy', 'all_proxy'):
        os.environ[name] = DEAD_PROXY
    for name in ('NO_PROXY', 'no_proxy'):
        os.environ[name] = LOOPBACK
    os.environ['NODE_USE_ENV_PROXY'] = '1'

    import ipaddress
    import socket

    def _local(address):
        """True for an address this machine answers itself: a Unix socket, loopback, or the unspecified address."""
        if not isinstance(address, tuple) or not address:
            return True                     # AF_UNIX path or something unusual: not a network call
        host = address[0]
        if host in ('localhost', ''):
            return True
        try:
            ip = ipaddress.ip_address(host.split('%', 1)[0])
        except ValueError:
            return False                    # a name: resolve-and-connect goes through getaddrinfo first, so refuse it
        return ip.is_loopback or ip.is_unspecified or (ip.version == 6 and ip.ipv4_mapped is not None
                                                        and ip.ipv4_mapped.is_loopback)

    _connect, _connect_ex = socket.socket.connect, socket.socket.connect_ex

    def _guarded_connect(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6) and not _local(address):
            raise ConnectionRefusedError(111, f'tests are offline (Garage Pro conftest): {address!r}')
        return _connect(self, address)

    def _guarded_connect_ex(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6) and not _local(address):
            return 111
        return _connect_ex(self, address)

    socket.socket.connect = _guarded_connect
    socket.socket.connect_ex = _guarded_connect_ex


@pytest.fixture(autouse=True)
def _no_save_left_decrypting():
    yield
    app = sys.modules.get('app')
    if app is not None and hasattr(app, 'decrypts_idle'):
        app.decrypts_idle(10)


# Garage Pro: tests that fail in Save Garage's own release too (tests/upstream_known_failures.txt) run as xfail, so a
# bug of Save Garage's does not stop Garage Pro's builds, and a fix there shows up as XPASS.
def _known_failures():
    path = os.path.join(os.path.dirname(__file__), 'upstream_known_failures.txt')
    try:
        with open(path, encoding='utf-8') as f:
            return {line.split()[0]: line for line in f if line.strip() and not line.startswith('#')}
    except OSError:
        return {}


def pytest_collection_modifyitems(config, items):
    known = _known_failures()
    for item in items:
        nodeid = item.nodeid if item.nodeid.startswith('tests/') else 'tests/' + item.nodeid
        if nodeid in known:
            item.add_marker(pytest.mark.xfail(reason='fails in Save Garage too: ' + known[nodeid].strip(), strict=False))
