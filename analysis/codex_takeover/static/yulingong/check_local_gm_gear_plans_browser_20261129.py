"""待排程的真实GMApp/网页装备方案验收；仅main创建临时Coordinator与浏览器。"""
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
from http.server import ThreadingHTTPServer
from pathlib import Path
import copy
import json
import os
import subprocess
import sys
import threading
import time
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static')]
from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture
from static.yulingong.check_local_gmapp_bridge_20261128 import runtime_guard
import gm_core
import gm_server
import native_gameplay
from offline_owner_lock import offline_lock
import yulingong_gear as gear
import yulingong_plans as plans

NODE = 'C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
SOURCE_NAMES = ('gm_core.py', 'gm_ui.js', 'gm_server.py', 'native_yulingong.py',
                'native_growth_profile.py', 'native_purchase_store.py', 'yulingong_state.py',
                'yulingong_gear.py', 'yulingong_plans.py', 'yulingong_season.py',
                'yulingong_history.py', 'yulingong_growth.py')


def main():
    output = (Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else
              CORE / 'static/yulingong' / time.strftime('gm_gear_plans_browser_%Y%m%d_%H%M%S'))
    output.mkdir(parents=True, exist_ok=False)
    sources = {name: sha256((CORE / name).read_bytes()).hexdigest() for name in SOURCE_NAMES}
    fixture = LocalCoordinatorFixture()
    app = server = serving = worker = browser = guard = root = None
    checkpoints, duplicates, counts, fault = {}, [], Counter(), {}
    report = dict(status='started', sources_before=sources, production_writes=False,
        app_class='gm_server.GMApp', timeout_seconds=180,
        patches=['fixture native_gameplay.HERE/controlled clock/TerrainBridge samples',
                 'gm_core.HERE and gm_server.HERE -> fixture temporary root',
                 'one real SQLite ACK error after first plan1 load Store commit',
                 'browser aborts first card exchange ACK after real apply; holds previous state until same-ID retry'],
        seeded_evidence_boundary='Only temporary currency is seeded; cards/materials are acquired through real UI transactions. Training entry uses the real native request handler; no battle victory is synthesized.',
        coverage_boundary='Real GMApp/handler/HTTP/browser/CommandBus/LiveGM/disk Store. No native client, real save, fuse or voucher-open runtime claim.')

    def stop():
        if browser is not None and browser.poll() is None:
            browser.kill(); browser.wait(timeout=5)
        if app is not None:
            app.stopping.set()
        if server is not None:
            if serving is not None and serving.is_alive():
                server.shutdown()
            server.server_close()
        for thread in (serving, worker):
            if thread is not None:
                thread.join(timeout=5)
                assert not thread.is_alive(), thread.name

    print('Artifacts: ' + str(output), flush=True)
    try:
        fixture.setUp()
        root = fixture.game.fixture.f.root.resolve()
        assert native_gameplay.HERE.resolve() == root
        assert fixture.store.path.resolve().is_relative_to(root)
        guard = runtime_guard(root)
        with ExitStack() as stack:
            stack.enter_context(patch.object(gm_server, 'HERE', root))
            stack.enter_context(patch.object(gm_core, 'HERE', root))
            for name in ('gm_panel.html', 'gm_ui.js'):
                (root / name).write_bytes((CORE / name).read_bytes())
            fixture.game.enter(fixture.c)
            c, store = fixture.c, fixture.store
            draft = copy.deepcopy(store.state)
            draft.wallets[gear.CURRENCY] = 100000
            store._commit(draft)
            c.active[2]._restore()
            baseline_world = copy.deepcopy(c.profile)
            context = fixture.challenge(training=True)
            fixture.arrive(context)
            assert context['yulingong']['training']
            assert not store.state.gm_history
            before_currency = store.state.wallets[gear.CURRENCY]
            before_guids = set(store.inventory_guids(store.state))
            before_materials = {tid: fixture.material_count(tid) for tid in (19000, 19699)}
            roles = (root / 'offline_roles.json').read_bytes()
            assert not list((root / 'gm_backups').rglob('*'))
            app = gm_server.GMApp()
            assert type(app) is gm_server.GMApp
            assert type(c.gm) is gm_core.LiveGM and c.gm.coordinator is c
            assert app.bus.path.resolve() == c.gm.bus.path.resolve() == root / 'gm_commands.sqlite3'
            assert app.role(str(fixture.actor))['actor_id'] == fixture.actor
            assert stack.enter_context(offline_lock(root))
            assert app.state()['game_running'] is True
            stack.callback(stop)
            worker = threading.Thread(target=app.offline_worker, daemon=True, name='gear-plans-gmapp-offline')
            worker.start()
            original_finish = c.gm.bus.finish

            def finish(request_id, status, result):
                command = c.gm.bus.get(request_id)['command']
                if (status == 'applied' and command['action'] == 'yulingong_plans'
                        and command['operation'] == 'load' and command['plan_slot'] == 1):
                    current = sha256(store.path.read_bytes()).hexdigest()
                    if not fault:
                        fault.update(request_id=request_id, saved_sha256=current)
                        with c.gm.bus.connect() as db:
                            db.execute('SELECT * FROM gear_plans_missing_ack_table')
                    assert request_id == fault['request_id']
                    assert current == fault['saved_sha256']
                    fault['retry_preserved_store_bytes'] = True
                if status == 'error':
                    assert command['action'] == 'yulingong_gear' and command['operation'] == 'decompose', command
                    assert request_id not in store.state.gm_history
                return original_finish(request_id, status, result)

            stack.enter_context(patch.object(c.gm.bus, 'finish', side_effect=finish))
            base = gm_server.handler_class(app)

            class ObservedHandler(base):
                def send(self, data, status=200, ctype='application/json; charset=utf-8'):
                    if self.path == '/api/command' and status == 200:
                        request_id = data['id']; counts[request_id] += 1
                        if counts[request_id] == 2:
                            duplicates.append(dict(request_id=request_id,
                                saved_sha256=sha256(store.path.read_bytes()).hexdigest()))
                    return super().send(data, status, ctype)

            server = ThreadingHTTPServer(('127.0.0.1', 0), ObservedHandler)
            server.daemon_threads = True
            serving = threading.Thread(target=server.serve_forever, daemon=True, name='gear-plans-gmapp-http')
            serving.start()
            scratch = root / 'gear_plans_browser'; scratch.mkdir()
            environment = dict(os.environ, TEMP=str(scratch), TMP=str(scratch))
            c.gm.next_poll = c.gm.last_publish = 0; c.gm.poll()
            command = [NODE, str(Path(__file__).with_suffix('.cjs')),
                       f'http://127.0.0.1:{server.server_port}/', str(scratch)]
            print('Real GMApp + browser; temporary Store: ' + str(store.path), flush=True)
            with (scratch / 'browser.log').open('w', encoding='utf8') as log:
                browser = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                    env=environment, creationflags=subprocess.CREATE_NO_WINDOW)
                deadline = time.monotonic() + 180
                while browser.poll() is None:
                    assert time.monotonic() < deadline, 'browser exceeded 180 seconds'
                    c.gm.next_poll = 0; c.gm.poll()
                    for row in app.bus.history():
                        action = row['command']
                        if row['state'] == 'error':
                            assert action['action'] == 'yulingong_gear' and action['operation'] == 'decompose', row
                        if row['state'] in ('applied', 'error') and row['id'] not in checkpoints:
                            document = fixture.assert_saved()
                            assert (row['id'] in document['gm_history']) == (row['state'] == 'applied')
                            checkpoints[row['id']] = dict(command=action, state=row['state'],
                                currency=store.state.wallets[gear.CURRENCY],
                                saved_sha256=sha256(store.path.read_bytes()).hexdigest(),
                                profile=dict(primary=list(c.profile['primary']), fight=list(c.profile['fight'])),
                                rating=plans.rating(c.profile))
                    time.sleep(.03)
            print((scratch / 'browser.log').read_text(encoding='utf8'), flush=True)
            assert browser.returncode == 0, browser.returncode
            result = json.loads((scratch / 'browser_result.json').read_text(encoding='utf8'))
            history = app.bus.history()
            assert len(history) == len(checkpoints) == 13
            assert len(store.state.gm_history) == 12
            assert sum(row['state'] == 'error' for row in history) == 1
            assert len(duplicates) == 1 and fault['retry_preserved_store_bytes']
            duplicate = duplicates[0]
            assert duplicate['saved_sha256'] == checkpoints[duplicate['request_id']]['saved_sha256']
            spent = sum(receipt['result']['outcome'].get('cost', 0)
                        for receipt in store.state.gm_history.values())
            assert store.state.wallets[gear.CURRENCY] == before_currency - spent
            key = result['item_guid']; assert type(key) is str and int(key) > 2**53
            assert int(key) not in before_guids
            item = next(item for item in store.state.items if item.guid == int(key))
            assert item.position == result['bag_pos'] and item.flags == 1
            local = store.state.travel['yulingong']['local']
            assert local['gear']['items'][key]['level'] == 6
            expected_materials = Counter(before_materials)
            for receipt in store.state.gm_history.values():
                command, outcome = receipt['command'], receipt['result']['outcome']
                if command['action'] == 'yulingong_gear':
                    if command['operation'] == 'exchange' and command['kind'] in ('19000', '19699'):
                        expected_materials[int(command['kind'])] += command['count']
                    expected_materials.subtract({int(tid): n for tid, n in outcome.get('consumed', {}).items()})
            for tid, count in expected_materials.items():
                assert fixture.material_count(tid) == count
            assert local['plans']['selected'] == 1 and set(local['plans']['entries']) == {'1'}
            assert local['plans']['entries']['1']['name'] == '网页常用'
            loads = {entry['command']['plan_slot']: entry for entry in checkpoints.values()
                     if entry['command']['action'] == 'yulingong_plans' and entry['command']['operation'] == 'load'}
            assert loads[1]['profile'] != loads[2]['profile']
            assert loads[1]['rating']['zhanli'] > loads[2]['rating']['zhanli']
            rejected = next(entry for entry in checkpoints.values() if entry['state'] == 'error')
            assert rejected['saved_sha256'] == loads[1]['saved_sha256']
            saved = store.path.read_bytes()
            selected = app.state(str(fixture.actor))['selected']
            assert selected['yulingong_gear'] == gear.panel_snapshot(store.state, protected_guids=plans.referenced_guids(store.state.travel))
            assert selected['yulingong_plans'] == plans.panel_snapshot(store.state, c.profile)
            reopened = app.mall_for(app.role(str(fixture.actor)))
            assert reopened.store.path.resolve() == store.path.resolve()
            assert reopened.store.state.travel['yulingong'] == store.state.travel['yulingong']
            assert reopened.store.state.gm_history == store.state.gm_history
            assert reopened.store.state.wallets == store.state.wallets
            assert store.path.read_bytes() == saved
            errors = [e for e in fixture.game.fixture.events if e[0] and e[0][0] == 'gm_bridge_error']
            assert len(errors) == 1 and 'gear_plans_missing_ack_table' in str(errors[0]), errors
            fixture.quit(context)
            assert c.profile['primary'] == baseline_world['primary']
            assert c.profile['fight'] == baseline_world['fight']
            assert (root / 'offline_roles.json').read_bytes() == roles
            assert not list((root / 'gm_backups').rglob('*'))
            fixture.assert_saved()
            report.update(status='passed', temporary_root=str(root), temporary_store=str(store.path),
                browser=result, currency_before=before_currency, currency_after=store.state.wallets[gear.CURRENCY],
                currency_spent=spent, checkpoints=checkpoints, duplicate_http=duplicates, sqlite_fault=fault,
                expected_injected_bridge_errors=errors, databases=sorted(guard['databases']),
                runtime_files=sorted(guard['files']), roles_unchanged=True, no_backups_created=True,
                fresh_disk_store_preserves_bytes=True, native_exit_clears_local_profile=True,
                store_sha256=sha256(store.path.read_bytes()).hexdigest())
    except Exception as error:
        report.update(status='failed', error=f'{type(error).__name__}: {error}')
        raise
    finally:
        stop()
        if guard is not None:
            guard['active'] = False
        if root is not None:
            for name in ('browser.log', 'browser_result.json', 'gear_plans_final.png'):
                path = root / 'gear_plans_browser' / name
                if path.is_file():
                    (output / name).write_bytes(path.read_bytes())
        fixture.doCleanups()
        report['temporary_root_removed'] = root is None or not root.exists()
        report['sources_after'] = {name: sha256((CORE / name).read_bytes()).hexdigest() for name in SOURCE_NAMES}
        report['sources_unchanged'] = report['sources_after'] == sources
        if report['status'] == 'passed' and not report['sources_unchanged']:
            report.update(status='failed', error='Source changed during acceptance')
        (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
        print('Result: ' + report['status'] + '; ' + str(output / 'report.json'), flush=True)
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
