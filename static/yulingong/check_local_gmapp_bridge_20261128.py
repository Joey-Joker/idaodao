"""真实GMApp构造/worker/HTTP到临时Coordinator的有界验收，不启动游戏。"""
from contextlib import ExitStack
from http.server import ThreadingHTTPServer
from pathlib import Path
import copy
import json
import os
import sys
import threading
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener
import uuid
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static')]
from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture
import gm_core
import gm_server
import native_gameplay
from native_growth_profile import apply_sources
from offline_owner_lock import offline_lock
import yulingong_protocol as wire
import yulingong_smelter as smelter


def runtime_guard(root):
    """真实文件/SQLite审计边界；拒绝越出临时根的写入及角色存档读取。"""
    control = dict(active=True, files=set(), databases=set())

    def checked(value, writing=False, database=False):
        if not isinstance(value, (str, bytes, os.PathLike)):
            return
        path = Path(os.fsdecode(value)).resolve()
        owned = path.is_relative_to(root)
        name = path.name.casefold()
        persistent = (name == 'offline_roles.json' or name.startswith('offline_inventory')
                      or name.startswith('role_inventory_') or name.endswith('.mall.json')
                      or name.startswith('gm_commands.sqlite3')
                      or 'offline_sessions' in path.parts)
        if not owned and (writing or database or persistent):
            raise RuntimeError(f'未隔离的运行路径：{path}')
        if owned and persistent:
            control['files'].add(str(path))
        if database:
            control['databases'].add(str(path))

    def audit(event, args):
        if not control['active']:
            return
        if event == 'open':
            mode, flags = args[1:3]
            writing = (isinstance(mode, str) and any(char in mode for char in 'wax+'))
            writing = writing or (isinstance(flags, int) and bool(
                flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)))
            checked(args[0], writing=writing)
        elif event == 'sqlite3.connect':
            checked(args[0], database=True)
        elif event in ('os.mkdir', 'os.remove', 'os.rmdir'):
            checked(args[0], writing=True)
        elif event in ('os.rename', 'os.replace'):
            checked(args[0], writing=True)
            checked(args[1], writing=True)

    sys.addaudithook(audit)
    return control


