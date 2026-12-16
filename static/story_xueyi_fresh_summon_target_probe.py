"""单次正常召唤的选区分派及保留轮转证据来源；默认只读验证。"""
import argparse
import ast
import copy
from dataclasses import asdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import time
import traceback
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from static.story_xueyi_fresh_skill_probe import digest, state
from static.story_xueyi_fresh_rotation_probe import RotationProbe, SOURCES as ROTATION_SOURCES

OUT = ROOT / 'static/story_xueyi_fresh_summon_target_probe.json'
AUDIT = ROOT / 'static/story_xueyi_fresh_summon_target_audit.json'
ROTATION = ROOT / 'static/story_xueyi_fresh_rotation_probe.json'
ROTATION_SHA = '91303ead09d14d75c6f545acead8d615a5d8c6005ad08de56b9b1aac03daf535'
INPUTS = tuple(dict.fromkeys((*ROTATION_SOURCES,
    'static/story_xueyi_fresh_summon_target_probe.py',
    'native_career_primary_batch.py', 'native_career_area_owner.py',
    'native_career_phase_sources.py', 'native_career_entry_resources.py',
    'native_fusion.py', 'native_career_cast_bridge.py',
    'static/careers/career_runtime.json', 'static/learning/fusion_catalog.json',
    'static/protocol/skill_resource_reflection_full.txt',
    'static/skills/description_lua_audit.json',
)))


def source_comparison():
    from native_entry_skills import EntrySkills, fields, resources
    from native_career_phase_sources import resolution, can_damage
    from native_career_area_owner import geometry, DeferredGeometry
    from native_fusion import compose_profile, catalog
    from native_xueyi_fusion import adapt

    saved = json.loads((ROOT / 'static/careers/career_runtime.json').read_bytes())
    original = next(r for r in saved['rows'] if r['id'] == 11141068)
    profiles = json.loads((ROOT / 'static/careers/career_runtime_profiles.json').read_bytes())['profiles']
    profile = copy.deepcopy(profiles['11'])
    profile['_description_semantics_enabled'] = True
    e = EntrySkills(1, profile)
    row = e.row(11141068)
    prefix = struct.pack('<32I', *original['words'])
    assert all(row[k] == v for k, v in original.items())
    assert original['selection'] == dict(cooperatorType=0, refPoint=0, method=3,
        connectivity=1, modelType=2, range=600, identity=0, distanceMin=0, distanceMax=2500)
    try:
        geometry(row)
    except DeferredGeometry as error:
        failure = str(error)
    else:
        raise AssertionError('Original summon geometry is now supported; refresh diagnosis')
    assert failure == 'Unresolved original method/model (3, 2)'
    assert resolution(e, row)[0] == (11141068,)
    assert 11141068 not in resources()['rows']
    assert all(f.get('offline_omitted_unknown') is True for f in row['functions'].values())

    # 只在脱离角色/Store的纯目录投影中对照同族融合；不授予fresh角色融合或等级。
    high = copy.deepcopy(profile)
    high['level'] = 155
    fused = compose_profile(high, dict(version=1, selected_serial=12, backup=[]))
    comparator = EntrySkills(1, fused)
    raw = comparator.row(11144068)
    plan = dict(spell=11144068, stages=[dict(skill=11144068, row=copy.deepcopy(raw))])
    projected = adapt(comparator, plan, {})['stages'][0]['row']
    assert original['selection'] == raw['selection']
    assert original['words'][24:29] == raw['words'][24:29]
    assert original['behaviorID'] == raw['behaviorID']
    assert can_damage(comparator, raw) and not can_damage(comparator, projected)
    assert raw['words'] == projected['words']
    descriptions = json.loads((ROOT / 'static/skills/description_lua_audit.json').read_bytes())
    texts = {r['id']: r for r in descriptions['rows'] if r['id'] in (11141068, 11144068)}
    assert len(texts) == 2 and not texts[11141068]['skillvalue']
    common = '妹妹会在目标区域降临，同时聚拢周围的敌人'
    assert all(common in r['detailed'] for r in texts.values())
    return dict(
        normal=dict(skill=11141068, saved_original=original, effective=row,
            prefix_bytes=len(prefix), prefix_sha256=hashlib.sha256(prefix).hexdigest(),
            fields=fields(row), damage_resolution=resolution(e, row), geometry_failure=failure,
            original_callback_capture_present=False, full_raw_present='raw_hex' in row),
        comparator=dict(skill=11144068, original_binding=next(r for r in catalog()['rows'] if r['target'] == 11144068),
            original_definition=catalog()['definitions']['11144068'],
            original_fields=fields(raw), raw_can_damage=can_damage(comparator, raw),
            projected_can_damage=can_damage(comparator, projected),
            support_marker=projected['_career_current_support_root'],
            policy=projected['_career_support_policy'], raw_words_unchanged=True,
            comparison_scope='pure catalog projection only;no role,Store,skill grant or runtime fusion change'),
        descriptions=texts,
        target_flags=dict(cooperatorType=dict(value=0, meaning='retained original bitfield;no cooperator requested'),
            refPoint=dict(value=0, symbol='SRFP_NONE'), method=dict(value=3, symbol='SM_AREA_FRAME'),
            modelType=dict(value=2, symbol='SMT_ROUND'), identity=dict(value=0, symbol='SI_ENEMY'),
            connectivity=dict(value=1, meaning='retained original enum;not server LOS/path proof'),
            enable_target_in_area_frame=dict(offset='0x20d', value=None,
                reason='saved128-byte skill prefix does not include this byte;no full raw row'),
            original_affected_objects='Description: selected ground creates sister and gathers surrounding enemies;this does not prove when or whether positive root fields apply to enemy life'),
    )


