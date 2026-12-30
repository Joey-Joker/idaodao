"""Verification suite for WFP dynamic isolation, Frida non-loopback Winsock guard,
and integrated console launch-error surfacing.
"""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import launcher_server
import offline_prototype
from native_local_server import connect_hook
from offline_wfp import WfpIsolationSession, probe_wfp_available


class TestWfpAndIsolation(unittest.TestCase):
    def test_wfp_live_kernel_isolation(self):
        ok, reason = probe_wfp_available()
        self.assertTrue(ok, f'WFP unavailable: {reason}')

        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(('8.8.8.8', 80))
        lan_ip = probe.getsockname()[0]
        probe.close()

        udp_srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_srv.bind((lan_ip, 0))
        udp_srv.settimeout(0.35)
        udp_port = udp_srv.getsockname()[1]

        tcp_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        tcp_srv.bind(('127.0.0.1', 0))
        tcp_srv.listen(2)
        tcp_port = tcp_srv.getsockname()[1]

        game_exe = HERE.parent.parent / 'XVersion' / 'WuXia_Client_dx12.exe'
        targets = [sys.executable] + ([str(game_exe)] if game_exe.is_file() else [])
        try:
            with WfpIsolationSession(targets) as wfp:
                info = wfp.summary()
                self.assertEqual(info['mode'], 'wfp_dynamic')
                self.assertEqual(info['filter_count'], len(targets) * 4)

                # Loopback TCP must pass
                with socket.create_connection(('127.0.0.1', tcp_port), timeout=1):
                    pass

                # Non-loopback TCP must fail with WSAEACCES (10013)
                with self.assertRaises(OSError) as ctx:
                    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    s.settimeout(1)
                    try:
                        s.connect(('1.1.1.1', 80))
                    finally:
                        s.close()
                self.assertEqual(ctx.exception.winerror, 10013)

                # Non-loopback UDP must be silently dropped by WFP kernel layer
                u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                try:
                    u.sendto(b'BLOCKED', (lan_ip, udp_port))
                finally:
                    u.close()
                with self.assertRaises(socket.timeout):
                    udp_srv.recvfrom(64)

            # After dynamic session closes, UDP must flow immediately (auto-cleaned)
            u2 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                u2.sendto(b'ALLOWED', (lan_ip, udp_port))
            finally:
                u2.close()
            data, _ = udp_srv.recvfrom(64)
            self.assertEqual(data, b'ALLOWED')
        finally:
            udp_srv.close()
            tcp_srv.close()

    def test_cleanup_skips_netfirewall_for_wfp_dynamic(self):
        token = uuid.uuid4().hex
        with tempfile.TemporaryDirectory() as td:
            runs = Path(td)
            rec_path = runs / f'{token}.json'
            record = {
                'token': token,
                'root': str(HERE.parent.parent),
                'group': 'Codex-Tianya-Offline-' + token,
                'state': 'running',
                'game_sha256': offline_prototype.WEGAME_20261223_EXE,
                'backup': str(runs / f'{token}.original.dat'),
                'snapshot': str(runs / f'{token}.candidate.dat'),
                'stop': str(runs / f'{token}.stop'),
                'install_pending': False,
                'isolation_mode': 'wfp_dynamic',
            }
            rec_path.write_text(json.dumps(record), encoding='utf-8')
            with mock.patch.object(offline_prototype, 'RUNS', runs), \
                 mock.patch.object(offline_prototype, 'powershell') as mock_ps:
                offline_prototype.cleanup(rec_path)
                mock_ps.assert_not_called()
            after = json.loads(rec_path.read_text(encoding='utf-8'))
            self.assertEqual(after['state'], 'complete')
            self.assertEqual(after['firewall_cleanup'], 'wfp_dynamic_auto')


class TestFridaWinsockGuard(unittest.TestCase):
    def test_non_loopback_v4_and_v6_blocked(self):
        js = connect_hook(61234)
        harness = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const hook = fs.readFileSync(0, 'utf8');
const hooks = {}, msgs = [];
class Ptr {
  constructor(buf, off = 0) { this.buf = buf; this.off = off; }
  add(n) { return new Ptr(this.buf, this.off + n); }
  readU16() { return this.buf.readUInt16LE(this.off); }
  readU8() { return this.buf[this.off]; }
  writeU8(v) { this.buf[this.off] = v; }
  readByteArray(n) { return this.buf.subarray(this.off, this.off + n); }
  writeByteArray(v) { Buffer.from(v).copy(this.buf, this.off); }
}
const ctx = {
  ptr: v => ({ __ptr: v }),
  Process: { id: 100, getModuleByName: () => ({ getExportByName: n => n }) },
  Memory: { alloc: n => new Ptr(Buffer.alloc(n)) },
  Interceptor: { attach: (a, cb) => { hooks[a] = cb; } },
  Socket: { localAddress: () => ({ ip: '127.0.0.1', port: 50001 }), peerAddress: () => ({ ip: '127.0.0.1', port: 61234 }) },
  recv: () => {},
  send: m => msgs.push(m),
};
vm.runInNewContext(hook, ctx);

