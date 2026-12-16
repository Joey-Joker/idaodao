"""真实网页→HTTP→LiveGM→临时Store五模式验收；初始只添合法战牌与飞羽币。

--plan不加载Coordinator或启动浏览器；每次结果独立保留，不覆盖失败。
"""
import argparse
import copy
from datetime import datetime
import hashlib
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import threading
import time
import traceback
from types import SimpleNamespace
import uuid
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
NODE = Path('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe')
COSTS = {1: 100, 5: 100, 2: 300, 4: 200, 3: 200}
BALANCE = 20000
SOURCES = ('gm_ui.js', 'gm_panel.html', 'gm_core.py', 'gm_server.py',
           'native_yulingong.py', 'yulingong_smelter.py', 'yulingong_protocol.py',
           'native_purchase_store.py', 'career_session.py')


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')


def source_hashes():
    return {name: hashlib.sha256((CORE / name).read_bytes()).hexdigest() for name in SOURCES}


class TransactionAudit:
    def __init__(self, fixture, item, baseline, output):
        from native_growth_profile import apply_sources
        from yulingong_catalog import resources
        import yulingong_protocol
        import yulingong_smelter
        self.fixture, self.item, self.baseline, self.output = fixture, item, baseline, output
        self.forge, self.wire = yulingong_smelter, yulingong_protocol
        self.apply_sources, self.levels = apply_sources, resources()['forge_levels']
        self.records, self.seen = [], set()
        (output / 'transactions').mkdir()

    def check(self, row, before):
        f, c, forge = self.fixture, self.fixture.c, self.forge
        command, request_id = row['command'], row['id']
        record = dict(request_id=request_id, command=command, queue_state=row['state'],
                      result=row['result'], verified=False)
        self.records.append(record)
        evidence = self.output / 'transactions' / f'{len(self.records):03d}_{request_id}.json'
        try:
            assert row['state'] == 'applied', row
            assert command['action'] == 'yulingong_smelter', command
            assert command['item_guid'] == str(self.item.guid), command
            assert command['bag_pos'] == self.item.position, command
            after = f.store.state
            old = before.travel['yulingong']['local']['forge']
            new = after.travel['yulingong']['local']['forge']
            saved = old['items'].get(str(self.item.guid), {})
            receipt = after.gm_history[request_id]
            assert receipt['command'] == command
            assert set(after.gm_history) == set(before.gm_history) | {request_id}
            assert all(after.gm_history[key] == value for key, value in before.gm_history.items())
            reply = bytes.fromhex(receipt['result']['packets'][0])
            mode, operation = command.get('forge_type'), command['operation']
            if operation == 'smelt':
                assert int.from_bytes(reply[4:8], 'big') == self.wire.FORGE_DO + 1
                ret, success, guid, bag, pos = struct.unpack_from('>iBQii', reply, 12)
                assert success in (0, 1)
                assert new['roll'] == old['roll'] + 1
                assert new['items'] == old['items'], 'candidate became saved before keep'
                assert after.wallets == dict(before.wallets, **{forge.CURRENCY: before.wallets[forge.CURRENCY] - COSTS[mode]})
                candidate = new['pending']
                level = forge.forge_level(before.travel['yulingong']['forge_total_score'])
                config = self.levels[str(level)]
                if success:
                    assert candidate['guid'] == self.item.guid
                    assert (candidate['bag_type'], candidate['bag_pos'], candidate['forge_type']) == (2, self.item.position, mode)
                    if mode == 3:
                        assert len(saved) >= 2
                        assert candidate['target_attr'] == candidate['value'] == 0
                        assert candidate['attributes'].keys() == saved.keys()
                        assert sum(candidate['attributes'].values()) == sum(saved.values())
                        assert all(type(value) is int and 1 <= value <= 7 for value in candidate['attributes'].values())
                    elif mode == 2:
                        target = min((tier, int(attr)) for attr, tier in saved.items() if tier < 7)[1]
                        assert command['target_attr'] == 0, 'webpage must use automatic quench selection'
                        assert candidate['target_attr'] == target
                        assert candidate['value'] == min(7, saved[str(target)] + int(config['iForgeCuiLianAddLevel']))
                    else:
                        definition = forge._catalog()[0][self.item.template_id]
                        if mode == 4:
                            assert candidate['target_attr'] == command['target_attr']
                            assert command['target_attr'] in definition['attrs']
                        else:
                            assert mode in (1, 5) and command['target_attr'] == 0
                            weights = dict(zip(definition['attrs'], definition['weights']))
                            assert weights[candidate['target_attr']] > 0
                        assert 1 <= candidate['value'] <= min(7, level + 1)
                else:
                    assert mode == 2
                    assert new['pending'] == old['pending'], 'failed quench replaced existing candidate'
                record.update(success=bool(success), cost=COSTS[mode])
            else:
                assert operation in ('keep', 'discard')
                assert int.from_bytes(reply[4:8], 'big') == self.wire.FORGE_SAVE + 1
                ret, guid, bag, pos = struct.unpack_from('>iQii', reply, 12)
                candidate = old['pending']
                assert candidate is not None and candidate['guid'] == self.item.guid
                assert new['pending'] is None and new['roll'] == old['roll']
                assert after.wallets == before.wallets, 'keep/discard charged or refunded currency'
                expected = copy.deepcopy(old['items'])
                if operation == 'keep':
                    attrs = (dict(candidate['attributes']) if candidate['forge_type'] == 3 else
                             dict(saved, **{str(candidate['target_attr']): candidate['value']}))
                    expected[str(self.item.guid)] = attrs
                assert new['items'] == expected
                record.update(candidate_mode=candidate['forge_type'], cost=0)
            assert (ret, guid, bag, pos) == (0, self.item.guid, 2, self.item.position)
            assert after.items == before.items and after.equipped == before.equipped
            assert after.travel['yulingong']['forge_total_score'] == before.travel['yulingong']['forge_total_score']
            for key in ('nodes', 'camps', 'receipts'):
                assert after.travel['yulingong']['local'][key] == before.travel['yulingong']['local'][key]
            for key, value in before.travel.items():
                if key != 'yulingong':
                    assert after.travel[key] == value, key
            attrs = new['items'].get(str(self.item.guid), {})
            expected_profile = self.apply_sources(self.baseline, [forge._source(int(attr), tier) for attr, tier in attrs.items()])
            for key in ('primary', 'fight', 'powers'):
                assert c.profile[key] == expected_profile[key], key
            assert c.active[0].entry_skills.profile['fight'] == c.active[1].profile['fight'] == c.gm.profile['fight'] == c.profile['fight']
            assert after.powers[0][1] == c.profile['powers'][0]
            active_guids = forge.bonus(after, after.travel['instance'])['active_guids']
            assert active_guids == ([self.item.guid] if attrs else [])
            if attrs:
                assert c.profile['_yulingong_local']['smelter_guids'] == [self.item.guid]
            disk = f.assert_saved()
            assert disk['wallets'] == after.wallets
            assert disk['gm_history'] == after.gm_history
            snapshot = c.gm.bus.read_snapshot(f.actor)['yulingong_smelter']
            assert snapshot == forge.panel_snapshot(after)
            assert snapshot['pending'] == (dict(new['pending'], guid=str(self.item.guid)) if new['pending'] is not None else None)
            record.update(verified=True, wallet_before=before.wallets[forge.CURRENCY],
                          wallet_after=after.wallets[forge.CURRENCY], forge_before=old, forge_after=new,
                          published_panel=snapshot, profile_verified=True, disk_verified=True,
                          save_sha256=hashlib.sha256(f.store.path.read_bytes()).hexdigest(),
                          primary=c.profile['primary'], fight=c.profile['fight'], powers=c.profile['powers'])
            self.seen.add(request_id)
        except Exception as error:
            record['error'] = f'{type(error).__name__}: {error}'
            raise
        finally:
            write_json(evidence, record)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', nargs='?', type=Path, default=CORE / 'static/yulingong/smelter_all_modes_20261128')
    parser.add_argument('--plan', action='store_true', help='仅打印执行计划，不加载运行时')
    args = parser.parse_args()
    if args.plan:
        print(json.dumps(dict(modes=COSTS, seed='one legal EquipmentItem, 20000 native_money_27; empty forge',
                              route='real browser -> gm_server HTTP -> SQLite CommandBus -> LiveGM -> Yulingong -> temporary Store',
                              runtime='one Coordinator plus one headless Edge; 240 second browser limit',
                              production_writes=False, heavy_execution=False), ensure_ascii=False, indent=2))
        return 0
    output = args.output.resolve() / (datetime.now().strftime('%H%M%S') + '_' + uuid.uuid4().hex[:8])
    assert output.is_relative_to(CORE), 'artifacts must remain inside this workspace'
    output.mkdir(parents=True)
    print(f'Artifacts: {output}', flush=True)
    frozen = source_hashes()
    report = dict(status='starting', output=str(output), production_writes=False, source_sha256_before=frozen,
                  scope='temporary Coordinator; real production HTTP, UI, LiveGM, transaction and disk serialization',
                  seed='one EquipmentItem(4030111) and 20000 flying-feather coins; no saved or pending forge attributes')
    write_json(output / 'report.json', report)
    fixture = server = worker = browser = audit = None
    sys.path[:0] = [str(CORE), str(CORE / 'static')]
    try:
        from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture
        from gm_core import GM_VERSION, WALLETS, WALLET_LIMITS
        from gm_server import handler_class
        from native_items import EquipmentItem
        import yulingong_smelter as forge
        fixture = LocalCoordinatorFixture()
        # 禁止产生备份；不替换冶炼、保存、扣费或队列执行器。
        with patch('gm_core.backup_store', side_effect=AssertionError('unexpected backup in smelter-only acceptance')):
            fixture.setUp()
            c, game = fixture.c, fixture.game
            temporary_root = game.fixture.f.root.resolve()
            assert temporary_root != CORE and not CORE.is_relative_to(temporary_root)
            assert fixture.store.path.resolve().is_relative_to(temporary_root)
            # 夹具正常进场会请求旅行备份；仅省略这份临时备份，事务照常执行。
            with patch('gm_core.backup_store'):
                game.enter(c)
            item = fixture.seed_smelter(balance=BALANCE)
            assert type(item) is EquipmentItem and item.container == 2
            assert item.template_id in forge._catalog()[0] and item.guid > 2**53
            assert fixture.store.state.travel['yulingong']['local']['forge'] == forge.initial()
            assert fixture.store.state.travel['yulingong']['forge_total_score'] == 0
            baseline = copy.deepcopy(c.profile)
            audit = TransactionAudit(fixture, item, baseline, output)
            bus = c.gm.bus
            assert bus.path.resolve().is_relative_to(temporary_root)
            assert c.gm.coordinator is c and c.scene_ready
            c.gm.next_poll = c.gm.last_publish = 0
            c.gm.poll()
            write_json(output / 'initial_state.json', dict(panel=forge.panel_snapshot(fixture.store.state),
                       profile={key: baseline[key] for key in ('primary', 'fight', 'powers')},
                       store=str(fixture.store.path), bus=str(bus.path)))
            role = copy.deepcopy(c.role)
            display = dict(actor_id=str(fixture.actor), name=role['name'], career=c.profile['name'], level=role['level'])

            def state(_actor=None):
                return dict(roles=[display], selected=bus.read_snapshot(fixture.actor), history=bus.history(),
                            game_running=True, gm_version=GM_VERSION, live_gm_version=GM_VERSION,
                            active_actor=str(fixture.actor), currencies=WALLETS, wallet_limits=WALLET_LIMITS,
                            effect_filters={}, worker_error=None)

            app = SimpleNamespace(token='isolated-smelter-all-modes-20261128', bus=bus,
                                  catalog=c.active[2].catalog, state=state, stopping=threading.Event(),
                                  role=lambda actor: role if str(actor) == str(fixture.actor) else None,
                                  find_items=lambda *_args: dict(items=[], total=0))
            server = ThreadingHTTPServer(('127.0.0.1', 0), handler_class(app))
            server.daemon_threads = True
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            environment = dict(os.environ, TEMP=str(output), TMP=str(output))
            with (output / 'browser.log').open('w', encoding='utf8') as log:
                browser = subprocess.Popen([str(NODE), str(Path(__file__).with_suffix('.cjs')),
                    f'http://127.0.0.1:{server.server_port}/', str(output), str(item.guid), str(item.position)],
                    stdout=log, stderr=subprocess.STDOUT, env=environment, creationflags=subprocess.CREATE_NO_WINDOW)
                deadline = time.monotonic() + 240
                while browser.poll() is None:
                    if time.monotonic() > deadline:
                        raise TimeoutError('browser exceeded 240s; preserved browser.log and transaction evidence')
                    before = copy.deepcopy(fixture.store.state)
                    c.gm.next_poll = 0
                    c.gm.poll()
                    fresh = [row for row in reversed(bus.history()) if row['state'] != 'pending' and row['id'] not in audit.seen]
                    assert len(fresh) <= 1, 'browser must await each applied receipt before submitting again'
                    for row in fresh:
                        audit.check(row, before)
                        print(f'Applied {len(audit.records)}: {row["command"]}', flush=True)
                    bridge_errors = [event for event in game.fixture.events if event[0] and event[0][0] == 'gm_bridge_error']
                    assert not bridge_errors, bridge_errors
                    time.sleep(.03)
            assert browser.returncode == 0, f'browser exit {browser.returncode}; see {output / "browser.log"}'
            browser_result = json.loads((output / 'browser_result.json').read_text(encoding='utf8'))
            assert browser_result['passed'] is True
            history = bus.history()
            assert {row['id'] for row in history} == audit.seen == {row['request_id'] for row in browser_result['commands']}
            for submitted in browser_result['commands']:
                row = next(row for row in history if row['id'] == submitted['request_id'])
                assert row['command'] == submitted['command'] and row['actor'] == submitted['actor_id']
            assert all(row['verified'] for row in audit.records)
            assert {row['command']['forge_type'] for row in audit.records if row['command']['operation'] == 'smelt'} == set(COSTS)
            for mode in COSTS:
                assert any(row.get('success') and row['command'].get('forge_type') == mode for row in audit.records), mode
                assert any(row['command']['operation'] == 'keep' and row['candidate_mode'] == mode for row in audit.records), mode
            assert any(row['command']['operation'] == 'discard' and row['candidate_mode'] == 3 for row in audit.records)
            final = forge.panel_snapshot(fixture.store.state)
            assert final == browser_result['final_panel'] and final['pending'] is None
            assert final['currency'] == BALANCE - sum(row['cost'] for row in audit.records)
            assert final['currency'] < BALANCE and final['items'][0]['attributes']
            assert c.profile['fight'] != baseline['fight'] or c.profile['primary'] != baseline['primary']
            assert not list(temporary_root.rglob('gm_backups'))
            report.update(status='passed', actor=str(fixture.actor), item_guid=str(item.guid), bag_pos=item.position,
                          commands=len(audit.records), spent=BALANCE - final['currency'], final_panel=final,
                          quench_failures=sum(row.get('success') is False for row in audit.records),
                          transaction_checks=audit.records, browser=browser_result, bus_history=history)
    except Exception as error:
        report.update(status='failed', error=f'{type(error).__name__}: {error}', traceback=traceback.format_exc())
        write_json(output / 'report.json', report)
        print(report['traceback'], file=sys.stderr, flush=True)
    finally:
        if browser is not None and browser.poll() is None:
            browser.kill()
            browser.wait(timeout=10)
        if server is not None:
            server.shutdown()
            server.server_close()
            worker.join(timeout=3)
        if fixture is not None:
            if audit is not None:
                report['transaction_checks'] = audit.records
                report['bus_history'] = fixture.c.gm.bus.history()
                evidence = output / 'temporary_inventory.mall.json'
                evidence.write_bytes(fixture.store.path.read_bytes())
                report['temporary_store_evidence'] = str(evidence)
                report['temporary_store_sha256'] = hashlib.sha256(evidence.read_bytes()).hexdigest()
            fixture.doCleanups()
        report['source_sha256_after'] = source_hashes()
        report['production_sources_unchanged'] = report['source_sha256_after'] == frozen
        if not report['production_sources_unchanged']:
            report['status'] = 'failed'
            report['source_change_error'] = 'source hashes changed during acceptance; concurrent changes are not reverted'
        write_json(output / 'report.json', report)
        print(f'Result: {report["status"]}; {output / "report.json"}', flush=True)
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