def reflection_bytes():
    """只读核对保留反汇编的关键字节；不连接或运行客户端。"""
    text_path = ROOT / 'static/protocol/skill_resource_reflection_full.txt'
    lines = text_path.read_text(encoding='utf-8').splitlines()
    encoded = {int(m[1], 16): bytes.fromhex(m[2]) for line in lines
               if (m := re.match(r'^([0-9a-f]{8}) ([0-9a-f]+) ', line))}
    dump = ROOT.parents[1] / 'analysis/protect/out/client_text_nr2.bin'
    mapping = dump.with_suffix('.map.json')
    regions = json.loads(mapping.read_bytes())['regions']
    # 字段偏移/枚举注册的原机器码；未由数值自行命名。
    addresses = (0x49ecb04, 0x49ecb0b, 0x49ecde4, 0x49ecdeb,
                 0x49ed937, 0x49ed93e, 0x49f010b, 0x49f011f)
    rows = []
    with dump.open('rb') as handle:
        for va in addresses:
            expected = encoded[va]
            region = next(r for r in regions if r['va'] <= va and va + len(expected) <= r['va'] + r['size'])
            offset = region['off'] + va - region['va']
            handle.seek(offset)
            actual = handle.read(len(expected))
            assert actual == expected, hex(va)
            rows.append(dict(va=hex(va), file_offset=offset, bytes_hex=actual.hex(),
                sha256=hashlib.sha256(actual).hexdigest(), bytes_verified=True))
    return dict(disassembly=str(text_path), disassembly_sha256=digest(text_path),
        original_saved_dump=str(dump), dump_size=dump.stat().st_size,
        saved_map=str(mapping), map_sha256=digest(mapping), slices=rows,
        boundary='historical saved client code bytes only;no live-byte equivalence or server implementation claim')


def rotation_provenance():
    from static.story_xueyi_fresh_rotation_probe import verify
    assert digest(ROTATION) == ROTATION_SHA
    before = digest(ROTATION)
    report = verify()
    source = ROOT / 'static/story_xueyi_fresh_rotation_probe.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    measure = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'measure')
    quote = next(n for n in ast.walk(measure) if isinstance(n, ast.FunctionDef) and n.name == 'quote')
    assert ast.unparse(quote.body[0]) == 'result = original_quote(skill, caster, target, **kwargs)'
    assert ast.unparse(quote.body[-1]) == 'return result'
    calls = [n for n in ast.walk(quote) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'original_quote']
    assert len(calls) == 1
    assert not {'transport', 'terrain_replies', 'peer', 'receive', 'recv'} & {n.id for n in ast.walk(quote) if isinstance(n, ast.Name)}
    unique = list({json.dumps(q, sort_keys=True): q for q in report['quotes']}.values())
    assert all(q['plan']['original_server_formula'] is False for q in unique)
    assert all(q['plan']['policy'] == 'offline-dungeon-combat-v1' for q in unique)
    assert all(set(t['packet']) == {'opcode', 'length', 'sha256'} for t in report['transport'])
    for request in report['requests']:
        start, end = request['quote_indices']
        observed = list({json.dumps(q, sort_keys=True): q for q in report['quotes'][start:end]}.values())
        hit_events = [e['details'] for e in request['events'] if e['tag'] == 'world_mob_hit']
        assert request['hp_damage'] == sum(q['plan']['damage'] for q in observed) == sum(e['damage'] for e in hit_events)
    summon = report['requests'][0]
    assert summon['root'] == 11141068 and summon['quote_indices'] == [0, 0] and summon['hp_damage'] == 0
    phases = [e['details'] for e in summon['events'] if e['tag'] == 'career_world_entry_phase_committed']
    assert [p['reason'] for p in phases] == ['Unresolved original method/model (3, 2)']
    damage_source = (ROOT / 'native_dungeon_damage.py').read_text(encoding='utf-8')
    assert "'original_fields':copy.deepcopy(f)" in damage_source.replace(' ', '')
    assert digest(ROTATION) == before
    return dict(measurement_sha256=before, read_only_verified=True,
        quote_wrapper_calls_calculator_once_and_returns_same_object=True,
        all_distinct_quotes_mark_original_server_formula_false=True,
        distinct_quote_snapshots=len(unique), per_input_hp_matches_quotes_and_committed_events=True,
        summon_quote_count=0, summon_hp_damage=0, summon_phase_reason=phases[0]['reason'],
        client_transport_contains_only_opcode_length_hash=True,
        original_fields_origin='native_dungeon_damage._resolve catalog leaf -> fields f -> hits.original_fields;not parsed event37/DA3/client feedback',
        fixture_input_origin='probe supplies TerrainBridge height and player samples;socket peer bytes only check outbound send identity',
        original_damage_claim=False,
        source_drift_since_measurement=[p for p, sha in report['source_after_sha256'].items() if digest(ROOT / p) != sha],
        boundary='Read-only verification of retained run and current observer source;not a new rotation measurement against changed parent files')


