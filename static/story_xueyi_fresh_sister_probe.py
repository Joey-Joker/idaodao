"""当前fresh装备下的正常召唤入口、真实socket发送及妹妹依赖技能测量。"""
import argparse
import copy
from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
import socket
import struct
import sys
import time
import traceback
from types import MethodType
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from static.story_xueyi_fresh_skill_probe import digest, packets, pending, state, SOURCES

OUT = ROOT / 'static/story_xueyi_fresh_sister_probe.json'
EQUIPMENT = 'static/careers/equipment_profiles.json'
EXPECTED_EQUIPMENT = '370754644dcc0c80ffa6b6ec77ac5082b61fa6e5d53079f8e49f672ae8f09008'
INPUTS = tuple(dict.fromkeys((*SOURCES,
    'static/story_xueyi_fresh_sister_probe.py',
    'native_career_sister_request.py', 'native_career_sister_transport.py',
    'native_career_tick_owner.py', 'native_xueyi_sister_source.py',
    'native_xueyi_fusion.py', 'native_skill_target_point.py',
    'static/skill_semantics/xueyi_sister_original_row.xml',
    'static/skill_semantics/xueyi_sister_original_config.xml',
    'static/careers/build_skill_profiles.py',
)))
OLD = ('static/story_xueyi_fresh_skill_probe.py', 'static/story_xueyi_fresh_skill_probe.json')


def identity(skills):
    from native_xueyi_fusion import summon_root
    learned = {s.skill_id for s in skills.entries}
    root = summon_root(skills.profile)
    return dict(queried_id=11113001, queried_id_learned=11113001 in learned,
                queried_id_entry_handles=skills.entry_skills.handles(11113001),
                queried_id_in_spell_set=11113001 in skills.spells,
                actual_summon_root=root, summon_learned=root in learned,
                summon_entry_handles=skills.entry_skills.handles(root),
                assist_learned=11141037 in learned,
                assist_entry_handles=skills.entry_skills.handles(11141037),
                learned_entries=[asdict(s) for s in skills.entries])


