"""隔离新角色、正式装备与正常伴生实体的有界战斗测量。"""
import argparse
import copy
from contextlib import ExitStack
from dataclasses import asdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import socket
import struct
import sys
import time
from types import MethodType
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from static.story_xueyi_fresh_skill_probe import digest, packets, pending, state
from static.story_xueyi_fresh_sister_probe import identity, INPUTS

OUT = ROOT / 'static/story_xueyi_fresh_rotation_probe.json'
AUDIT = ROOT / 'static/story_xueyi_fresh_rotation_audit.json'
SOURCES = tuple(dict.fromkeys((*INPUTS,
    'static/story_xueyi_fresh_rotation_probe.py',
    'static/careers/StarterEquipmentConfig.xml', 'static/equipment/catalog.json',
    'static/story_xueyi_fresh_combat_source_audit.json',
    'career_profiles.py', 'native_growth_profile.py', 'world_mob_combat.py',
    'native_career_sister_combat.py', 'native_career_sequence.py',
)))


def original_slices():
    retained = json.loads((ROOT / 'static/story_xueyi_fresh_combat_source_audit.json').read_bytes())
    rows = []
    for ref in retained['evidence']:
        if ref['id'] not in ('role_runtime_config', 'newbie_award_table',
                             'npc10160019', 'xueyi_level1_attributes', 'map13950'):
            continue
        source = ROOT.parents[1] / ref['file']
        with source.open('rb') as handle:
            handle.seek(ref['offset'])
            raw = handle.read(ref['length'])
        assert len(raw) == ref['length'] and hashlib.sha256(raw).hexdigest() == ref['sha256']
        rows.append(dict(ref, absolute_path=str(source), bytes_verified=True))
    assert len(rows) == 5
    return rows


class RotationProbe:
    def __init__(self, case, report):
        from native_local_server import wire
        self.case, self.report, self.wire = case, report, wire
        self.skills = case.session.active[0]
        self.entry = self.skills.entry_skills
        self.runtime = case.session.sister_runtime
        self.target = case.mobs.entries['23']['actor']
        point = case.mobs.points['23']
        self.position = (point['x'] - 40, point['y'], 76526, point['layer'])
        self.connection = case.session.connection
        peers = [fn.__self__ for fn, _, _ in case._cleanups
                 if isinstance(fn, MethodType) and isinstance(fn.__self__, socket.socket)
                 and fn.__self__ is not self.connection]
        assert len(peers) == 1
        self.peer = peers[0]
        self.peer.settimeout(.5)
        self.flow = 3100
        self.sent_packets = set()

    def deliver(self, rows):
        for packet in rows:
            if packet in self.sent_packets:
                continue
            before = self.runtime.ensure().ledger()
            if not self.case.session.send_owned_response(self.connection, packet):
                continue
            expected, actual = self.wire(packet), b''
            while len(actual) < len(expected):
                part = self.peer.recv(len(expected) - len(actual))
                assert part, 'Socket peer closed before the owned send was read'
                actual += part
            assert actual == expected
            self.sent_packets.add(packet)
            self.report['transport'].append(dict(time=self.case.clock.now,
                packet=packets([packet])[0], wire_length=len(actual), peer_bytes_match=True,
                before_entity=before['entity'], after_entity=self.runtime.ensure().ledger()['entity'],
                receipts=len(self.runtime.receipts)))

    def poll(self):
        case = self.case
        case.clock.now += .1
        case.sample(*self.position)
        queued = case.sent[:]
        case.sent.clear()
        for message in queued:
            if message['type'] != 'npc_height_query':
                continue
            result = copy.deepcopy(message['payload'])
            result['kind'] = 'npc_height_result'
            for point in result['points']:
                point.update(ok=True, physical_z=76526, wire_z=38263, z_factor=2)
            assert case.terrain.receive(result)
            self.report['terrain_replies'].append(result)
        self.deliver(case.mobs.accepted(self.skills.poll_replies()))
        self.deliver(case.mobs.poll_replies())
        self.deliver(self.runtime.poll())

    def cast(self, root, *, ground=False):
        from static.world_mobs.test_world_mob_runtime import request
        case, report = self.case, self.report
        learned = {s.skill_id for s in self.skills.entries}
        assert root in learned and self.entry.handles(root), root
        assert self.entry.pending is None, pending(self.entry)
        summons = case.session.fashion_summons
        while case.clock.now < summons.cooldowns.get((case.flow.role['actor_id'], 0), 0):
            self.poll()
        case.sample(*self.position)
        before = state(case)
        start_event, start_quote = len(report['events']), len(report['quotes'])
        self.flow += 1
        options = dict(actor=case.flow.role['actor_id'])
        if ground:
            options.update(target_type=2, target_raw=struct.pack('>4i',
                self.position[3], self.position[0], self.position[1], 38263))
        raw = request(root, self.flow, 0 if ground else self.target, **options)
        response = case.session.handle_request(0x172, raw)
        immediate = copy.deepcopy(self.entry.last_result)
        phase = pending(self.entry)
        self.deliver(response)
        deadline = case.clock.now + 12
        while case.clock.now < deadline:
            self.poll()
            from native_entry_motion import jobs
            if (self.entry.pending is None and self.runtime.ensure().ledger()['pending'] is None
                    and not jobs(case.mobs)):
                break
        after = state(case)
        events = report['events'][start_event:]
        record = dict(root=root, flow=self.flow, before=before, after=after,
            immediate_result=immediate, initial_phase=phase, final_result=copy.deepcopy(self.entry.last_result),
            request=packets([raw])[0], quote_indices=[start_quote, len(report['quotes'])],
            events=events, hp_damage=before['npc']['hp'][0] - after['npc']['hp'][0],
            simulated_elapsed=after['clock'] - before['clock'], pending_at_bound=pending(self.entry))
        record['motion_jobs_at_bound'] = len(jobs(case.mobs))
        report['requests'].append(record)
        print('rotation', root, 'result', immediate, 'damage', record['hp_damage'],
              'quotes', record['quote_indices'], flush=True)
        assert record['pending_at_bound'] is None, record
        assert record['motion_jobs_at_bound'] == 0, record
        return record