def main():
    fixture = LocalCoordinatorFixture()
    app = server = serving = worker = guard = None
    report = dict(status='started', production_writes=False, commands=[],
                  app_class='gm_server.GMApp',
                  patches=[
                      'fixture: native_gameplay.HERE -> fixture temporary root',
                      'fixture: real Portal(start_http=False), synthetic TerrainBridge samples and controlled clocks',
                      'script: gm_server.HERE -> fixture temporary root (roles/owner lock/HTTP assets)',
                      'script: gm_core.HERE -> fixture temporary root (default CommandBus database)',
                  ],
                  owner_signal='real offline_lock in fixture root; no process/lock/state/role/handler/bus mocks',
                  coverage_boundary=['GMApp constructor + offline_worker + actual handler/HTTP/LiveGM',
                                     'no fixed-port discovery/--open, native client, browser DOM or reconnect'])

    def stop_workers():
        if app is not None:
            app.stopping.set()
        if server is not None:
            if serving is not None and serving.is_alive():
                server.shutdown()
            server.server_close()
        for thread in (serving, worker):
            if thread is not None:
                thread.join(timeout=5)
                assert not thread.is_alive(), f'验收线程未退出：{thread.name}'

    try:
        fixture.setUp()
        root = fixture.game.fixture.f.root.resolve()
        assert native_gameplay.HERE.resolve() == root
        assert fixture.store.path.resolve().is_relative_to(root)
        guard = runtime_guard(root)
        report['root'] = str(root)
        report['store'] = str(fixture.store.path.resolve())
        with ExitStack() as stack:
            stack.enter_context(patch.object(gm_server, 'HERE', root))
            stack.enter_context(patch.object(gm_core, 'HERE', root))
            for name in ('gm_panel.html', 'gm_ui.js'):
                (root / name).write_bytes((CORE / name).read_bytes())
            assert gm_server.HERE == gm_core.HERE == native_gameplay.HERE == root
            fixture.game.enter(fixture.c)
            c = fixture.c
            item = fixture.seed_smelter(balance=5000)
            baseline = copy.deepcopy(c.profile)
            roles_before = (root / 'offline_roles.json').read_bytes()
            backups_before = {path.relative_to(root).as_posix(): path.read_bytes()
                              for path in (root / 'gm_backups').rglob('*') if path.is_file()}
            app = gm_server.GMApp()
            assert type(app) is gm_server.GMApp
            assert type(app.bus) is gm_core.CommandBus
            assert type(c.gm) is gm_core.LiveGM and c.gm.coordinator is c
            assert app.bus is not c.gm.bus
            assert app.bus.path.resolve() == c.gm.bus.path.resolve() == root / 'gm_commands.sqlite3'
            assert app.role(str(fixture.actor))['actor_id'] == fixture.actor
            assert [role['actor_id'] for role in app.roles()] == [fixture.actor]
            assert app.role(str(2**64 - 1)) is None
            offline_mall = app.mall_for(app.role(str(fixture.actor)))
            assert offline_mall.store.path.resolve() == fixture.store.path.resolve()
            assert offline_mall.items.save_path.resolve().is_relative_to(root)
            assert not app.bus.pending()
            assert not fixture.store.state.gm_history
            report['database'] = str(app.bus.path.resolve())
            report['real_offline_mall_store'] = str(offline_mall.store.path.resolve())

            owned = stack.enter_context(offline_lock(root))
            assert owned, '临时owner lock应当可获取'
            assert app.state()['game_running'] is True, '真实owner lock未被GMApp识别'
            # 异常时先停线程，再释放owner lock和路径映射，避免worker访问恢复后的真实根。
            stack.callback(stop_workers)
            worker = threading.Thread(target=app.offline_worker, name='gmapp-acceptance-offline', daemon=True)
            worker.start()
            server = ThreadingHTTPServer(('127.0.0.1', 0), gm_server.handler_class(app))
            server.daemon_threads = True
            serving = threading.Thread(target=server.serve_forever, name='gmapp-acceptance-http', daemon=True)
            serving.start()
            url = f'http://127.0.0.1:{server.server_port}'
            opener = build_opener(ProxyHandler({}))

            def http(path, payload=None, expected=200):
                headers = {'X-GM-Token': app.token, 'Origin': url}
                data = None
                if payload is not None:
                    headers['Content-Type'] = 'application/json'
                    data = json.dumps(payload).encode('utf8')
                request = Request(url + path, data=data, headers=headers)
                try:
                    response = opener.open(request, timeout=5)
                except HTTPError as error:
                    response = error
                with response:
                    raw = response.read().decode('utf8')
                    assert response.code == expected, (path, response.code, raw)
                    return json.loads(raw) if 'application/json' in response.headers['Content-Type'] else raw

            assert http('/health') == dict(app='tianya-local-gm', version=gm_core.GM_VERSION)
            page = http('/')
            assert app.token in page and '__GM_TOKEN__' not in page
            assert http('/gm_ui.js') == (root / 'gm_ui.js').read_text(encoding='utf8')
            c.gm.next_poll = c.gm.last_publish = 0
            c.gm.poll()
            unselected = http('/api/state')
            assert unselected['selected'] is None
            assert unselected['game_running'] is True
            assert unselected['active_actor'] == str(fixture.actor)
            assert [role['actor_id'] for role in unselected['roles']] == [str(fixture.actor)]
            actor_query = '/api/state?' + urlencode(dict(actor=str(fixture.actor)))

            def selected_state():
                c.gm.next_poll = c.gm.last_publish = 0
                c.gm.poll()
                state = http(actor_query)
                selected = state['selected']
                assert state['game_running'] and state['worker_error'] is None
                assert selected['actor_id'] == str(fixture.actor) and selected['online'] is True
                assert selected['name'] == app.role(str(fixture.actor))['name']
                assert selected['level'] == c.role['level']
                assert selected['yulingong_smelter'] == smelter.panel_snapshot(fixture.store.state)
                return state

            initial = selected_state()
            assert initial['selected']['yulingong_smelter']['currency'] == 5000
            invalid = http('/api/state?' + urlencode(dict(actor=str(2**64 - 1))), expected=400)
            assert invalid == {'error': '角色不存在'}
            assert (root / 'offline_roles.json').read_bytes() == roles_before
            catalog = http('/api/catalog?' + urlencode(dict(q='4030111', kind='equipment', page=0)))
            assert any(row['template_id'] == 4030111 for row in catalog['items'])

            def command(payload, *, probe_worker=False):
                request_id = uuid.uuid4().hex
                submitted = http('/api/command', dict(actor_id=str(fixture.actor),
                                                     command=payload, request_id=request_id))
                assert submitted['id'] == request_id
                assert app.bus.get(request_id)['state'] == 'pending'
                if probe_worker:
                    time.sleep(.85)
                    assert app.bus.get(request_id)['state'] == 'pending', app.bus.get(request_id)
                    assert worker.is_alive() and app.worker_error is None
                    report['offline_worker_respects_real_owner_lock'] = True
                c.gm.next_poll = 0
                packets = c.gm.poll()
                row = app.bus.get(request_id)
                assert row['state'] == 'applied', row
                fixture.assert_local_notice(packets)
                document = fixture.assert_saved()
                assert document['gm_history'] == fixture.store.state.gm_history
                receipt_command = (dict(action='yulingong_fire', operation=payload['operation'],
                                        instance=payload['instance_id'])
                                   if payload['action'] == 'yulingong_fire' else payload)
                assert fixture.store.state.gm_history[request_id]['command'] == receipt_command
                state = selected_state()
                assert any(row['id'] == request_id and row['state'] == 'applied' for row in state['history'])
                report['commands'].append(dict(id=request_id, command=payload, state='applied',
                                               packets=len(packets)))
                return packets, state['selected']

            common = dict(action='yulingong_smelter', item_guid=str(item.guid), bag_pos=item.position)
            packets, selected = command(dict(common, operation='smelt', forge_type=4, target_attr=21011),
                                        probe_worker=True)
            fixture.reply(packets, wire.FORGE_DO + 1)
            candidate = copy.deepcopy(fixture.store.state.travel['yulingong']['local']['forge']['pending'])
            assert candidate['guid'] == item.guid and candidate['target_attr'] == 21011
            assert selected['yulingong_smelter']['currency'] == 4800
            assert selected['yulingong_smelter']['pending']['guid'] == str(item.guid)
            assert c.profile['fight'] == baseline['fight']
            packets, selected = command(dict(common, operation='keep'))
            fixture.reply(packets, wire.FORGE_SAVE + 1)
            forge = fixture.store.state.travel['yulingong']['local']['forge']
            assert forge['pending'] is None and forge['roll'] == 1
            assert forge['items'][str(item.guid)] == {'21011': candidate['value']}
            assert selected['yulingong_smelter']['currency'] == 4800
            expected = apply_sources(baseline, [smelter._source(21011, candidate['value'])])
            for key in ('primary', 'fight', 'powers'):
                assert c.profile[key] == expected[key], key
            assert c.profile['fight'] != baseline['fight']
            assert c.active[0].entry_skills.profile['fight'] == c.active[1].profile['fight'] == c.gm.profile['fight'] == c.profile['fight']
            assert fixture.store.state.powers[0][1] == c.profile['powers'][0]
            instance_id = str(fixture.store.state.travel['instance']['id'])
            for operation, temp in (('start', 500), ('heat', 680), ('cool', 480)):
                _, selected = command(dict(action='yulingong_fire', operation=operation, instance_id=instance_id))
                fire = fixture.store.state.travel['instance']['yulingong']['fire']
                assert (fire['phase'], fire['temp'], fire['iron'], fire['quality']) == ('forging', temp, 2, 0)
                assert selected['yulingong_fire']['temp'] == temp
            history = app.bus.history()
            assert len(history) == len(fixture.store.state.gm_history) == len(report['commands']) == 5
            assert all(row['state'] == 'applied' for row in history)
            assert not app.bus.pending() and app.worker_error is None
            assert (root / 'offline_roles.json').read_bytes() == roles_before
            backups_after = {path.relative_to(root).as_posix(): path.read_bytes()
                             for path in (root / 'gm_backups').rglob('*') if path.is_file()}
            assert backups_after == backups_before, 'GMApp阶段新增或改变了夹具临时备份'
            saved_bytes = fixture.store.path.read_bytes()
            final = selected_state()
            assert fixture.store.path.read_bytes() == saved_bytes
            errors = [event for event in fixture.game.fixture.events
                      if event[0] and event[0][0] == 'gm_bridge_error']
            assert not errors, errors
            report.update(status='passed', currency_before=5000, currency_after=4800,
                          forge=copy.deepcopy(forge), fire=copy.deepcopy(fire), gm_receipts=5,
                          profile_verified=True, state_reads_preserve_save_bytes=True,
                          fixture_temporary_backups=len(backups_before), gm_commands_preserve_backups=True,
                          selected_actor=final['selected']['actor_id'],
                          runtime_files=sorted(guard['files']), databases=sorted(guard['databases']),
                          gm_bridge_errors=errors)
            http('/api/shutdown', {})
            serving.join(timeout=5)
            worker.join(timeout=5)
            assert app.stopping.is_set() and not serving.is_alive() and not worker.is_alive()
            report['http_shutdown_and_workers_joined'] = True
    except Exception as error:
        report.update(status='failed', error=f'{type(error).__name__}: {error}')
        raise
    finally:
        stop_workers()
        if guard is not None:
            guard['active'] = False
        fixture.doCleanups()
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
