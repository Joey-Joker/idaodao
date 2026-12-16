"""真实GMApp/HTTP/浏览器赛季验收；仅显式运行main时创建临时Coordinator。"""
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
from http.server import ThreadingHTTPServer
from pathlib import Path
import copy
import json
import os
import sqlite3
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
from yulingong_catalog import master_node_ids
import yulingong_growth as growth
import yulingong_plans as plans
from yulingong_season import panel_snapshot as season_panel

NODE = 'C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
SOURCE_NAMES = ('gm_core.py', 'gm_ui.js', 'gm_server.py', 'native_yulingong.py',
                'yulingong_season.py', 'yulingong_final.py', 'yulingong_growth.py',
                'yulingong_state.py', 'native_purchase_store.py', 'yulingong_plans.py',
                'yulingong_gear.py', 'yulingong_history.py',
                'static/yulingong/check_local_gm_season_browser_20261128.py',
                'static/yulingong/check_local_gm_season_browser_20261128.cjs')


def main():
    output = (Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else
              CORE / 'static/yulingong' / time.strftime('gm_season_browser_%Y%m%d_%H%M%S'))
    output.mkdir(parents=True, exist_ok=False)
    sources = {name: sha256((CORE / name).read_bytes()).hexdigest() for name in SOURCE_NAMES}
    drift_names = sorted({path.name for pattern in ('native_entry*.py', 'native_*phase*.py',
        'native_*owner*.py', 'offline_owner_lock.py', '*tianbofu*.py')
        for path in CORE.glob(pattern) if path.is_file()})
    drift_before = {name: sha256((CORE / name).read_bytes()).hexdigest() for name in drift_names}
    fixture = LocalCoordinatorFixture()
    app = server = serving = worker = browser = guard = root = None
    report = dict(status='started', production_writes=False, sources_before=sources,
        app_class='gm_server.GMApp', timeout_seconds=120,
        patches=['fixture native_gameplay.HERE/controlled clock/TerrainBridge samples',
                 'gm_core.HERE and gm_server.HERE mapped to temporary fixture root',
                 'inherit SQLite status ACK fails once after actual host Store commit',
                 'browser claim ACK loss plus delayed pre-claim state response until same-ID retry'],
        seeded_evidence_boundary='Historical ten-stage master and capped local growth are setup fixtures, not gameplay completion; battle rating is composed by the real provider.',
        coverage_boundary='Actual GMApp/HTTP/UI/CommandBus/LiveGM/disk Store; no native client or real save access.')
    checkpoints, duplicates, counts, fault = {}, [], Counter(), {}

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
            draft.travel['yulingong']['cleared_nodes'] = master_node_ids(10)
            draft.wallets[growth.CURRENCY] = 100000
            growth.add_exp(draft, 2**63 - 1)
            for category in growth.panel_snapshot(draft)['categories']:
                for talent in category['talents']:
                    tid = talent['talent_id']
                    row = next(t for group in growth.panel_snapshot(draft)['categories']
                               for t in group['talents'] if t['talent_id'] == tid)
                    if row['can_unlock']:
                        growth.unlock_talent(draft, tid)
                        for _ in range(row['max_level'] - 1):
                            growth.upgrade_talent(draft, tid)
            profile, draft.powers = c.yulingong.prepare_profile(draft)
            store._commit(draft)
            c.active[2]._restore()
            c.yulingong.post_commit(profile)
            fixture.query()
            initial_panel = season_panel(store.state)
            actual_rating = plans.rating(c.profile)
            assert initial_panel['highest_zhanli'] == actual_rating['zhanli']
            assert plans.panel_snapshot(store.state, c.profile)['rating'] == actual_rating
            assert initial_panel['highest_level'] == 10 and initial_panel['settle_enabled']
            assert initial_panel['claim']['eligible'] and initial_panel['inherit']['eligible'], initial_panel
            assert not store.state.gm_history
            before_wallets = dict(store.state.wallets)
            before_items = {(item.template_id, item.flags): item.count for item in store.state.items}
            role_bytes = (root / 'offline_roles.json').read_bytes()
            backups = {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
                       for p in (root / 'gm_backups').rglob('*') if p.is_file()}
            app = gm_server.GMApp()
            assert type(app) is gm_server.GMApp
            assert app.bus.path.resolve() == c.gm.bus.path.resolve() == root / 'gm_commands.sqlite3'
            assert type(c.gm) is gm_core.LiveGM and c.gm.coordinator is c
            assert app.role(str(fixture.actor))['actor_id'] == fixture.actor
            assert stack.enter_context(offline_lock(root))
            assert app.state()['game_running'] is True
            stack.callback(stop)
            worker = threading.Thread(target=app.offline_worker, daemon=True, name='season-gmapp-offline')
            worker.start()
            original_finish = c.gm.bus.finish

            def finish(request_id, status, result):
                command = c.gm.bus.get(request_id)['command']
                if status == 'applied' and command['operation'] == 'inherit':
                    current = sha256(store.path.read_bytes()).hexdigest()
                    if not fault:
                        fault.update(request_id=request_id, saved_sha256=current)
                        with c.gm.bus.connect() as db:
                            db.execute('SELECT * FROM acceptance_missing_ack_table')
                    assert current == fault['saved_sha256']
                    fault['retry_preserved_store_bytes'] = True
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
            serving = threading.Thread(target=server.serve_forever, daemon=True, name='season-gmapp-http')
            serving.start()
            scratch = root / 'season_browser'; scratch.mkdir()
            environment = dict(os.environ, TEMP=str(scratch), TMP=str(scratch))
            c.gm.next_poll = c.gm.last_publish = 0; c.gm.poll()
            command = [NODE, str(Path(__file__).with_suffix('.cjs')),
                       f'http://127.0.0.1:{server.server_port}/', str(scratch)]
            print('Real GMApp + browser; temporary Store: ' + str(store.path), flush=True)
            with (scratch / 'browser.log').open('w', encoding='utf8') as log:
                browser = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                    env=environment, creationflags=subprocess.CREATE_NO_WINDOW)
                deadline = time.monotonic() + 120
                while browser.poll() is None:
                    assert time.monotonic() < deadline, 'browser exceeded 120 seconds'
                    c.gm.next_poll = 0; c.gm.poll()
                    for row in app.bus.history():
                        assert row['state'] != 'error', row
                        if row['state'] == 'applied' and row['id'] not in checkpoints:
                            assert row['id'] in fixture.assert_saved()['gm_history']
                            checkpoints[row['id']] = dict(command=row['command'],
                                saved_sha256=sha256(store.path.read_bytes()).hexdigest())
                    time.sleep(.03)
            print((scratch / 'browser.log').read_text(encoding='utf8'), flush=True)
            assert browser.returncode == 0, browser.returncode
            result = json.loads((scratch / 'browser_result.json').read_text(encoding='utf8'))
            assert len(app.bus.history()) == len(store.state.gm_history) == len(checkpoints) == 3
            assert len(duplicates) == 1
            for duplicate in duplicates:
                assert duplicate['saved_sha256'] == checkpoints[duplicate['request_id']]['saved_sha256']
            assert fault['retry_preserved_store_bytes']
            final = season_panel(store.state)
            expected_items = dict(before_items)
            for reward in (final['claim'], final['inherit']):
                for row in reward['currencies']:
                    before_wallets[row['wallet']] = before_wallets.get(row['wallet'], 0) + row['amount']
                for row in reward['items']:
                    key = row['template_id'], int(row['bound'])
                    expected_items[key] = expected_items.get(key, 0) + row['count']
            actual_items = Counter()
            for item in store.state.items:
                actual_items[item.template_id, item.flags] += item.count
            assert store.state.wallets == before_wallets
            assert dict(actual_items) == expected_items
            assert (root / 'offline_roles.json').read_bytes() == role_bytes
            assert backups == {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
                               for p in (root / 'gm_backups').rglob('*') if p.is_file()}
            saved = store.path.read_bytes()
            assert app.state(str(fixture.actor))['selected']['yulingong_season'] == final
            assert store.path.read_bytes() == saved
            errors = [e for e in fixture.game.fixture.events if e[0] and e[0][0] == 'gm_bridge_error']
            assert len(errors) == 1 and 'acceptance_missing_ack_table' in str(errors[0]), errors
            report.update(status='passed', initial=initial_panel, final=final, actual_rating=actual_rating,
                temporary_root=str(root), temporary_store=str(store.path),
                databases=sorted(guard['databases']), runtime_files=sorted(guard['files']),
                browser=result, duplicate_http=duplicates, sqlite_fault=fault,
                checkpoints=checkpoints, expected_injected_bridge_errors=errors,
                store_sha256=sha256(saved).hexdigest(), roles_unchanged=True,
                state_reads_preserve_bytes=True, backups_unchanged=True)
    except Exception as error:
        report.update(status='failed', error=f'{type(error).__name__}: {error}')
        raise
    finally:
        stop()
        if guard is not None:
            guard['active'] = False
        if root is not None:
            scratch = root / 'season_browser'
            for name in ('browser.log', 'browser_result.json', 'season_final.png'):
                path = scratch / name
                if path.is_file():
                    (output / name).write_bytes(path.read_bytes())
        fixture.doCleanups()
        report['temporary_root_removed'] = root is None or not root.exists()
        report['sources_after'] = {name: sha256((CORE / name).read_bytes()).hexdigest() for name in SOURCE_NAMES}
        report['sources_unchanged'] = report['sources_after'] == sources
        drift_after = {name: sha256((CORE / name).read_bytes()).hexdigest() for name in drift_names}
        loaded_paths = {str(Path(vars(module)['__file__']).resolve())
                        for module in tuple(sys.modules.values())
                        if module is not None and vars(module).get('__file__')}
        loaded_drift = [name for name in drift_names if str((CORE / name).resolve()) in loaded_paths]
        changed_drift = [name for name in drift_names if drift_before[name] != drift_after[name]]
        report['concurrent_source_drift'] = dict(before=drift_before, after=drift_after,
            loaded=loaded_drift, changed=changed_drift,
            loaded_changed=[name for name in changed_drift if name in loaded_drift])
        if report['status'] == 'passed' and not report['sources_unchanged']:
            report.update(status='failed', error='Source changed during acceptance')
        (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
        print('Result: ' + report['status'] + '; ' + str(output / 'report.json'), flush=True)
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