def measure():
    assert not OUT.exists(), 'Preserve existing one-summon measurement'
    from static.test_story_xueyi_fresh_chain import XueyiFreshChainTests
    import native_career_area_owner as area
    from native_career_phase_sources import can_damage, resolution
    from native_career_sequence import resolve_phase_row
    from native_purchase_store import PurchaseStore

    started = time.perf_counter()
    report = dict(schema='story-xueyi-fresh-summon-target-probe-v1',
        measured_at=datetime.now().astimezone().isoformat(),
        source_sha256={p: digest(ROOT / p) for p in INPUTS},
        events=[], quotes=[], requests=[], transport=[], terrain_replies=[], selection_calls=[], validation={})
    case = XueyiFreshChainTests(methodName='runTest')
    temporary = None
    try:
        case.setUp()
        case.addCleanup(case.session.close)
        temporary = case.flow.fixture.root
        assert case.flow.store.path.is_relative_to(temporary)
        case.reach_first_sparring()
        case.mobs.poll_replies()
        probe = RotationProbe(case, report)
        case.place(*probe.position)
        e = probe.entry
        report['isolation'] = dict(root=str(temporary), store=str(case.flow.store.path))
        report['equipment'] = [asdict(item) for item in case.flow.store.state.equipped]
        assert [r['template_id'] for r in report['equipment']] == [7301001, 7302001, 7304001, 7305001, 7308001]
        original = area.select_targets

        def select(owner, controller, packet, context):
            phase = controller.authorize(packet)
            row = resolve_phase_row(controller, phase, context)
            record = dict(root=phase['root'], skill=phase['skill'], ordinal=phase['ordinal'],
                context_target=context['target'], can_damage=can_damage(controller, row),
                resolution=resolution(controller, row), effective_row=copy.deepcopy(row),
                stack=[dict(file=Path(f.filename).name, function=f.name, line=f.lineno)
                       for f in traceback.extract_stack()[-8:]])
            report['selection_calls'].append(record)
            try:
                return original(owner, controller, packet, context)
            except area.DeferredGeometry as error:
                record['failure'] = str(error)
                raise

        def observer(original_emit):
            def emit(tag, **details):
                report['events'].append(dict(time=case.clock.now, tag=tag, details=copy.deepcopy(details)))
                original_emit(tag, **details)
            return emit

        with patch.object(probe.skills, 'clock', case.clock), patch.object(e, 'clock', case.clock), \
             patch.object(area, 'select_targets', select), \
             patch.object(case.mobs, 'emit', observer(case.mobs.emit)), \
             patch.object(e, 'emit', observer(e.emit)):
            report['initial'] = state(case)
            probe.cast(11141068, ground=True)
            report['final'] = state(case)
        persisted = PurchaseStore(case.flow.store.path, case.flow.store.actor, case.flow.store.policies).state
        report['validation'].update(single_input=len(report['requests']) == 1,
            actual_sister_created=report['final']['sister']['entity']['template'] == 11113001,
            hp_unchanged=report['initial']['npc']['hp'] == report['final']['npc']['hp'],
            story_unchanged=report['initial']['quest'] == report['final']['quest'] == persisted.story_opening,
            level_one=case.session.role['level'] == 1,
            experience_unchanged=report['initial']['experience'] == report['final']['experience'],
            wallets_unchanged=report['initial']['wallets'] == report['final']['wallets'],
            original_select_called=len(report['selection_calls']) == 1,
            selection_failure_exact=report['selection_calls'][0]['failure'] == 'Unresolved original method/model (3, 2)',
            no_selected_hostile=not report['selection_calls'][0]['context_target'],
            socket_peer_bytes_match=bool(report['transport']) and all(t['peer_bytes_match'] for t in report['transport']))
        assert all(report['validation'].values()), report['validation']
    finally:
        case.doCleanups()
    report['validation']['temporary_removed'] = temporary is not None and not temporary.exists()
    report['elapsed_wall_s'] = round(time.perf_counter() - started, 3)
    report['source_after_sha256'] = {p: digest(ROOT / p) for p in INPUTS}
    report['sources_changed_during_run'] = [p for p in INPUTS if report['source_sha256'][p] != report['source_after_sha256'][p]]
    with OUT.open('x', encoding='utf-8') as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write('\n')
    print(json.dumps(dict(measurement=str(OUT), validation=report['validation'], elapsed_wall_s=report['elapsed_wall_s']), ensure_ascii=False))


