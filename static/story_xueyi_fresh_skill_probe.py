"""隔离fresh角色的少量正常技能请求；默认只复核已保存测量。"""
import argparse
import copy
from collections import Counter
from dataclasses import asdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
import time
import traceback
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'static/story_xueyi_fresh_skill_probe.json'
SOURCES = (
    'static/story_xueyi_fresh_skill_probe.py',
    'static/test_story_xueyi_fresh_chain.py',
    'static/test_story_opening.py',
    'static/test_career_session_integration.py',
    'static/world_mobs/test_world_mob_runtime.py',
    'story_opening.py', 'career_session.py', 'native_gameplay.py',
    'native_entry_skills.py', 'native_entry_world.py', 'native_entry_runtime.py',
    'native_world_mob_runtime.py', 'native_basic_attacks.py',
    'native_xueyi_mechanics.py', 'native_career_sister_runtime.py',
    'native_career_sister_owner.py', 'native_career_phase_bridge.py',
    'native_dungeon_damage.py', 'npc_terrain.py',
    'static/careers/career_runtime_profiles.json',
    'static/careers/career_skill_profiles.json',
    'static/careers/build_equipment_profiles.py',
    'static/careers/equipment_profiles.json',
    'static/attr_level_rows.json', 'static/combat/skill_cd_bindings.json',
    'static/story_xueyi_fresh_chain_audit.json',
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def packets(rows):
    return [dict(opcode=hex(int.from_bytes(p[4:8], 'big')), length=len(p),
                 sha256=hashlib.sha256(p).hexdigest()) for p in rows]


def pending(e):
    p = e.pending
    if p is None:
        return None
    plan = p['plan']
    return dict(root=plan['spell'], flow=plan['flow'], index=p['index'],
                mode=p['mode'], next_at=p['next_at'], valid=p['valid'],
                stages=[dict(skill=s['skill'], delay_ms=s['delay'], hold_s=s['hold'])
                        for s in plan['stages']])


def state(case):
    e = case.session.active[0].entry_skills
    service = case.session.sister_runtime.ensure()
    return copy.deepcopy(dict(
        clock=case.clock.now, level=case.session.role['level'],
        quest=case.flow.store.state.story_opening,
        powers=case.flow.store.state.powers,
        effect_powers=case.session.active[1].bag.effect_handler.powers,
        wallets=case.flow.store.state.wallets,
        experience=case.flow.store.state.actor_experience,
        npc=case.mobs.entries['23'], cooldowns=case.mobs.cooldowns,
        pending=pending(e), sister=service.ledger(),
    ))


def summarize(report):
    roots = {}
    for r in report['requests']:
        row = roots.setdefault(str(r['root']), dict(requests=0, accepted=0, rejected=[],
                              damage=0, resolved=[], phase_reasons=[]))
        row['requests'] += 1
        result = r['immediate_result']
        row['accepted'] += int(result is not None and result['accepted'])
        if result is not None and not result['accepted']:
            row['rejected'].append(result.get('reason', 'pending_ground'))
        row['damage'] += r['hp_damage']
        row['resolved'].extend(h['resolved'] for h in r['hits'])
        row['phase_reasons'].extend(p['reason'] for p in r['phases'])
    report['result_summary'] = dict(
        roots=roots, accepted=sum(r['accepted'] for r in roots.values()),
        total_damage=sum(r['hp_damage'] for r in report['requests']),
        target_hp_before=report['initial']['npc']['hp'][0],
        target_hp_after=report['final']['npc']['hp'][0],
        all_issued_phases_committed_without_reason=all(
            p['reason'] is None for r in report['requests'] for p in r['phases']),
        pending_at_bound=any(r['pending_at_bound'] for r in report['requests']),
        resource_pairs_unchanged=all(r['before']['powers'] == r['after']['powers']
                                     and r['before']['effect_powers'] == r['after']['effect_powers']
                                     for r in report['requests']),
    )
    s = report['result_summary']
    stats = report['runtime']['caster']['stats']
    report['conclusion'] = dict(
        observed=f'本样本共{s["total_damage"]}点伤害；非普攻root的接受和阶段提交见result_summary。有限顺序样本不足以计算技能效率或判定原始成长契约。',
        dispatch=f'{s["accepted"]}次接受、{sum(len(r["phases"]) for r in report["requests"])}个伤害阶段提交；阶段是否皆无拒绝={s["all_issued_phases_committed_without_reason"]}。拒绝原因与真实连续段结果逐项保留。',
        costs=f'有效costMP逐root保留；所有真实资源对未变={s["resource_pairs_unchanged"]}，CD前后值逐请求保留；未补充资源或清除CD。',
        state=f'角色lv{report["final"]["level"]}、实际外攻{stats["external_attack"]}/内攻{stats["internal_attack"]}；NPC{s["target_hp_before"]}→{s["target_hp_after"]}，alive={report["final"]["npc"]["alive"]}；任务状态与完成锁校验见validation。',
        coefficient_caveat='22三阶段标为既有LOCAL未满三次抽击系数/时序策略，original_callback_restored=false；本次仅测当前正式离线runtime，不宣称恢复原技能连线。',
        decision='非普攻实际接受与伤害阶段提交的证据缺口已关闭；本批非普攻同样低伤，不能把basic-only策略不足视为已定唯一原因，也没有这些已接受请求的root分派失败证据。完整合法轮转、属性和公式的影响仍未定因。',
        limits='顺序共用夹具RNG，样本少且未记录每次伤害内部命中/格挡/随机明细；不能定因属性错误、计算公式错误或原始成长缺失，不能外推击败所需次数。26只正常释放前两输入段，未覆盖完整五段或妹妹协同。',
        next_evidence='若继续定因，下一窄项应在同类正常请求的现有伤害quote边界记录实际命中/格挡、攻防和最终取整；不再把已接受root当未分派，也不改属性重测。',
    )
    if 'sister_followup' in report and 'error' not in report['sister_followup']:
        f = report['sister_followup']
        entity = f['final']['sister']['entity']
        assist = [r for r in f['requests'] if r['root'] == 11141037]
        f['result_summary'] = dict(
            id11113001_kind='NPC_XY_MM/ET_SISTER NPC template; also fighting AI id, not summon skill',
            actual_learned_summon_root=f['identity']['actual_summon_root'],
            entity_created=entity is not None,
            created_template=entity['template'] if entity else None,
            real_socket_spawn_writes=sum(t['packet']['opcode'] == '0x58d' for t in f['transport']),
            assist_result=assist[0]['immediate_result'] if assist else None,
            assist_damage=assist[0]['hp_damage'] if assist else None,
            npc_hp=f['final']['npc']['hp'], quest=f['final']['quest'],
            acknowledgment_scope='Actual sendall receipt consumed by original Entry/tick Store transaction; not client rendering/physics ACK',
            bounded_blocker=f.get('bounded_blocker'),
            remaining_unknown='Original level1 automatic-learning contract, inherited-stat denominator and original server damage formula are not established by this runtime measurement.',
        )
        a = f['damage_scope']['caster_stats']
        b = f['damage_scope']['npc_stats']
        level = f['damage_scope']['caster_level']
        delta = level - f['damage_scope']['npc_level']
        f['damage_scope']['read_only_base_calculation'] = dict(
            scope='Current offline base arithmetic only, before skill-specific/career/event modifiers; no replay or replacement of accepted damage quote',
            untyped_mean_attack=sum(a['external_attack']) / 2 + sum(a['internal_attack']) / 2,
            equal_untyped_defenses=b['external_defense'] == b['internal_defense'],
            untyped_defense_mitigation=1 / (1 + b['external_defense'] / (200 + 40 * level)),
            hit_chance_before_modifiers=max(.05, min(1, .90 + .10 * (a['hit_rate'] - 1)
                                                   - .10 * b['evasion_rate'] + .005 * delta)),
            conclusion='当前离线模型确有强减伤和等级命中差，但原防御/1级属性两项不能独自复算伤害；缺每次随机明细及原服务器公式，仍不能定因。',
        )


def run():
    started = time.perf_counter()
    report = dict(
        schema='story-xueyi-fresh-skill-probe-v1',
        measured_at=datetime.now().astimezone().isoformat(), canonical=str(ROOT),
        scope='actual offline runtime in an isolated fixture; no live game observation',
        source_sha256={p: digest(ROOT / p) for p in SOURCES},
        method=dict(
            fixture='static.test_story_xueyi_fresh_chain.XueyiFreshChainTests.reach_first_sparring',
            requests='CareerCoordinator.handle_request(0x172), original cast_request encoder',
            progression='actual create/select/D47 and quest requests to16819 bits4',
            polling='100ms fixture clock steps; Skills.poll_replies -> WorldMobRuntime.accepted',
            terrain='real TerrainBridge; existing fixture samples and native height-query replies at local76526',
            sister='real socketpair-bound SisterRuntime; no summoned entity or receipt injection',
            mutations='temporary clock/event observers only; no HP, attributes, resources, cooldown, learned-root or quest writes',
            bound='at most20 simulated seconds per request; pending is reported rather than treated as completion',
        ),
        requests=[], events=[], validation={},
    )
    from static import test_story_xueyi_fresh_chain as fresh
    from static.world_mobs.test_world_mob_runtime import request as cast_request
    from native_entry_skills import fields
    from native_skill_cooldowns import binding

    case = fresh.XueyiFreshChainTests(methodName='runTest')
    temp_root = None
    try:
        case.setUp()
        temp_root = case.flow.fixture.root
        report['isolation'] = dict(temporary_root=str(temp_root),
                                   store=str(case.flow.store.path),
                                   store_under_temporary_root=case.flow.store.path.is_relative_to(temp_root))
        assert report['isolation']['store_under_temporary_root']
        case.reach_first_sparring()
        case.mobs.poll_replies()
        target = case.mobs.points['23']
        position = (target['x'] - 40, target['y'], 76526, target['layer'])
        case.place(*position)
        actor = case.mobs.entries['23']['actor']
        assert actor in case.mobs.visible
        skills = case.session.active[0]
        e = skills.entry_skills
        learned = {s.skill_id for s in skills.entries}
        report['learned_entries'] = [asdict(s) for s in skills.entries]
        schedule = (11141018, 11141018, 11141022, 11141022,
                    11141026, 11141026, 11141047, 11141037)
        report['candidates'] = {}
        for root in dict.fromkeys(schedule):
            assert root in learned and e.handles(root), root
            row = e.row(root)
            report['candidates'][str(root)] = dict(
                learned=True, entry_handles=True, entry=copy.deepcopy(e.data['entries'][root]),
                effective_row={k: copy.deepcopy(row[k]) for k in
                               ('id', 'costMP', 'cdLength', 'behaviorID', 'subSkills', 'selection')},
                effective_damage_fields=fields(row), cd_binding=binding(root),
                row_sha256=hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest(),
            )

        def observe(source, original):
            def emit(tag, **details):
                report['events'].append(dict(source=source, time=case.clock.now, tag=tag,
                                              details=copy.deepcopy(details)))
                original(tag, **details)
            return emit

        for source, obj in (('Skills', skills), ('EntrySkills', e), ('WorldMobRuntime', case.mobs),
                            ('SisterRuntime', case.session.sister_runtime)):
            case.addCleanup(setattr, obj, 'emit', obj.emit)
            obj.emit = observe(source, obj.emit)
        report['runtime'] = dict(skills=type(skills).__name__, entry=type(e).__name__,
                                 sister=type(case.session.sister_runtime).__name__,
                                 terrain=type(case.terrain).__name__,
                                 npc_point=copy.deepcopy(target), position=position)
        with patch.object(skills, 'clock', case.clock), patch.object(e, 'clock', case.clock):
            report['initial'] = state(case)
            caster = case.mobs._caster(case.mobs._sample())
            report['runtime']['caster'] = dict(level=caster.level, stats=asdict(caster.stats),
                adapter_notes=caster.adapter_notes, hp_damage_multiplier=caster.hp_damage_multiplier)
            report['runtime']['profile'] = {k: copy.deepcopy(case.session.profile[k])
                                            for k in ('level', 'primary', 'fight', 'powers', 'main_slots')}
            for number, root in enumerate(schedule, 1000):
                if not case.mobs.entries['23']['alive']:
                    report['stopped'] = 'target actually defeated; no additional casts'
                    break
                print('request', root, number, flush=True)
                case.sample(*position)
                before = state(case)
                event_start = len(report['events'])
                raw = cast_request(root, number, actor, actor=case.flow.role['actor_id'])
                returned = case.session.handle_request(0x172, raw)
                immediate = copy.deepcopy(e.last_result)
                if immediate.get('spell') != root or immediate.get('flow') != number:
                    immediate = None
                phase_start = pending(e)
                packet_log = packets(returned)
                terrain_messages = Counter()
                bound = case.clock.now + 20
                polls = 0
                while e.pending is not None and case.clock.now < bound:
                    case.clock.now += .1
                    case.sample(*position)
                    queued = case.sent[:]
                    case.sent.clear()
                    for message in queued:
                        terrain_messages[message['type']] += 1
                        if message['type'] == 'npc_height_query':
                            result = copy.deepcopy(message['payload'])
                            result['kind'] = 'npc_height_result'
                            for point in result['points']:
                                point.update(ok=True, physical_z=76526, wire_z=38263, z_factor=2)
                            assert case.terrain.receive(result)
                    packet_log.extend(packets(case.mobs.accepted(skills.poll_replies())))
                    polls += 1
                after = state(case)
                events = report['events'][event_start:]
                hits = [v['details'] for v in events if v['tag'] == 'world_mob_hit'
                        and v['details']['actor'] == actor]
                phases = [v['details'] for v in events if v['tag'] == 'career_world_entry_phase_committed']
                cast = case.mobs.casts.get((root, number))
                record = dict(root=root, flow=number, before=before, after=after,
                    immediate_result=immediate, initial_phase_plan=phase_start,
                    cast_ledger={k: copy.deepcopy(cast[k]) for k in
                                 ('charged', 'entry_accepted', 'hit', 'created', 'generation')} if cast else None,
                    request=packets([raw])[0], responses=packet_log,
                    hits=hits, phases=phases,
                    event_indices=[event_start, len(report['events'])],
                    terrain_messages=dict(terrain_messages), polls=polls,
                    simulated_elapsed_s=after['clock'] - before['clock'],
                    pending_at_bound=after['pending'] is not None,
                    hp_damage=before['npc']['hp'][0] - after['npc']['hp'][0],
                    hit_damage_sum=sum(h['damage'] for h in hits))
                assert record['hp_damage'] == record['hit_damage_sum']
                report['requests'].append(record)
                print('result', root, immediate, 'damage', record['hp_damage'],
                      'pending', record['pending_at_bound'], flush=True)
            report['final'] = state(case)
            before_commit = copy.deepcopy(case.flow.store.state.story_opening)
            case.flow.submit(16819, -1)
            report['validation']['unbeaten_commit_rejected'] = (case.flow.store.state.story_opening == before_commit)
            from native_purchase_store import PurchaseStore
            saved = PurchaseStore(case.flow.store.path, case.flow.store.actor, case.flow.store.policies).state
            report['validation']['persisted_quest_matches'] = saved.story_opening == before_commit
            report['validation']['quest_unchanged'] = report['initial']['quest'] == report['final']['quest']
            report['validation']['experience_unchanged'] = report['initial']['experience'] == report['final']['experience']
            report['validation']['wallets_unchanged'] = report['initial']['wallets'] == report['final']['wallets']
            report['validation']['level_remains_one'] = report['initial']['level'] == report['final']['level'] == 1
            report['validation']['actual_sister_remains_absent'] = all(
                r[side]['sister']['entity'] is None for r in report['requests'] for side in ('before', 'after'))
            report['validation']['damage_matches_hit_events'] = all(
                r['hp_damage'] == r['hit_damage_sum'] for r in report['requests'])
            assert all(report['validation'].values()), report['validation']
    except Exception as error:
        report['error'] = dict(type=type(error).__name__, message=str(error), traceback=traceback.format_exc())
        raise
    finally:
        case.doCleanups()
        report['validation']['temporary_store_removed'] = temp_root is not None and not temp_root.exists()
        report['elapsed_wall_s'] = round(time.perf_counter() - started, 3)
        report['source_after_sha256'] = {p: digest(ROOT / p) for p in SOURCES}
        report['sources_changed_during_run'] = [p for p in SOURCES
            if report['source_sha256'][p] != report['source_after_sha256'][p]]
        report['parallel_changes_note'] = 'Shared source changes belong to parent parallel work; no production or parent tests written by this probe.'
        if 'error' not in report:
            summarize(report)
        OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


def verify():
    report = json.loads(OUT.read_text(encoding='utf-8'))
    assert report['schema'] == 'story-xueyi-fresh-skill-probe-v1'
    assert 'error' not in report, report.get('error')
    assert report['requests']
    assert all(report['validation'].values()), report['validation']
    for r in report['requests']:
        assert r['hp_damage'] == sum(h['damage'] for h in r['hits'])
        assert r['root'] in {s['skill_id'] for s in report['learned_entries']}
        assert r['before']['sister']['entity'] is None
        assert r['after']['sister']['entity'] is None
    if 'sister_followup' in report:
        f = report['sister_followup']
        assert 'error' not in f, f.get('error')
        assert all(f['validation'].values()), f['validation']
        entity = f['final']['sister']['entity']
        if entity is not None:
            writes = [t for t in f['transport'] if t['packet']['opcode'] == '0x58d']
            assert len(writes) == 1 and writes[0]['peer_bytes_match']
            assert writes[0]['before']['entity'] is None and writes[0]['after_send']['entity'] is None
            assert writes[0]['receipt_count'] == 1
            assert f['after_summon']['sister']['entity']['template'] == 11113001
            assert f['after_summon']['sister']['pending'] is None
            assert any(t['sister']['entity'] is not None and t['receipt_count'] == 0 for t in f['transitions'])
    drift = [p for p, sha in report['source_after_sha256'].items() if digest(ROOT / p) != sha]
    print(json.dumps(dict(verified=True, requests=len(report['requests']),
                          elapsed_wall_s=report['elapsed_wall_s'],
                          historical_source_drift=drift, sha256=digest(OUT)), ensure_ascii=False))
    return report


def sister_followup():
    import socket
    import struct
    from types import MethodType
    from static import test_story_xueyi_fresh_chain as fresh
    from static.world_mobs.test_world_mob_runtime import request as cast_request
    from native_local_server import wire
    from native_xueyi_fusion import summon_root
    from native_xueyi_sister_source import original_template, original_config
    from native_dungeon_damage import DIFFERENCES
    from world_mob_combat import _mob, _context

    report = json.loads(OUT.read_text(encoding='utf-8'))
    assert 'sister_followup' not in report, 'Existing followup must not be overwritten'
    started = time.perf_counter()
    sources = (*SOURCES, 'native_career_sister_request.py', 'native_career_sister_transport.py',
               'native_career_tick_owner.py', 'native_xueyi_sister_source.py', 'native_xueyi_fusion.py',
               'static/skill_semantics/xueyi_sister_original_row.xml',
               'static/skill_semantics/xueyi_sister_original_config.xml',
               'static/careers/build_skill_profiles.py')
    follow = dict(measured_at=datetime.now().astimezone().isoformat(),
                  source_sha256={p: digest(ROOT / p) for p in sources},
                  events=[], transport=[], transitions=[], requests=[], validation={})
    report['sister_followup'] = follow
    case = fresh.XueyiFreshChainTests(methodName='runTest')
    temp_root = None
    try:
        case.setUp()
        temp_root = case.flow.fixture.root
        assert case.flow.store.path.is_relative_to(temp_root)
        case.reach_first_sparring()
        case.mobs.poll_replies()
        target = case.mobs.points['23']
        position = (target['x'] - 40, target['y'], 76526, target['layer'])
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
        learned = {s.skill_id for s in skills.entries}
        root = summon_root(case.session.profile)
        follow['identity'] = dict(
            queried_id=11113001, queried_id_is_learned_skill=11113001 in learned,
            actual_summon_root=root, summon_learned=root in learned,
            summon_entry_handles=e.handles(root), original_template=original_template(),
            original_config=original_config(), learned_entries=[asdict(s) for s in skills.entries],
            acquisition_scope='11113001 is NPC_XY_MM/ET_SISTER template and fighting-AI ID, not the learned summon root. Actual current fresh grant is11141068; catalog acquisition_level=None does not prove original level1 auto-learning.',
            socket='existing fixture socketpair; peer read from its registered cleanup, no rebind',
        )

        def observe(source, original):
            def emit(tag, **details):
                follow['events'].append(dict(source=source, time=case.clock.now, tag=tag,
                                             details=copy.deepcopy(details)))
                original(tag, **details)
            return emit

        for name, obj in (('Skills', skills), ('EntrySkills', e),
                          ('WorldMobRuntime', case.mobs), ('SisterRuntime', runtime)):
            case.addCleanup(setattr, obj, 'emit', obj.emit)
            obj.emit = observe(name, obj.emit)
        sent_packets = set()

        def deliver(rows):
            for packet in rows:
                if packet in sent_packets:
                    continue
                before = copy.deepcopy(runtime.ensure().ledger())
                if not case.session.send_owned_response(connection, packet):
                    continue
                expected = wire(packet)
                received = b''
                while len(received) < len(expected):
                    piece = peer.recv(len(expected) - len(received))
                    assert piece, 'Fixture peer unexpectedly closed'
                    received += piece
                assert received == expected
                sent_packets.add(packet)
                follow['transport'].append(dict(time=case.clock.now, packet=packets([packet])[0],
                    wire_length=len(received), peer_bytes_match=True, before=before,
                    after_send=copy.deepcopy(runtime.ensure().ledger()),
                    receipt_count=len(runtime.receipts)))

        def poll():
            case.clock.now += .1
            case.sample(*position)
            queued = case.sent[:]
            case.sent.clear()
            for message in queued:
                if message['type'] != 'npc_height_query':
                    follow.setdefault('other_terrain_message_types', []).append(message['type'])
                    continue
                result = copy.deepcopy(message['payload'])
                result['kind'] = 'npc_height_result'
                for point in result['points']:
                    point.update(ok=True, physical_z=76526, wire_z=38263, z_factor=2)
                assert case.terrain.receive(result)
                follow.setdefault('terrain_replies', []).append(copy.deepcopy(result))
            output = case.mobs.accepted(skills.poll_replies())
            deliver(output)
            deliver(runtime.poll())
            follow['transitions'].append(dict(time=case.clock.now, pending=pending(e),
                last_result=copy.deepcopy(e.last_result), sister=runtime.ensure().ledger(),
                receipt_count=len(runtime.receipts)))

        with patch.object(skills, 'clock', case.clock), patch.object(e, 'clock', case.clock):
            follow['initial'] = state(case)
            caster = case.mobs._caster(case.mobs._sample())
            npc = _mob(case.mobs.state['mobs'][actor], _context(case.mobs.state),
                       generation=case.mobs.entries['23']['generation'], service_actor_ids=case.session.npcs.by_actor)
            follow['damage_scope'] = dict(caster_level=caster.level, npc_level=npc.level,
                caster_stats=asdict(caster.stats), npc_stats=asdict(npc.stats),
                original_server_formula=False, current_offline_differences=list(DIFFERENCES),
                conclusion='当前计算还使用技能系数、等级命中差、随机命中/格挡/暴击、减伤与取整；原服务器公式未恢复，不能只凭原防御和1级属性把低伤定为原契约正确或生产缺陷。')
            if root not in learned or not e.handles(root):
                follow['bounded_blocker'] = 'Actual summon root not learned/handled; no grant or cast attempted'
            else:
                raw = cast_request(root, 2000, 0, actor=case.flow.role['actor_id'], target_type=2,
                    target_raw=struct.pack('>4i', position[3], position[0], position[1], 38263))
                case.sample(*position)
                output = case.session.handle_request(0x172, raw)
                follow['requests'].append(dict(root=root, flow=2000, request=packets([raw])[0],
                    immediate_result=copy.deepcopy(e.last_result), responses=packets(output)))
                deliver(output)
                for _ in range(35):
                    poll()
                    if runtime.ensure().ledger()['entity'] is not None:
                        break
                    if e.last_result.get('reason'):
                        break
                follow['after_summon'] = state(case)
                entity = runtime.ensure().ledger()['entity']
                if entity is None:
                    follow['bounded_blocker'] = dict(reason='No entity within bounded normal request/poll/send path',
                        last_result=copy.deepcopy(e.last_result), sister=runtime.ensure().ledger(), pending=pending(e))
                else:
                    # Let the existing summon phase end before a new user request.
                    for _ in range(15):
                        if e.pending is None:
                            break
                        poll()
                    before = state(case)
                    event_start = len(follow['events'])
                    raw = cast_request(11141037, 2001, actor, actor=case.flow.role['actor_id'])
                    case.sample(*position)
                    output = case.session.handle_request(0x172, raw)
                    request_record = dict(root=11141037, flow=2001, request=packets([raw])[0],
                        immediate_result=copy.deepcopy(e.last_result), responses=packets(output), before=before)
                    follow['requests'].append(request_record)
                    deliver(output)
                    for _ in range(80):
                        if e.pending is None:
                            break
                        poll()
                    request_record['after'] = state(case)
                    request_record['events'] = copy.deepcopy(follow['events'][event_start:])
                    request_record['hp_damage'] = before['npc']['hp'][0] - request_record['after']['npc']['hp'][0]
            follow['final'] = state(case)
            before_commit = copy.deepcopy(case.flow.store.state.story_opening)
            case.flow.submit(16819, -1)
            follow['validation'].update(
                no_learned_root_injection=learned == {s.skill_id for s in skills.entries},
                quest_unchanged=follow['initial']['quest'] == follow['final']['quest'] == case.flow.store.state.story_opening,
                level_one=case.session.role['level'] == 1,
                experience_unchanged=follow['initial']['experience'] == follow['final']['experience'],
                unbeaten_commit_rejected=case.flow.store.state.story_opening == before_commit,
                all_sent_packets_read_on_actual_peer=all(t['peer_bytes_match'] for t in follow['transport']),
                no_entity_before_send=all(t['before']['entity'] is None
                    for t in follow['transport'] if t['packet']['opcode'] == '0x58d'),
            )
            assert all(follow['validation'].values()), follow['validation']
    except Exception as error:
        follow['error'] = dict(type=type(error).__name__, message=str(error), traceback=traceback.format_exc())
        raise
    finally:
        case.doCleanups()
        follow['elapsed_wall_s'] = round(time.perf_counter() - started, 3)
        follow['validation']['temporary_store_removed'] = temp_root is not None and not temp_root.exists()
        follow['source_after_sha256'] = {p: digest(ROOT / p) for p in sources}
        follow['sources_changed_during_run'] = [p for p in sources
            if follow['source_sha256'][p] != follow['source_after_sha256'][p]]
        if 'error' not in follow:
            summarize(report)
        OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('sister_followup', json.dumps(dict(elapsed=follow['elapsed_wall_s'],
        blocker=follow.get('bounded_blocker'), entity=follow['final']['sister']['entity'],
        requests=[r['immediate_result'] for r in follow['requests']]), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measure', action='store_true', help='用隔离fixture生成一次实际测量')
    parser.add_argument('--summarize', action='store_true', help='仅从已有测量生成结论，不重跑角色链')
    parser.add_argument('--sister-followup', action='store_true', help='一次有界正常召唤/真实socket发送/妹妹技能验证')
    args = parser.parse_args()
    if args.measure:
        run()
    elif args.sister_followup:
        sister_followup()
    elif args.summarize:
        report = json.loads(OUT.read_text(encoding='utf-8'))
        summarize(report)
        report['postprocessing'] = dict(
            method='derive summary from saved requests/events only; no runtime replay',
            measured_probe_sha256=report['source_sha256']['static/story_xueyi_fresh_skill_probe.py'],
            current_probe_sha256=digest(Path(__file__)),
        )
        OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    verify()