def measure():
    assert not OUT.exists(), 'Existing sister measurement must be preserved'
    started = time.perf_counter()
    report = dict(schema='story-xueyi-fresh-sister-probe-v1',
        measured_at=datetime.now().astimezone().isoformat(), canonical=str(ROOT),
        source_sha256={p: digest(ROOT / p) for p in INPUTS},
        preserved_old_files={p: digest(ROOT / p) for p in OLD},
        equipment_expected_sha256=EXPECTED_EQUIPMENT, events=[], requests=[],
        transport=[], transitions=[], terrain_replies=[], validation={},
        method=dict(
            fixture='XueyiFreshChainTests.setUp + reach_first_sparring; no unittest suite run',
            request='CareerCoordinator.handle_request(0x172), original cast_request encoder',
            samples='existing fixture samples through actual TerrainBridge; offline height replies at76526, not live game observations',
            socket='same socketpair already bound by fixture; actual Coordinator.send_owned_response and peer.recv',
            acknowledgment='only real sendall receipt, consumed by original Entry/tick Store; no manual ACK or entity write; client rendering/physics not observed',
            bounds='35 x100ms for natural summon;15 x100ms to finish summon phase;80 x100ms for dependent skill; no kill expectation',
        ))
    assert report['source_sha256'][EQUIPMENT] == EXPECTED_EQUIPMENT
    from static import test_story_xueyi_fresh_chain as fresh
    from static.world_mobs.test_world_mob_runtime import request as cast_request
    from native_local_server import wire
    from native_xueyi_sister_source import original_template, original_config
    from native_purchase_store import PurchaseStore
    from native_dungeon_damage import DIFFERENCES
    from world_mob_combat import _mob, _context

    case = fresh.XueyiFreshChainTests(methodName='runTest')
    temp_root = None
    try:
        case.setUp()
        temp_root = case.flow.fixture.root
        assert case.flow.store.path.is_relative_to(temp_root)
        report['isolation'] = dict(temporary_root=str(temp_root), store=str(case.flow.store.path))
        report['fresh_identity'] = identity(case.session.active[0])
        case.reach_first_sparring()
        case.mobs.poll_replies()
        point = case.mobs.points['23']
        position = (point['x'] - 40, point['y'], 76526, point['layer'])
        case.place(*position)
        actor = case.mobs.entries['23']['actor']
        skills = case.session.active[0]
        e = skills.entry_skills
        runtime = case.session.sister_runtime
        connection = case.session.connection
        peers = [fn.__self__ for fn, args, kwargs in case._cleanups
                 if isinstance(fn, MethodType) and isinstance(fn.__self__, socket.socket)
                 and fn.__self__ is not connection]
        assert len(peers) == 1
        peer = peers[0]
        peer.settimeout(.5)
        report['sparring_identity'] = identity(skills)
        report['original_identity_source'] = dict(template=original_template(), config=original_config(),
            conclusion='11113001=NPC_XY_MM/ET_SISTER template and fighting AI id; actual skill root is11141068. Original level1 automatic acquisition is not proved by missing acquisition-level metadata.')
        report['equipment_runtime'] = dict(
            profile_items=copy.deepcopy(skills.profile['equipment']),
            equipped=[asdict(item) for item in case.flow.store.state.equipped])
        sent_packets = set()

        def observe(name, original):
            def emit(tag, **details):
                report['events'].append(dict(source=name, time=case.clock.now, tag=tag,
                                             details=copy.deepcopy(details)))
                original(tag, **details)
            return emit

        for name, obj in (('Skills', skills), ('EntrySkills', e),
                          ('WorldMobRuntime', case.mobs), ('SisterRuntime', runtime)):
            case.addCleanup(setattr, obj, 'emit', obj.emit)
            obj.emit = observe(name, obj.emit)

        def deliver(rows):
            for packet in rows:
                if packet in sent_packets:
                    continue
                before = runtime.ensure().ledger()
                if not case.session.send_owned_response(connection, packet):
                    continue
                expected = wire(packet)
                received = b''
                while len(received) < len(expected):
                    piece = peer.recv(len(expected) - len(received))
                    assert piece, 'Fixture peer closed during actual send'
                    received += piece
                assert received == expected
                sent_packets.add(packet)
                report['transport'].append(dict(time=case.clock.now, packet=packets([packet])[0],
                    wire_length=len(received), peer_bytes_match=True,
                    before=before, after_send=runtime.ensure().ledger(), receipt_count=len(runtime.receipts)))

        def poll():
            case.clock.now += .1
            case.sample(*position)
            queued = case.sent[:]
            case.sent.clear()
            for message in queued:
                if message['type'] != 'npc_height_query':
                    report.setdefault('unhandled_terrain_message_types', []).append(message['type'])
                    continue
                result = copy.deepcopy(message['payload'])
                result['kind'] = 'npc_height_result'
                for p in result['points']:
                    p.update(ok=True, physical_z=76526, wire_z=38263, z_factor=2)
                assert case.terrain.receive(result)
                report['terrain_replies'].append(result)
            output = case.mobs.accepted(skills.poll_replies())
            deliver(output)
            deliver(runtime.poll())
            report['transitions'].append(dict(time=case.clock.now, pending=pending(e),
                last_result=copy.deepcopy(e.last_result), sister=runtime.ensure().ledger(),
                receipt_count=len(runtime.receipts)))

        with patch.object(skills, 'clock', case.clock), patch.object(e, 'clock', case.clock):
            report['initial'] = state(case)
            caster = case.mobs._caster(case.mobs._sample())
            npc = _mob(case.mobs.state['mobs'][actor], _context(case.mobs.state),
                       generation=case.mobs.entries['23']['generation'], service_actor_ids=case.session.npcs.by_actor)
            report['combat_inputs'] = dict(caster_level=caster.level, npc_level=npc.level,
                caster_stats=asdict(caster.stats), npc_stats=asdict(npc.stats),
                original_server_formula=False, current_offline_differences=list(DIFFERENCES))
            root = report['sparring_identity']['actual_summon_root']
            if not (report['sparring_identity']['summon_learned'] and report['sparring_identity']['summon_entry_handles']):
                report['bounded_blocker'] = 'Actual summon root is not learned/handled; no grant or cast attempted'
            else:
                case.sample(*position)
                raw = cast_request(root, 2100, 0, actor=case.flow.role['actor_id'], target_type=2,
                    target_raw=struct.pack('>4i', position[3], position[0], position[1], 38263))
                output = case.session.handle_request(0x172, raw)
                record = dict(root=root, flow=2100, request=packets([raw])[0],
                    immediate_result=copy.deepcopy(e.last_result), responses=packets(output))
                report['requests'].append(record)
                deliver(output)
                for _ in range(35):
                    poll()
                    if runtime.ensure().ledger()['entity'] is not None or e.last_result.get('reason'):
                        break
                report['after_summon'] = state(case)
                record['final_result'] = copy.deepcopy(e.last_result)
                if runtime.ensure().ledger()['entity'] is None:
                    report['bounded_blocker'] = dict(reason='No entity after bounded normal request/poll/send',
                        last_result=copy.deepcopy(e.last_result), sister=runtime.ensure().ledger(), pending=pending(e))
                elif not (report['sparring_identity']['assist_learned'] and report['sparring_identity']['assist_entry_handles']):
                    report['bounded_blocker'] = '11141037 is not learned/handled; no grant or dependent cast attempted'
                else:
                    for _ in range(15):
                        if e.pending is None:
                            break
                        poll()
                    before = state(case)
                    event_start = len(report['events'])
                    case.sample(*position)
                    raw = cast_request(11141037, 2101, actor, actor=case.flow.role['actor_id'])
                    output = case.session.handle_request(0x172, raw)
                    record = dict(root=11141037, flow=2101, request=packets([raw])[0],
                        immediate_result=copy.deepcopy(e.last_result), responses=packets(output), before=before)
                    report['requests'].append(record)
                    deliver(output)
                    for _ in range(80):
                        if e.pending is None:
                            break
                        poll()
                    record['after'] = state(case)
                    record['events'] = copy.deepcopy(report['events'][event_start:])
                    record['hits'] = [v['details'] for v in record['events'] if v['tag'] == 'world_mob_hit'
                                      and v['details']['actor'] == actor]
                    record['hp_damage'] = before['npc']['hp'][0] - record['after']['npc']['hp'][0]
                    assert record['hp_damage'] == sum(h['damage'] for h in record['hits'])
            report['final'] = state(case)
            case.flow.submit(16819, -1)
            loaded = PurchaseStore(case.flow.store.path, case.flow.store.actor, case.flow.store.policies).state
            report['validation'].update(
                learned_list_unchanged=report['fresh_identity']['learned_entries'] == identity(skills)['learned_entries'],
                level_one=case.session.role['level'] == 1,
                quest_unchanged=report['initial']['quest'] == report['final']['quest'] == case.flow.store.state.story_opening,
                persisted_quest_matches=loaded.story_opening == report['initial']['quest'],
                unbeaten_commit_rejected=loaded.story_opening == report['final']['quest'],
                experience_unchanged=report['initial']['experience'] == report['final']['experience'],
                wallets_unchanged=report['initial']['wallets'] == report['final']['wallets'],
                actual_peer_bytes_match=all(t['peer_bytes_match'] for t in report['transport']),
            )
            assert all(report['validation'].values()), report['validation']
            entity = report['final']['sister']['entity']
            assist = [r for r in report['requests'] if r['root'] == 11141037]
            report['result'] = dict(
                queried11113001_learned=report['sparring_identity']['queried_id_learned'],
                queried11113001_entry_handles=report['sparring_identity']['queried_id_entry_handles'],
                actual_summon_root=root, entity_created=entity is not None,
                created_template=entity['template'] if entity else None,
                summon_result=report['requests'][0]['final_result'] if report['requests'] else None,
                assist_result=assist[0]['immediate_result'] if assist else None,
                assist_damage=assist[0]['hp_damage'] if assist else None,
                npc_hp=report['final']['npc']['hp'], quest=report['final']['quest'],
                blocked=report.get('bounded_blocker'),
                damage_conclusion='本次只确认当前正式离线召唤/依赖技能路径；原服务器伤害公式仍未知，不能由防御和1级属性独自定因。',
            )
    except Exception as error:
        report['error'] = dict(type=type(error).__name__, message=str(error), traceback=traceback.format_exc())
        raise
    finally:
        case.doCleanups()
        report['elapsed_wall_s'] = round(time.perf_counter() - started, 3)
        report['validation']['temporary_store_removed'] = temp_root is not None and not temp_root.exists()
        report['source_after_sha256'] = {p: digest(ROOT / p) for p in INPUTS}
        report['sources_changed_during_run'] = [p for p in INPUTS
            if report['source_sha256'][p] != report['source_after_sha256'][p]]
        report['validation']['equipment_input_unchanged'] = report['source_sha256'][EQUIPMENT] == report['source_after_sha256'][EQUIPMENT]
        report['validation']['old_probe_files_unchanged'] = all(digest(ROOT / p) == h for p, h in report['preserved_old_files'].items())
        OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def verify():
    report = json.loads(OUT.read_text(encoding='utf-8'))
    assert report['schema'] == 'story-xueyi-fresh-sister-probe-v1'
    assert 'error' not in report, report.get('error')
    assert all(report['validation'].values()), report['validation']
    assert report['source_sha256'][EQUIPMENT] == EXPECTED_EQUIPMENT
    if report['result']['entity_created']:
        writes = [t for t in report['transport'] if t['packet']['opcode'] == '0x58d']
        assert len(writes) == 1 and writes[0]['peer_bytes_match']
        assert writes[0]['before']['entity'] is None and writes[0]['after_send']['entity'] is None
        assert writes[0]['receipt_count'] == 1
        assert report['after_summon']['sister']['entity']['template'] == 11113001
        assert report['after_summon']['sister']['pending'] is None
        assert any(t['sister']['entity'] is not None and t['receipt_count'] == 0 for t in report['transitions'])
    print(json.dumps(dict(verified=True, elapsed_wall_s=report['elapsed_wall_s'],
                          result=report['result'], sha256=digest(OUT)), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measure', action='store_true')
    args = parser.parse_args()
    if args.measure:
        measure()
    verify()