def audit(write=False):
    comparison = source_comparison()
    raw = reflection_bytes()
    provenance = rotation_provenance()
    report = json.loads(OUT.read_bytes())
    assert all(report['validation'].values())
    assert not report['sources_changed_during_run']
    assert len(report['selection_calls']) == 1
    result = dict(schema='story-xueyi-fresh-summon-target-audit-v1',
        date=datetime.now().astimezone().isoformat(), measurement=str(OUT), measurement_sha256=digest(OUT),
        source_sha256={p: digest(ROOT / p) for p in INPUTS},
        comparison=comparison, original_code_byte_checks=raw, rotation_provenance=provenance,
        targeted_reproduction=dict(validation=report['validation'], elapsed_wall_s=report['elapsed_wall_s'],
            simulated_seconds=report['requests'][0]['simulated_elapsed'], select_calls=report['selection_calls'],
            source_drift_since_measurement=[p for p, sha in report['source_after_sha256'].items() if digest(ROOT / p) != sha]),
        decision=dict(
            finding='已复现普通召唤DEFAULT因正系数被can_damage送入primary_batch/area.select_targets，选区在SM_AREA_FRAME/SMT_ROUND处显式未实现；独立Cast/terrain/Store/sendall仍创建妹妹。',
            contract_error_proved=False, production_patch=None,
            why_no_patch='同族11144068有现有明确support投影；普通11141068原始正系数、敌方identity与缺失成功回调并存。描述未列起手伤害，不能据此认定正系数永不生效，也不能复制融合专属非伤害标记或将method3改成2/5。',
            terminology_correction='先前非伤害召唤阶段指此次0报价/0HP变化和描述用途，不代表原始节点系数为零或原服务器已证实无落地攻击。',
            affected_objects='已请求地面XY/layer由独立sister owner验证；出生对象是owned sister；identity0作用域是范围内敌方，二者可同时成立，不能互相替代。'),
        exact_missing=[
            dict(item='11141068 original successful compiled callbacks',
                available='non-null LogicFunc0xa9d79d80 / PreCastFunc0xa9d78a00 pointers;no rows in captured Entry condition batches',
                missing='SelectPosition/PreCast/Logic frames,operand target flags and branch conditions linking ground->owner/sister/hostile;unknown frames are not null callbacks'),
            dict(item='complete original FullSkill11141068 row and area-frame consumer',
                available='saved128-byte prefix and selection scalar fields;original reflection method3/model2/identity0',
                missing='m_bEnableTargetInAreaFrame at0x20d,m_bRandomAreaFrame at0x20c,complete direction/offset/width/height fields and success-path center/selection consumer'),
            dict(item='original server landing and damage contract',
                available='original positive WHIP12/.2/param1,shared summon/gather description;local sibling support rule',
                missing='whether/when those fields settle HP,actual attacker,ground-centered hostile membership/LOS and ordering vs entity landing;no original server successful trace'),
        ],
        boundary=dict(game_started=False, game_injected=False, real_save_changed=False,
            shared_files_edited=False, production_edited=False, damage_numbers_changed=False,
            long_rotation_repeated=False, rotation_measurement_read_only=True,
            new_calls='one normal11141068 only;comparator is pure detached catalog projection'))
    if write:
        with AUDIT.open('x', encoding='utf-8') as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write('\n')
    print(json.dumps(dict(verified=True, audit=str(AUDIT) if write else None,
        contract_error_proved=False, candidate_patch=None, rotation_provenance_verified=True,
        measurement_sha256=digest(OUT)), ensure_ascii=False))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measure', action='store_true')
    parser.add_argument('--audit', action='store_true')
    args = parser.parse_args()
    if args.measure:
        measure()
    else:
        audit(write=args.audit)