// 1. Non-loopback IPv4 (1.2.3.4:443) -> rewritten to 127.0.0.1:0, retval -1, lastError 10013
const rawV4 = Buffer.alloc(16);
rawV4.writeUInt16LE(2, 0); rawV4.writeUInt16BE(443, 2);
Buffer.from([1, 2, 3, 4]).copy(rawV4, 4);
const argsV4 = [{ toString: () => '0x10' }, new Ptr(rawV4), { toInt32: () => 16 }];
const invV4 = { lastError: 0 };
hooks.connect.onEnter.call(invV4, argsV4);
assert.equal(argsV4[1].buf.readUInt16BE(2), 0);
assert.deepEqual([...argsV4[1].buf.subarray(4, 8)], [127, 0, 0, 1]);
let replaced = null;
hooks.connect.onLeave.call(invV4, { toInt32: () => 0, replace: v => { replaced = v; } });
assert.equal(invV4.lastError, 10013);
assert.deepEqual(replaced, { __ptr: -1 });

// 2. Other loopback IPv4 (127.0.0.1:8080) -> untouched
const rawLb = Buffer.alloc(16);
rawLb.writeUInt16LE(2, 0); rawLb.writeUInt16BE(8080, 2);
Buffer.from([127, 0, 0, 1]).copy(rawLb, 4);
const origLb = new Ptr(rawLb);
const argsLb = [{ toString: () => '0x11' }, origLb, { toInt32: () => 16 }];
const invLb = { lastError: 42 };
hooks.connect.onEnter.call(invLb, argsLb);
assert.strictEqual(argsLb[1], origLb);
hooks.connect.onLeave.call(invLb, { toInt32: () => 0, replace: () => { throw new Error('must not replace'); } });
assert.equal(invLb.lastError, 42);

// 3. Non-loopback IPv6 (2606:4700::1:443) -> rewritten to [::1]:0, blocked
const rawV6 = Buffer.alloc(28);
rawV6.writeUInt16LE(23, 0); rawV6.writeUInt16BE(443, 2);
rawV6[8] = 0x26; rawV6[9] = 0x06; rawV6[23] = 1;
const argsV6 = [{ toString: () => '0x12' }, new Ptr(rawV6), { toInt32: () => 28 }];
const invV6 = { lastError: 0 };
hooks.WSAConnect.onEnter.call(invV6, argsV6);
assert.equal(argsV6[1].buf.readUInt16BE(2), 0);
assert.equal(argsV6[1].buf[8], 0);
assert.equal(argsV6[1].buf[23], 1);
let replaced6 = null;
hooks.WSAConnect.onLeave.call(invV6, { toInt32: () => 0, replace: v => { replaced6 = v; } });
assert.equal(invV6.lastError, 10013);
assert.deepEqual(replaced6, { __ptr: -1 });

// 4. Loopback IPv6 ([::1]:8080) -> untouched
const rawLb6 = Buffer.alloc(28);
rawLb6.writeUInt16LE(23, 0); rawLb6.writeUInt16BE(8080, 2);
rawLb6[23] = 1;
const origLb6 = new Ptr(rawLb6);
const argsLb6 = [{ toString: () => '0x13' }, origLb6, { toInt32: () => 28 }];
const invLb6 = { lastError: 7 };
hooks.WSAConnect.onEnter.call(invLb6, argsLb6);
assert.strictEqual(argsLb6[1], origLb6);
hooks.WSAConnect.onLeave.call(invLb6, { toInt32: () => 0, replace: () => { throw new Error('must not replace'); } });
assert.equal(invLb6.lastError, 7);

const blocked = msgs.filter(m => m.kind === 'non_loopback_blocked');
assert.equal(blocked.length, 2);
assert.equal(blocked[0].host, '1.2.3.4');
assert.equal(blocked[1].family, 23);
console.log('NODE_GUARD_OK');
"""
        proc = subprocess.run(
            ['node', '-e', harness],
            input=js.encode('utf-8'),
            capture_output=True,
            timeout=15,
            check=True,
        )
        self.assertIn('NODE_GUARD_OK', proc.stdout.decode('utf-8'))


class TestLauncherErrorSurfacing(unittest.TestCase):
    def test_summarize_and_read_error(self):
        s = launcher_server._summarize_launch_error(
            'RuntimeError: Firewall/preflight command failed: Firewall must already be enabled',
            time.time(),
        )
        self.assertIn('网络隔离初始化失败', s['title'])
        self.assertIn('Base Filtering Engine', s['hint'])

        with tempfile.TemporaryDirectory() as td:
            err_log = Path(td) / 'last_error.log'
            sess_log = Path(td) / 'last_session.log'
            err_log.write_text('RuntimeError: Administrator token required\n', encoding='utf-8')
            old_state = dict(launcher_server._LAUNCH_STATE)
            try:
                launcher_server._LAUNCH_STATE['started_at'] = time.time() - 1.0
                launcher_server._LAUNCH_STATE['dismissed_err_mtime'] = 0.0
                with mock.patch.object(launcher_server, 'LAST_ERROR_LOG', err_log), \
                     mock.patch.object(launcher_server, 'LAST_LOG', sess_log):
                    # Hidden while running
                    self.assertIsNone(launcher_server._read_recent_launch_error(True, False))
                    # Visible when stopped
                    err = launcher_server._read_recent_launch_error(False, False)
                    self.assertIsNotNone(err)
                    self.assertIn('管理员权限', err['title'])
                    # Hidden after dismiss
                    launcher_server._LAUNCH_STATE['dismissed_err_mtime'] = err_log.stat().st_mtime
                    self.assertIsNone(launcher_server._read_recent_launch_error(False, False))
            finally:
                launcher_server._LAUNCH_STATE.update(old_state)


if __name__ == '__main__':
    unittest.main(verbosity=2)