def measure():
    from static.test_story_xueyi_fresh_chain import XueyiFreshChainTests
    import native_dungeon_damage as damage
    import native_career_sister_combat as sister_combat
    from native_purchase_store import PurchaseStore

    assert not OUT.exists(), 'Keep prior measurements; use a new exclusive output for a new run'
    assert not AUDIT.exists(), 'Keep prior audit'
    started = time.perf_counter()
    report = dict(schema='story-xueyi-fresh-rotation-probe-v1',
        measured_at=datetime.now().astimezone().isoformat(),
        source_sha256={p: digest(ROOT / p) for p in SOURCES},
        original_slices=original_slices(), events=[], quotes=[], requests=[],
        transport=[], terrain_replies=[], validation={},
        method=dict(character='actual temporary fresh/login/create/select/D47; unchanged learned list and level',
            equipment='current production five original starter items, no extra grants',
            summon='normal11141068 request; actual socketpair sendall/read; TerrainBridge test height76526',
            observations='quote_attack wrapper calls original exactly once with identical arguments and returns identical result; prepared quotes are not assumed committed',
            clock='100ms simulated steps with fresh TerrainBridge samples, maximum12s per input',
            scope='current offline calculator only; no game process, injection or real save access'))
    case = XueyiFreshChainTests(methodName='runTest')
    temporary = None
    try:
        case.setUp()
        temporary = case.flow.fixture.root
        assert case.flow.store.path.is_relative_to(temporary)
        case.addCleanup(case.session.close)
        report['isolation'] = dict(root=str(temporary), store=str(case.flow.store.path))
        report['fresh_identity'] = identity(case.session.active[0])
        case.reach_first_sparring()
        case.mobs.poll_replies()
        probe = RotationProbe(case, report)
        case.place(*probe.position)
        skills, entry = probe.skills, probe.entry
        report['equipment'] = [asdict(i) for i in case.flow.store.state.equipped]
        assert [i['template_id'] for i in report['equipment']] == [7301001,7302001,7304001,7305001,7308001]
        assert [i['position'] for i in report['equipment']] == [0,1,4,6,8]
        report['sparring_identity'] = identity(skills)
        report['attribute_projection'] = {name: {key: copy.deepcopy(profile[key])
            for key in ('level', 'primary', 'fight', 'powers')}
            for name, profile in (('base', case.session.base_profile), ('current', skills.profile))}
        report['entry_sources'] = entry.data['sources']
        report['xp_contract'] = {key: copy.deepcopy(entry.row(11141070)[key])
            for key in ('id', 'costMP', 'cdLength', 'words', 'functions', 'subSkills')}

        def observer(name, original):
            def emit(tag, **details):
                report['events'].append(dict(source=name, time=case.clock.now,
                    tag=tag, details=copy.deepcopy(details)))
                original(tag, **details)
            return emit

        original_quote = damage.quote_attack

        def quote(skill, caster, target, **kwargs):
            result = original_quote(skill, caster, target, **kwargs)
            report['quotes'].append(dict(time=case.clock.now, request_flow=probe.flow,
                caster=dict(actor=caster.actor_id, kind=caster.kind, level=caster.level,
                    stats=asdict(caster.stats), outgoing_hp_multiplier=caster.outgoing_hp_multiplier),
                target=dict(actor=target.actor_id, kind=target.kind, level=target.level,
                    stats=asdict(target.stats), hp_damage_multiplier=target.hp_damage_multiplier, hp_floor=target.hp_floor),
                career_modifiers=asdict(kwargs['career_modifiers']) if kwargs.get('career_modifiers') is not None else None,
                event_modifiers=repr(kwargs.get('event_modifiers')), plan=copy.deepcopy(result)))
            return result

        with ExitStack() as stack:
            for name, obj in (('Skills', skills), ('Entry', entry), ('World', case.mobs),
                              ('Sister', probe.runtime)):
                stack.enter_context(patch.object(obj, 'emit', observer(name, obj.emit)))
            stack.enter_context(patch.object(skills, 'clock', case.clock))
            stack.enter_context(patch.object(entry, 'clock', case.clock))
            stack.enter_context(patch.object(damage, 'quote_attack', quote))
            stack.enter_context(patch.object(sister_combat, 'quote_attack', quote))
            report['initial'] = state(case)
            probe.cast(11141068, ground=True)
            assert probe.runtime.ensure().ledger()['entity']['template'] == 11113001
            report['after_summon'] = state(case)
            # 按已恢复输入顺序发请求；不向子技能发C2S，不清CD、不补资源。
            for root in (11141018,11141018,11141018,11141026,11141026,11141026,
                         11141026,11141026,11141022,11141037,11141045,11141047,
                         11141070,11141032,11141034):
                if not case.mobs.entries['23']['alive']:
                    break
                probe.cast(root)
            report['final'] = state(case)
            before = copy.deepcopy(case.flow.store.state.story_opening)
            case.flow.submit(16819, -1)
            persisted = PurchaseStore(case.flow.store.path, case.flow.store.actor, case.flow.store.policies).state
            report['validation'].update(
                learned_list_unchanged=report['fresh_identity']['learned_entries'] == identity(skills)['learned_entries'],
                level_one=case.session.role['level'] == 1,
                quest_unchanged=report['initial']['quest'] == report['final']['quest'] == before,
                unbeaten_commit_rejected=case.flow.store.state.story_opening == before,
                persisted_quest_matches=persisted.story_opening == before,
                experience_unchanged=report['initial']['experience'] == report['final']['experience'],
                wallets_unchanged=report['initial']['wallets'] == report['final']['wallets'],
                socket_bytes_match=bool(report['transport']) and all(t['peer_bytes_match'] for t in report['transport']),
                request_hp_deltas_sum=report['initial']['npc']['hp'][0] - report['final']['npc']['hp'][0] == sum(r['hp_damage'] for r in report['requests']),
            )
            assert all(report['validation'].values()), report['validation']
    except Exception as error:
        report['error'] = dict(type=type(error).__name__, message=str(error))
        raise
    finally:
        case.doCleanups()
        report['elapsed_wall_s'] = round(time.perf_counter() - started, 3)
        report['validation']['temporary_store_removed'] = temporary is not None and not temporary.exists()
        report['source_after_sha256'] = {p: digest(ROOT / p) for p in SOURCES}
        report['sources_changed_during_run'] = [p for p in SOURCES
            if report['source_sha256'][p] != report['source_after_sha256'][p]]
        with OUT.open('x', encoding='utf-8') as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write('\n')
    return report


