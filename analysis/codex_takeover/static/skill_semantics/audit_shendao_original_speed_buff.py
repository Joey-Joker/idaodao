"""Compact saved original19150002/rank/consumer audit. No process or Store access."""
from pathlib import Path
import contextlib
import hashlib
import io
import json
import struct
from career_profiles import load_profiles
from native_entry_skills import EntrySkills
import native_career_enhancements as enhancement
from skill_protocol import SkillEntry, build_learn_all, decode_learn_all
from static.skill_semantics.audit_native_animation_identity import saved

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
CAPTURE = CORE/'static/feature_resources/runtime_20261029_082307/skills.json'
BUFF_SOURCE = CORE/'static/combat/5aa04bf06ca9409c98864b9e1849ac20_entry_buff_conditions.json'
GUARDS = {
    'modify_event_skill_registration_name': (0x1B1CE78, '488d15a96c9a03'),
    'modify_event_skill_registration_callback': (0x1B1CEA8, '488d0d6144000048894808'),
    'condition_ID_callback': (0x1B1BA98, '488d0d1135000048894808'),
    'condition_ID_exact_fullskill_compare': (0x1B1F014, '483b1da57ad7048bd0751a3b07'),
    'range_max_name_interner': (0x5CAC5C, '488d152d87ef04e838a0140048890559bf2c06'),
    'range_min_name_interner': (0x5CAC8C, '488d15ed86ef04e808a0140048890531bf2c06'),
    'reading_time_name_interner': (0x5CACBC, '488d15dd86ef04e8d89f140048890509bf2c06'),
    'native_attr_dispatch_range_max_min_reading': (0x1B21414, '483bd87430483bda7428483bd97553'),
    'native_attr_update_call': (0x1B2146A, '8b16f34c0f2cc8e8faf1f5ff'),
    'native_attr_per_actor_map': (0x1A80695, '4881c1303b0000'),
    'native_attr_pair_update': (0x1A80705, '8b442478488b5c24708944ca04'),
    'skill_rank_offset': (0x49E9A27, '4883c128'),
    'skill_rank_name': (0x49E9A49, '488d15701f8500'),
    'skill_levelgroup_offset': (0x49E9AEB, '4883c108'),
    'skill_levelgroup_name': (0x49E9B0D, '488d15bc1e8500'),
    'GCD_array_offset': (0x49EE729, '480550010000'),
    'GCD_array_name': (0x49EE750, '488d15b1e68400'),
}


def verify():
    for name, (va, data) in GUARDS.items():
        actual = saved.rd(va, len(bytes.fromhex(data)))
        if actual.hex() != data:
            raise AssertionError((name, hex(va), actual.hex(), data))
    return True


def compact_buff():
    material = enhancement.buff_material(19150002)
    out = dict(id=material['id'], group=material['actual_group'],
        raw_sha256=material['definition']['raw_sha256'], native_id_present=material['native_id_present'],
        source='static/combat/5aa04bf06ca9409c98864b9e1849ac20_entry_buff_conditions.json:conditions.rows[76]', functions={})
    for name in ('PersistFunc', 'SkillOutFunc'):
        out['functions'][name] = [dict(frame=f['index'],
            conditions=[dict(operation=q['operation_name'], args=[a['value'] for a in q['arguments']]) for q in f['conditions']],
            operations=[dict(operation=q['operation_name'], args=[a['value'] for a in q['arguments']]) for q in f['operations']])
            for f in material['definition']['functions'][name]['frames']]
    return out


def ordinary_profile():
    p = load_profiles(130)[8]
    e = EntrySkills(0x10000000000AB, p)
    entries = ([SkillEntry(**r) for r in p['skill_entries']] if 'skill_entries' in p
               else [SkillEntry(s, 1, s) for s in p['skills']])
    packet = build_learn_all(e.actor, entries)
    _, decoded = decode_learn_all(packet)
    relevant = {19107001, 19107101, 19107201, 19107301, 19170201, 19170301}
    view = lambda r: dict(id=r['id'], words0=r['words'][0], level_group_word2=r['words'][2],
        level_word10=r['words'][10], group_at8=r['group_at8'], level_byte=r.get('byte_at28'))
    return dict(character_level=p['level'], explicit_skill_entries='skill_entries' in p,
        learned_codec='original0x187 >IIII(group_id, skill_level, skill_id, type)',
        actual_running_client_observed=False,
        production_formula='native_gameplay.Skills.__init__/update_profile uses SkillEntry(s,1,s) when skill_entries absent; only codec roundtrip is executed here',
        learned=[dict(group_id=r.group_id, level=r.level, skill_id=r.skill_id, type=r.type) for r in decoded],
        rows=[dict(profile=view(r), entry=view(e.row(r['id'])) if r['id'] in e.rows else None)
              for r in p['resources']['rows'] if r['id'] in relevant],
        note='19170201 is ordinary profile skill; absent Entry.rows does not make it unlearned. No skill rank raised to satisfy Buff guards.')


