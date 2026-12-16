"""真实GM网页到临时LiveGM/角色存档的一轮本地玩法验收。"""
from collections import Counter
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
import copy
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static')]
from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture, opcode
from gm_core import GM_VERSION, WALLETS, WALLET_LIMITS
from gm_server import handler_class
from native_dungeon_runtime import actor_id
from native_growth_profile import apply_sources
from native_yulingong import random_reward_items
from test_dungeon_runtime import request as cast_request
from yulingong_catalog import resources
import yulingong_protocol as wire
import yulingong_smelter as smelter

NODE = 'C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'


def kill_three(fixture, packets):
    """不改怪物HP/死亡/铁料；只发17100001并推进测试时钟。"""
    c, game = fixture.c, fixture.game
    runtime = c.yulingong_dungeon
    attempts = []
    for row in runtime.rows:
        if len(runtime.context['yulingong']['fire']['kills']) >= 3:
            break
        target = actor_id(runtime.instance, row['boss_id'])
        game.spawn_rows(c, row, runtime.context['map_id'])
        unit = runtime.dungeon_units[target]
        before = unit['hp'][0]
        for _ in range(60):
            if target in runtime.context['dead']:
                break
            game.clock.advance(2)
            game.wall_clock.advance(2)
            game.sample(c, unit['physical'][0] - 100, unit['physical'][1], runtime.context['map_id'])
            raw = cast_request(17100001, 3000 + len(attempts), target, actor=fixture.actor)
            packets.extend(c.handle_request(0x172, raw))
            packets.extend(c.poll_replies())
            result = copy.deepcopy(c.active[0].entry_skills.last_result)
            attempts.append(dict(target=str(target), accepted=result['accepted'],
                                 result=result, hp=runtime.context['hp'].get(str(target))))
            if not result['accepted']:
                raise AssertionError(f'真实技能未接受：{result}')
        assert target in runtime.context['dead'], (target, before, attempts[-1])
        print(f'actual cast killed NPC {target}; initial HP={before}; casts={len(attempts)}', flush=True)
    fire = runtime.context['yulingong']['fire']
    assert len(fire['kills']) >= 3 and fire['iron'] == len(fire['kills']) and fire['quality'] == 0, fire
    return attempts