def verify():
    report = json.loads(OUT.read_bytes())
    assert report['schema'] == 'story-xueyi-fresh-rotation-probe-v1'
    assert all(report['validation'].values()), report['validation']
    assert 'error' not in report, report.get('error')
    assert 'final' in report
    for record in report['requests']:
        assert record['pending_at_bound'] is None
        assert record['motion_jobs_at_bound'] == 0
        assert record['root'] in {r['skill_id'] for r in report['fresh_identity']['learned_entries']}
    spawn = [t for t in report['transport'] if t['packet']['opcode'] == '0x58d']
    assert len(spawn) == 1 and spawn[0]['before_entity'] is None and spawn[0]['after_entity'] is None
    assert spawn[0]['receipts'] == 1
    assert report['after_summon']['sister']['entity']['template'] == 11113001
    print(json.dumps(dict(verified=True, requests=len(report['requests']), quotes=len(report['quotes']),
        npc_hp=report['final']['npc']['hp'], quest=report['final']['quest'],
        elapsed=report['elapsed_wall_s'], sha256=digest(OUT)), ensure_ascii=False))
    return report


def build_audit():
    report = verify()
    unique, seen = [], set()
    for index, quote in enumerate(report['quotes']):
        key = json.dumps(quote, sort_keys=True)
        if key not in seen:
            seen.add(key)
            unique.append(index)
    # 同一准备报价可经预检和正式路径被观察两次；按完整快照去重，不将其计为两次攻击。
    requests = []
    for record in report['requests']:
        first, end = record['quote_indices']
        indices = [i for i in unique if first <= i < end]
        quoted = sum(report['quotes'][i]['plan']['damage'] for i in indices)
        events = [e['details'] for e in record['events'] if e['tag'] == 'world_mob_hit']
        assert record['hp_damage'] == quoted == sum(e['damage'] for e in events)
        phases = [e['details'] for e in record['events'] if e['tag'] == 'career_world_entry_phase_committed']
        if record['root'] != 11141068:
            assert all(p['reason'] is None for p in phases)
        requests.append(dict(root=record['root'], flow=record['flow'],
            immediate_result=record['immediate_result'], final_result=record['final_result'],
            unique_quote_indices=indices, issued_phase_skills=[p['skill'] for p in phases],
            coefficient_policies=[p['coefficient_policy'] for p in phases],
            phase_reasons=[p['reason'] for p in phases],
            damage=record['hp_damage'], npc_hp=record['after']['npc']['hp'],
            pending_at_bound=record['pending_at_bound'], motion_jobs_at_bound=record['motion_jobs_at_bound']))
    hits = [h for i in unique for h in report['quotes'][i]['plan']['hits']]
    assert all(h['hit'] == (h['rolls'][0] < h['hit_chance']) for h in hits)
    assert all(h['block_chance'] == 0 and not h['blocked'] for h in hits)
    assert all(not h['critical'] for h in hits)
    assert all(abs(h['mitigation'] - 240 / 1340) < 1e-12 for h in hits)
    caster_quotes = {kind: [report['quotes'][i] for i in unique
                          if report['quotes'][i]['caster']['kind'] == kind] for kind in ('player', 'npc')}
    player, sister = caster_quotes['player'], caster_quotes['npc']
    assert all(h['hit_chance'] == .3055 for q in player for h in q['plan']['hits'])
    assert all(h['hit_chance'] == .9005 for q in sister for h in q['plan']['hits'])
    source_refs, original_xp = [], []
    for filename, sha in report['entry_sources']:
        folder = 'learning' if filename.endswith('joint_fusion_motion.json') else 'combat'
        path = ROOT / 'static' / folder / filename
        assert digest(path) == sha
        document = json.loads(path.read_bytes())
        source_refs.append(dict(path=str(path), sha256=sha))
        original_xp.extend(r for r in document['conditions']['rows'] if r['id'] == 11141070)
    assert len(original_xp) == 1
    for function in ('NeedsCostExtraFunc', 'CostExtraFunc'):
        assert original_xp[0]['functions'][function] == report['xp_contract']['functions'][function]
    gate = report['xp_contract']['functions']['NeedsCostExtraFunc']['frames'][0]
    assert [a['value'] for a in gate['conditions'][0]['arguments']] == ['EventSource','XP','<','500','Number']
    assert [o['operation_name'] for o in gate['operations']] == ['BlockEvent','ErrorMsg']
    equipment = json.loads((ROOT / 'static/equipment/catalog.json').read_bytes())['items']
    equipment_rows = []
    for item in report['equipment']:
        row = equipment[str(item['template_id'])]
        assert hashlib.sha256(bytes.fromhex(row['raw_hex'])).hexdigest() == row['raw_sha256']
        assert row['property1'] == row['property2'] == row['property3'] == 0
        equipment_rows.append({k: row[k] for k in ('id','allowed_slots','level_min','property1','property2','property3','raw_sha256')})
    retained = json.loads((ROOT / 'static/story_xueyi_fresh_combat_source_audit.json').read_bytes())
    audit = dict(schema='story-xueyi-fresh-rotation-audit-v1',
        date=datetime.now().astimezone().isoformat(), measurement=str(OUT), measurement_sha256=digest(OUT),
        measured_probe_sha256=report['source_sha256']['static/story_xueyi_fresh_rotation_probe.py'],
        current_probe_sha256=digest(Path(__file__)),
        source_changes_during_measurement=report['sources_changed_during_run'],
        source_drift_since_measurement=[p for p, sha in report['source_after_sha256'].items() if digest(ROOT / p) != sha],
        original_slices=original_slices(), entry_condition_sources=source_refs,
        five_original_equipment_rows=equipment_rows, requests=requests,
        result=dict(requests=len(requests), prepared_quote_observations=len(report['quotes']),
            distinct_quote_snapshots=len(unique), duplicate_observations=len(report['quotes'])-len(unique),
            distinct_quote_indices=unique, hit_leaf_snapshots=sum(h['hit'] for h in hits),
            missed_leaf_snapshots=sum(not h['hit'] for h in hits),
            total_committed_hp_damage=report['initial']['npc']['hp'][0]-report['final']['npc']['hp'][0],
            owner_committed_hp_damage=sum(q['plan']['damage'] for q in player),
            sister_committed_hp_damage=sum(q['plan']['damage'] for q in sister),
            target_hp=report['final']['npc']['hp'], quest=report['final']['quest'],
            simulated_seconds=round(report['final']['clock']-report['initial']['clock'],3),
            elapsed_wall_seconds=report['elapsed_wall_s'], defeated=not report['final']['npc']['alive']),
        diagnosis=dict(
            story='fresh剧情连续到16819 bits4；HP确实提交下降，未击败提交被拒绝。没有本样本的剧情推进条件误拒证据。',
            skill_entry='正常11141068送出后出生11113001；普攻3输入、五连5输入、帷幔3阶段、37/45、47、32及34均完成各自正式阶段，其伤害阶段reason均空。',
            summon_targeting='11141068伴生实体成功落地，但其非伤害主阶段仍记录Unresolved original method/model (3,2)。这是当前地面召唤选区的已知未支持项，没有阻止实体出生或后续妹妹伤害；不能将它算成伤害阶段成功。',
            xp_gate='11141070精确原NeedsCostExtraFunc：XP<500→BlockEvent(All)+ErrorMsg25014；当前XP=0/1000，拒绝符合保留原门槛。未补XP重测。',
            current_offline_damage='姐姐lv1对NPC lv120：命中率0.3055；有效防御1100使保留倍率240/1340=0.1791044776。妹妹NPC分支命中率0.9005，实际贡献34点。15个不同miss报价均由所记录随机数超过命中率解释，未发生格挡或暴击。',
            attributes='base lv1为HP280/外攻9..9/内攻2..2；已合成additional3101后HP326/外攻26..36/内攻4..4、primary2/2/2/2/2/0。没有additional3101漏合成证据。五件原装备property1/2/3均0，补齐衣装不等于补攻击。',
            no_hp_lock='所有已发出伤害报价目标hp_floor=0、hp_damage_multiplier=1；目标不受本地HP阈值截断，伤害报价与真实HP逐请求一致。',
            completion='本次16输入/16.6秒仅70伤害，不能认定16819已可合理完成，更未击败；不能由短样本外推原服务器击败时长。',
            production_patch='当前停滞已收窄到现有低等级属性在离线公式下的伤害/命中，以及未恢复的教学增益或原伤害契约；没有支持修改生产伤害、NPC或任务门槛的证据，未提供猜测补丁。'),
        original_contract_unknowns=retained['missing_sources'],
        local_skill_boundaries=[
            '11141037/45正式离线路径当前采用11141018→11141019的LOCAL系数桥接；不是恢复了原妹妹AI伤害映射。',
            '11141022三阶段、32防御伤害/时序与34原351系数投影包含既有LOCAL策略；各请求coefficient_policies保留原标记。',
            'native_dungeon_damage原服务器公式、LifeDamageParam及DamageBalanceTable场景适用性未恢复。',
            'TerrainBridge高度和玩家位置是临时夹具输入，真实socketpair只证明sendall收据；未观察游戏渲染、物理到达或原服务器ACK。'],
        investigation_history=[
            dict(file='static/story_xueyi_fresh_rotation_probe_attempt1.json', outcome='夹具重复送同一owned packet后等待被抑制的第二次socket发送而超时；复用旧探针去重做法修正，仅是探针问题。'),
            dict(file='static/story_xueyi_fresh_rotation_probe_attempt2.json', outcome='16输入70伤害已得出；34还留下motion job，因此补入实际WorldMobRuntime.poll_replies并重测为当前报告。'),
            dict(outcome='新增回归曾把world_mob_hit总数误当姐姐单独伤害；该事件包含妹妹提交。随后核实妹妹共击并入统一ActionOwner安装，改在真实ActionOwner.install_after_store成功后读取actual_sister_source报价；未改生产代码。')],
        validation=dict(report['validation'], original_slices_rehashed=True,
            actual_hp_matches_distinct_quotes_and_committed_hit_events=True,
            observed_misses_explained_by_retained_rolls=True, xp_gate_matches_saved_original_callback=True,
            all_accepted_damage_phases_except_utility_summon_have_no_reason=True, production_edited=False, shared_story_files_edited=False),
        next_evidence='仅继续恢复已定位场景13950教学Buff5004/202101159等、NPC2551的完整效果及服务端消费者；先明确效果，再由父级决定最小生产patch。')
    assert sum(q['plan']['damage'] for q in player+sister) == audit['result']['total_committed_hp_damage']
    assert all(q['target']['hp_floor'] == 0 and q['target']['hp_damage_multiplier'] == 1 for q in report['quotes'])
    with AUDIT.open('x', encoding='utf-8') as handle:
        json.dump(audit, handle, ensure_ascii=False, indent=2)
        handle.write('\n')
    print(json.dumps(dict(audit=str(AUDIT), result=audit['result']), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measure', action='store_true')
    parser.add_argument('--audit', action='store_true', help='从保留测量和只读原件生成新专属审计')
    args = parser.parse_args()
    if args.measure:
        measure()
    if args.audit:
        build_audit()
    else:
        verify()