def evidence():
    verify()
    buff = compact_buff()
    targets = sorted({int(c['args'][1]) for frame in buff['functions']['SkillOutFunc']
                      for c in frame['conditions'] if c['operation'] == 'IsEventSkillAttrib'})
    rows = json.loads(CAPTURE.read_bytes())['rows']
    target_rows = [dict(id=r['id'], level_group_word2=r['words'][2], level_word10=r['words'][10],
        level_byte=r['byte_at28'], group_at8=r['group_at8']) for r in rows if r['id'] in targets]
    profile = ordinary_profile()
    current = {r['profile']['id'] for r in profile['rows']}
    return dict(schema='shendao-original19150002-speed-path-readonly-v1', loaded=False, read_only=True,
        sources={str(p.relative_to(CORE)): dict(bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest())
                 for p in (CAPTURE, BUFF_SOURCE, CORE/'static/combat/shared_buff_resources.json',
                           CORE/'career_profiles.py', CORE/'native_gameplay.py', CORE/'native_career_enhancements.py',
                           CORE/'native_entry_skills.py', CORE/'skill_protocol.py', CORE/'native_shendao_mechanics.py')},
        guards={n: dict(va=hex(va), bytes=data) for n, (va, data) in GUARDS.items()},
        original_buff=buff, original_condition_rank_rows=target_rows, current_ordinary_profile=profile,
        exact_prefix_mapping=dict(
            langzi='current learned root19107001 declares original children19107101/19107201/19107301; each current row is rank1 of its own level_group. Buff conditions cover rank7/8 of first two groups, not original input ordinals7/8.',
            yingji='current learned19170201 is rank1 of group19170201; Buff conditions cover group19170201 rank3/4.',
            neighbor19170301='captured level_group19170301 has rank3/4 conditions, but is absent current profile learned/script/resource rows. Do not infer its current active branch association from the neighboring number.',
            namespaces='level_group at+08 is distinct from original CastGroup at+98 and COMBO input sequence; do not conflate them'),
        current_ID_condition_intersection=sorted(current.intersection(targets)),
        original_consumer=dict(condition='IsEventSkillAttrib ID native callback1b1efb0 compares literal ID against eventFullSkill[0], not character level or generic prefix',
            named_native_callback='ModifyEventSkill registered to1b21310 by1b1ce60',
            supported_field_keys={'RangeMax':'global6896bc8 -> FullSkill10c -> type1',
                'RangeMin':'global6896bd0 -> FullSkill108 -> type2',
                'ReadingTime':'global6896bd8 -> FullSkill5c -> type3'},
            supported_operations=['Add','Mul','Replace'],
            destination='1a80670 stores (attribute_type,value) in actor+3b30 map keyed by exact event skill ID; this path has no direct graph/scale call',
            GCDLength_in_this_callback=False,
            further_arguments='callback validates >=3 args and reads first3 only; fourth None and fifth21/22/23 semantics are NOT recovered by this client callback',
            GCD_scalar='original FullSkill has m_nGCDGroupIDArray+138 and m_fGCDLengthArray+150; existence/field names do not prove animation scaling',
            unresolved='captured SkillOut QSCompiledExpression execution -> this named callback map is not fully traced; cannot conclude all native execution paths ignore GCDLength'),
        conclusions=[
            'Production already requests original19150002 native Buff; this read-only audit does not send or claim a fresh native execution receipt.',
            'Current character130 still learns martial skills at rank1. Captured Buff predicates are exact rank7/8 or3/4 FullSkill IDs, with no intersection with current ordinary rows.',
            'No proved GCDLength consumer reaches29fdd10, graphvirtual1e8, or animation duration. Never interpret550/400/200 as animation multipliers.',
            'Original Buff is sent but native speed effect awaits planned unified observation; this known conditional-rank mismatch must be reported, not hidden by granting higher ranks.',
            'Do not change existing LOCAL.7 scheduling or add native writes from this evidence.'
        ],
        neighboring_material=dict(buff19150001='native membership exists, definition uncaptured; no proven lower-rank equivalent SkillOut',
            buff19150003_to10='native memberships exist, definitions uncaptured; no substitute invented'),
        implementation=dict(shared_changed=False, native_writer=False, native_function=False,
            character_or_skill_rank_changed=False, server_LOCAL_point7_changed=False, real_Store_access=False))


if __name__ == '__main__':
    report = evidence()
    (HERE/'shendao_original_speed_buff_audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        for va, size in [(0x1B1CE78,0x3B),(0x1B1F014,0x25),(0x1B21310,0x175),
                         (0x1A80670,0xA8),(0x5CAC50,0x84),(0x49E9A27,0x29),(0x49E9AEB,0x29)]:
            saved.dis(va,size)
    (HERE/'shendao_original_speed_buff_asm.txt').write_text(output.getvalue(),encoding='utf8')
    print(json.dumps(dict(buff=19150002, current_condition_intersection=report['current_ID_condition_intersection'],
        native_animation_consumer_proved=False, shared_changed=False)))
