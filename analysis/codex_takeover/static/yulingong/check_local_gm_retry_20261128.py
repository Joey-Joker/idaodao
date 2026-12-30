"""真实临时Coordinator的网页丢ACK验收；只在显式运行main时启动会话。"""
from collections import Counter
from hashlib import sha256
from http.server import ThreadingHTTPServer
from pathlib import Path
from queue import Empty, Queue
from types import SimpleNamespace
import copy
import json
import os
import subprocess
import sys
import threading
import time

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static')]
from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture
from gm_core import GM_VERSION, WALLETS, WALLET_LIMITS
from gm_server import handler_class
import yulingong_smelter as smelter

NODE = 'C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'


def main():
    output = (Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else
              Path(__file__).with_name('gm_retry_20261128'))
    output.mkdir(parents=True, exist_ok=True)
    browser_tmp = output / 'browser_tmp'
    browser_tmp.mkdir(exist_ok=True)
    fixture = LocalCoordinatorFixture()
    store = server = worker = browser = None
    report = dict(status='running', production_writes=False, timeout_seconds=90)
    checkpoints, duplicates = {}, []
    ack_counts, acks = Counter(), Queue()
    print(f'Artifacts: {output}', flush=True)
    try:
        fixture.setUp()
        c, game = fixture.c, fixture.game
        root = game.fixture.f.root.resolve()
        assert fixture.store.path.resolve().is_relative_to(root)
        game.enter(c)
        item = fixture.seed_smelter(balance=5000)
        store, bus = fixture.store, c.gm.bus
        assert bus.path.resolve().is_relative_to(root)
        assert c.gm.coordinator is c
        initial = copy.deepcopy(store.state)
        initial_forge = initial.travel['yulingong']['local']['forge']
        initial_fire = initial.travel['instance']['yulingong']['fire']
        assert initial_forge['roll'] == 0 and initial_forge['pending'] is None
        assert not initial_forge['items'] and not initial.gm_history
        assert (initial_fire['phase'], initial_fire['quality'], initial_fire['iron']) == ('waiting', 0, 0)
        report.update(temporary_root=str(root), temporary_store=str(store.path),
                      temporary_bus=str(bus.path), clock='fixture clock held constant; no completed state seeded')
        c.gm.next_poll = c.gm.last_publish = 0
        c.gm.poll()
        role = copy.deepcopy(c.role)
        display_role = dict(actor_id=str(fixture.actor), name=role['name'],
                            career=c.profile['name'], level=role['level'])

        def state(_actor=None):
            return dict(roles=[display_role], selected=bus.read_snapshot(fixture.actor),
                        history=bus.history(), game_running=True, gm_version=GM_VERSION,
                        live_gm_version=GM_VERSION, active_actor=str(fixture.actor),
                        currencies=WALLETS, wallet_limits=WALLET_LIMITS,
                        effect_filters={}, worker_error=None)

        app = SimpleNamespace(token='isolated-gm-retry-20261128', bus=bus,
                              catalog=c.active[2].catalog, state=state,
                              role=lambda actor: role if str(actor) == str(fixture.actor) else None,
                              stopping=threading.Event(),
                              find_items=lambda *_args: dict(items=[], total=0))
        base_handler = handler_class(app)

        class ObservedHandler(base_handler):
            def send(self, data, status=200, ctype='application/json; charset=utf-8'):
                super().send(data, status, ctype)
                if self.path == '/api/command' and status == 200:
                    acks.put(data['id'])

        def collect_acks():
            while True:
                try:
                    request_id = acks.get_nowait()
                except Empty:
                    break
                ack_counts[request_id] += 1
                if ack_counts[request_id] == 2:
                    checkpoint = checkpoints[request_id]
                    current = sha256(store.path.read_bytes()).hexdigest()
                    assert current == checkpoint['save_sha256'], (request_id, checkpoint, current)
                    assert bus.get(request_id)['state'] == 'applied'
                    duplicates.append(dict(request_id=request_id, save_sha256=current,
                                           byte_identical_after_retry=True))
                assert ack_counts[request_id] <= 2, (request_id, ack_counts)

        server = ThreadingHTTPServer(('127.0.0.1', 0), ObservedHandler)
        server.daemon_threads = True
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        command = [NODE, str(Path(__file__).with_suffix('.cjs')),
                   f'http://127.0.0.1:{server.server_port}/', str(output), str(item.guid)]
        environment = dict(os.environ, TEMP=str(browser_tmp), TMP=str(browser_tmp))
        print(f'Temporary Coordinator: {store.path}; browser deadline=90s', flush=True)
        with (output / 'browser.log').open('w', encoding='utf-8') as log:
            browser = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                       env=environment, creationflags=subprocess.CREATE_NO_WINDOW)
            deadline = time.monotonic() + 90
            while True:
                collect_acks()
                if browser.poll() is not None:
                    break
                if time.monotonic() >= deadline:
                    raise TimeoutError(f'Browser exceeded 90s; live stages: {output / "browser.log"}')
                c.gm.next_poll = 0
                c.gm.poll()
                for row in bus.history():
                    assert row['state'] != 'error', row
                    if row['state'] == 'applied' and row['id'] not in checkpoints:
                        raw = store.path.read_bytes()
                        document = fixture.assert_saved()
                        assert row['id'] in document['gm_history']
                        assert document['gm_history'] == store.state.gm_history
                        forge = store.state.travel['yulingong']['local']['forge']
                        fire = store.state.travel['instance']['yulingong']['fire']
                        checkpoints[row['id']] = dict(
                            command=row['command'], save_sha256=sha256(raw).hexdigest(),
                            currency=store.state.wallets[smelter.CURRENCY],
                            roll=forge['roll'], pending=copy.deepcopy(forge['pending']),
                            fire=copy.deepcopy(fire))
                        if row['command']['operation'] in ('smelt', 'forge'):
                            (output / ('committed_' + row['command']['operation'] + '.json')).write_bytes(raw)
                time.sleep(.03)
        collect_acks()
        print((output / 'browser.log').read_text(encoding='utf-8'), flush=True)
        assert browser.returncode == 0, f'browser exit={browser.returncode}; see {output / "browser.log"}'
        result = json.loads((output / 'browser_result.json').read_text(encoding='utf-8'))
        history = bus.history()
        assert len(history) == len(checkpoints) == 6
        assert len(result['posts']) == sum(ack_counts.values()) == 8
        assert {r['id'] for r in history} == {r['request_id'] for r in result['posts']}
        assert all(row['state'] == 'applied' for row in history)
        assert len(duplicates) == len(result['dropped']) == 2
        assert {row['request_id'] for row in duplicates} == {row['request_id'] for row in result['dropped']}
        saved = store.state
        document = fixture.assert_saved()
        forge = saved.travel['yulingong']['local']['forge']
        fire = saved.travel['instance']['yulingong']['fire']
        assert saved.wallets[smelter.CURRENCY] == 4800
        assert forge['roll'] == 1 and forge['pending'] is None
        assert set(forge['items'][str(item.guid)]) == {'21011'}
        assert (fire['phase'], fire['temp'], fire['quality'], fire['iron']) == ('forging', 710, 20, 1)
        assert len(saved.gm_history) == 6
        assert saved.travel['yulingong']['local']['receipts'] == initial.travel['yulingong']['local']['receipts']
        assert document['gm_history'] == saved.gm_history
        bridge_errors = [event for event in game.fixture.events
                         if event[0] and event[0][0] == 'gm_bridge_error']
        assert not bridge_errors, bridge_errors
        report.update(status='passed', currency=4800, roll=1, fire=fire,
                      checkpoints=checkpoints, duplicates=duplicates,
                      http_ack_counts=dict(ack_counts), browser=result, history=history)
    except Exception as error:
        report.update(status='failed', error=f'{type(error).__name__}: {error}',
                      checkpoints=checkpoints, duplicates=duplicates)
        raise
    finally:
        if browser is not None and browser.poll() is None:
            browser.kill()
            browser.wait(timeout=5)
        if server is not None:
            server.shutdown()
            server.server_close()
            worker.join(timeout=3)
        try:
            if store is not None:
                (output / 'temporary_final_save.json').write_bytes(store.path.read_bytes())
        finally:
            fixture.doCleanups()
            (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            print(f'Result: {report["status"]}; {output / "report.json"}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