def main():
    output = (Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else
              Path(tempfile.mkdtemp(prefix='yulingong-playable-20261128-')))
    output.mkdir(parents=True, exist_ok=True)
    print(f'Artifacts: {output}', flush=True)
    fixture = LocalCoordinatorFixture()
    c = server = browser = worker = None
    report = dict(output=str(output), production_writes=False)
    packets = []
    try:
        with patch('gm_core.backup_store'):
            fixture.setUp()
            c, game = fixture.c, fixture.game
            assert fixture.store.path.is_relative_to(game.fixture.f.root)
            game.enter(c)
            item = fixture.seed_smelter(balance=5000)
            initial_receipts = copy.deepcopy(fixture.store.state.travel['yulingong']['local']['receipts'])
            print(f'Temporary Coordinator actor={fixture.actor}, store={fixture.store.path}', flush=True)
            try:
                report['casts'] = kill_three(fixture, packets)
                combat_ok = True
            except (AssertionError, ValueError) as error:
                combat_ok = False
                report['combat_blocker'] = str(error)
                print(f'Combat blocked; continuing the real smelter loop: {error}', flush=True)
            initial_iron = c.yulingong_dungeon.context['yulingong']['fire']['iron']
            baseline = copy.deepcopy(c.profile)
            before_items = Counter()
            for entry in fixture.store.state.items:
                before_items[entry.template_id] += getattr(entry, 'count', 1)
            bus = c.gm.bus
            assert bus.path.is_relative_to(game.fixture.f.root)
            c.gm.next_poll = c.gm.last_publish = 0
            packets.extend(c.poll_replies())
            role = copy.deepcopy(c.role)
            assert type(role['actor_id']) is int
            display_role = dict(actor_id=str(fixture.actor), name=role['name'],
                                career=c.profile['name'], level=role['level'])

            def state(_actor=None):
                return dict(roles=[display_role], selected=bus.read_snapshot(fixture.actor),
                            history=bus.history(), game_running=True, gm_version=GM_VERSION,
                            live_gm_version=GM_VERSION, active_actor=str(fixture.actor),
                            currencies=WALLETS, wallet_limits=WALLET_LIMITS,
                            effect_filters={}, worker_error=None)

            app = SimpleNamespace(token='isolated-playable-flow-20261128', bus=bus,
                                  catalog=c.active[2].catalog, state=state,
                                  role=lambda actor: role if str(actor) == str(fixture.actor) else None,
                                  stopping=threading.Event(),
                                  find_items=lambda *_args: dict(items=[], total=0))
            server = ThreadingHTTPServer(('127.0.0.1', 0), handler_class(app))
            server.daemon_threads = True
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            environment = dict(os.environ, TEMP=str(output), TMP=str(output))
            with (output / 'browser.log').open('w', encoding='utf8') as log:
                browser = subprocess.Popen(
                    [NODE, str(Path(__file__).with_suffix('.cjs')),
                     f'http://127.0.0.1:{server.server_port}/', str(output),
                     str(item.guid), str(initial_iron) if combat_ok else '0'],
                    stdout=log, stderr=subprocess.STDOUT, env=environment,
                    creationflags=subprocess.CREATE_NO_WINDOW)
                deadline = time.monotonic() + 150
                checked = set()
                while browser.poll() is None:
                    if time.monotonic() > deadline:
                        raise TimeoutError('真实网页流程超过150秒；见browser.log')
                    c.gm.next_poll = 0
                    packets.extend(c.poll_replies())
                    for row in bus.history():
                        if row['state'] == 'applied' and row['id'] not in checked:
                            document = fixture.assert_saved()
                            assert row['id'] in fixture.store.state.gm_history, row
                            assert document['gm_history'] == fixture.store.state.gm_history
                            checked.add(row['id'])
                    time.sleep(.03)
            print((output / 'browser.log').read_text(encoding='utf8'), flush=True)
            assert browser.returncode == 0, f'browser exit={browser.returncode}; {output / "browser.log"}'
            result = json.loads((output / 'browser_result.json').read_text(encoding='utf8'))
            history = bus.history()
            assert {r['id'] for r in history} == {r['request_id'] for r in result['commands']}
            assert all(r['state'] == 'applied' for r in history), history
            if combat_ok:
                game.clock.advance(2)
                packets.extend(c.poll_replies())
            saved = fixture.store.state
            document = fixture.assert_saved()
            forge = saved.travel['yulingong']['local']['forge']
            assert forge['pending'] is None and forge['roll'] == 3, forge
            attributes = forge['items'][str(item.guid)]
            assert set(attributes) == {'21011', '21211'}, attributes
            assert saved.wallets[smelter.CURRENCY] == 4400, saved.wallets
            assert saved.travel['yulingong']['local']['receipts'] == initial_receipts
            assert len([row for row in history if row['command']['action'] == 'yulingong_smelter']) == 6
            assert len(saved.gm_history) == len(history) == len(checked)
            expected = apply_sources(baseline, [smelter._source(int(a), tier)
                                                for a, tier in attributes.items()])
            for key in ('primary', 'fight', 'powers'):
                assert c.profile[key] == expected[key], key
            assert c.profile['fight'] != baseline['fight']
            assert c.profile['_yulingong_local']['smelter_guids'] == [item.guid]
            assert c.active[0].entry_skills.profile['fight'] == c.profile['fight']
            assert c.active[1].profile['fight'] == c.gm.profile['fight'] == c.profile['fight']
            assert saved.powers[0][1] == c.profile['powers'][0]
            final_context = saved.travel['instance']
            if combat_ok:
                fire = final_context['yulingong']['fire']
                assert (fire['phase'], fire['quality'], fire['iron']) == ('complete', 100, initial_iron - 3), fire
                assert final_context['phase'] == 'complete'
                assert saved.travel['yulingong']['cleared_nodes'] == [1]
                assert saved.travel['yulingong']['forge_total_score'] == int(resources()['node_catalog']['1']['FirstPassForgeScore'])
                assert wire.FINISH in [opcode(packet) for packet in packets]
                expected_rewards = Counter()
                for reward in random_reward_items(final_context):
                    expected_rewards[reward['template']] += reward['count']
                delivered = Counter()
                for entry in saved.items:
                    delivered[entry.template_id] += getattr(entry, 'count', 1)
                assert delivered - before_items == expected_rewards, (delivered - before_items, expected_rewards)
                assert not saved.travel['dungeons']['pending']
                report['rewards'] = dict(expected_rewards)
            report.update(status='passed' if combat_ok else 'smelter_only',
                          actor=str(fixture.actor), source_temporary_store=str(fixture.store.path),
                          currency=saved.wallets[smelter.CURRENCY], forge=forge,
                          fire=final_context['yulingong']['fire'],
                          gm_receipts=len(saved.gm_history),
                          local_receipts=len(saved.travel['yulingong']['local']['receipts']),
                          clear_nodes=saved.travel['yulingong']['cleared_nodes'],
                          profile_verified=True, disk_verified=True, browser=result,
                          bus_history=history)
            assert document['gm_history'] == saved.gm_history
    except Exception as error:
        report.update(status='failed', error=f'{type(error).__name__}: {error}')
        raise
    finally:
        if browser is not None and browser.poll() is None:
            browser.kill()
            browser.wait(timeout=10)
        if server is not None:
            server.shutdown()
            server.server_close()
            worker.join(timeout=3)
        if c is not None:
            save_bytes = fixture.store.path.read_bytes()
            save_artifact = output / 'offline_inventory.mall.json'
            save_artifact.write_bytes(save_bytes)
            assert save_artifact.read_bytes() == save_bytes
            report['temporary_save_evidence'] = str(save_artifact)
            report['save_evidence_byte_identical'] = True
            report['gm_bridge_errors'] = [event for event in fixture.game.fixture.events
                                          if event[0] and event[0][0] == 'gm_bridge_error']
        fixture.doCleanups()
        (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
        print(f'Result: {report.get("status")}; {output / "report.json"}', flush=True)
    return 0 if report['status'] == 'passed' else 2


if __name__ == '__main__':
    raise SystemExit(main())
