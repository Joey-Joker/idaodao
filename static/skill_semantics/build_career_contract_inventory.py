"""Offline source-bound inventory. Does not load gameplay or touch role saves.

Text tags are review questions, never recovered formulas or implementation
claims. Original IDs, current source references, and explicit unknowns remain
separate so later repairs can close one contract at a time.
"""
from __future__ import annotations

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parents[2]
OUT = HERE / 'static/skill_semantics'
INPUTS = {
    'principal': 'static/careers/career_skill_profiles.json',
    'runtime': 'static/careers/career_runtime_profiles.json',
    'descriptions': 'static/skills/description_lua_audit.json',
    'enhancements': 'static/combat/career_enhancement_resources.json',
    'knack': 'static/knack/catalog.json',
    'decorators': 'static/knack/deco_groups.json',
    'entry_baseline': 'static/combat/entry_roots_normal_baseline.json',
}
CODE = (
    'native_gameplay.py', 'native_entry_skills.py',
    'native_entry_runtime.py', 'native_entry_world.py',
    'native_entry_effects.py', 'native_career_enhancements.py',
    'native_knack_effects.py', 'native_wudu_advanced.py',
    'native_wudu_dungeon.py', 'native_wudu_tracking.py',
    'native_wudu_chuanfeng.py', 'native_zhenwu_window.py',
    'native_basic_attacks.py', 'native_basic_attack_hit_effects.py',
    'native_entry_buff_drivers.py', 'native_mana_restore.py',
    'native_dungeon_runtime.py', 'native_world_mob_runtime.py',
)
REVIEW_TAGS = {
    'recast_or_followup': r'再次|再度|二次|第二次|二段|第二段|追打',
    'duration_or_tick': r'持续|每秒|每\d+秒|\d+\s*(?:秒|s|S)|调息|冷却',
    'shield_defense_counter': r'护盾|护体|抵御|抵挡|抵消|免疫|减伤|减免|格挡|反击|无敌|吸收',
    'control': r'击倒|击飞|浮空|压制|封穴|眩晕|困住|控制|拉近|击退|后撤',
    'resource_cost_or_return': r'蜃气|霸气|剑意|玉灵|机巧|香意|内息|定力|回复|恢复|消耗|禅|气血',
    'target_or_hit_condition': r'目标|命中|近身|敌人|范围|背后|倒地|破定',
    'summon_or_proxy': r'影子|分身|傀儡|战鹰|妹妹|召唤|替身',
    'damage_over_time': r'流血|中毒|灼烧|周期|持续伤害',
}


def clean(text):
    return re.sub(r'<[^>]*>', '', text or '').replace('\r', '').strip()


def text_contract(text):
    plain = clean(text)
    sentences = [s.strip() for s in re.split(r'[。；\n]+', plain) if s.strip()]
    return {
        'plain_text': plain,
        'placeholder_or_empty': not plain or '效果描述' in plain,
        'review_questions': {
            name: [s for s in sentences if re.search(pattern, s)]
            for name, pattern in REVIEW_TAGS.items() if re.search(pattern, plain)
        },
        'literal_durations': sorted(set(re.findall(r'\d+(?:\.\d+)?\s*(?:秒|分钟|s|S)', plain))),
        'interpretation': 'Text excerpts require implementation and runtime verification; tags do not prove rules.',
    }


def compared_tokens(method, variable):
    """Exact condition/operation tokens accepted by the current Python method."""
    tree = ast.parse((HERE / 'native_entry_skills.py').read_text('utf8'))
    function = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == method)
    out = set()
    for node in ast.walk(function):
        if not isinstance(node, ast.Compare) or not isinstance(node.left, ast.Name) or node.left.id != variable:
            continue
        for child in node.comparators:
            if isinstance(child, ast.Constant) and isinstance(child.value, str): out.add(child.value)
            if isinstance(child, (ast.Tuple, ast.List)):
                out.update(n.value for n in child.elts if isinstance(n, ast.Constant) and isinstance(n.value, str))
    return sorted(out)


def entry_constants():
    tree = ast.parse((HERE / 'native_entry_skills.py').read_text('utf8')); out = {}
    for statement in tree.body:
        if not isinstance(statement, ast.Assign): continue
        names = [n.id for n in statement.targets if isinstance(n, ast.Name)]
        if not set(names) & {'BASE', 'COMBOS', 'CHANNELS', 'SUPPORT', 'CONTROL'}: continue
        value = statement.value
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == 'frozenset':
            value = value.args[0]
        parsed = ast.literal_eval(value)
        out.update({name: parsed for name in names})
    return out


def source_mentions(skill, sources):
    refs = []
    pattern = re.compile(r'(?<!\d)' + str(skill) + r'(?!\d)')
    for name, lines in sources.items():
        found = [{'path': name, 'line': i, 'snippet': line.strip()[:420]}
                 for i, line in enumerate(lines, 1) if pattern.search(line)]
        if found: refs.extend(found[:3])
    return refs


def closure(root, index, material):
    pending = [root]; seen = set()
    while pending:
        sid = pending.pop()
        if sid in seen: continue
        seen.add(sid)
        pending.extend(index.get(sid, {}).get('subSkills', {}).get('values', []))
        definition = material.get(str(sid), {})
        pending.extend(definition.get('children', []))
        for function in definition.get('functions', {}).values():
            for frame in function.get('frames', []):
                for op in frame.get('operations', []):
                    values = op.get('arguments', [])
                    if op.get('name') == 'CastSkill' and len(values) > 2 and str(values[2]).isdigit():
                        pending.append(int(values[2]))
        if len(seen) > 4096: raise ValueError('Captured closure exceeded bound')
    return sorted(seen)


def original_callbacks(ids, material, condition_tokens, operation_tokens):
    evidence = []; names = Counter(); conditions = Counter()
    for sid in ids:
        row = material.get(str(sid))
        if not row: continue
        functions = []
        for name, function in row.get('functions', {}).items():
            if not function.get('frames'): continue
            functions.append(name)
            for frame in function['frames']:
                names.update(op['name'] for op in frame.get('operations', []))
                conditions.update(c['name'] for c in frame.get('conditions', []))
        if functions: evidence.append({'skill_id': sid, 'functions': functions})
    return {
        'captured_nodes': [sid for sid in ids if str(sid) in material],
        'callback_frames_present': evidence,
        'operation_names': dict(sorted(names.items())),
        'condition_names': dict(sorted(conditions.items())),
        'operations_outside_generic_executor': sorted(set(names) - set(operation_tokens)),
        'conditions_outside_generic_executor': sorted(set(conditions) - set(condition_tokens)),
        'status': 'captured_callbacks_not_execution_proof',
        'scope_note': 'Comparison is against generic EntrySkills only. Dedicated adapters may cover a subset; remaining items need exact dispatch review.',
    }


def main():
    data = {k: json.loads((HERE / rel).read_text('utf8')) for k, rel in INPUTS.items()}
    material = data['enhancements']['definitions']
    descriptions = {r['id']: r for r in data['descriptions']['rows']}
    defs = data['decorators']['definitions']; meta = data['decorators']['server_meta']
    group_expansion = data['decorators']['groups']
    scalar_fields = {1, 4, 5, 6, 23, 30, 36}
    condition_tokens = compared_tokens('condition', 'name')
    operation_tokens = compared_tokens('operations', 'n')
    constants = entry_constants()
    generic_roots = {r['spell'] for r in data['entry_baseline']['rows']
                     if r['baseline']['classification'] == 'unsupported_career_branch' and r['spell'] != 13400001}
    sources = {name: (HERE / name).read_text('utf8').splitlines() for name in CODE if (HERE / name).exists()}
    options = [r for r in data['knack']['tables']['KnackCfgTable'] if not r['bIsKnackPoint']]
    def quality(row):
        plain = clean(row.get('szKnackTips', ''))
        cross = [r['iKnackID'] for r in options if r['eCareer'] != row['eCareer']
                 and plain and len(plain) >= 20 and clean(r.get('szKnackTips', '')) == plain]
        lead = re.match(r'^(七杀|武曲|破军)[：:]', plain)
        return {'identical_text_in_other_career_options': cross,
                'leading_form_label_mismatch': bool(lead and lead[1] != row['szKnackUIName']),
                'review_only': True}
    career_rows = []; all_option_bindings = Counter(); exact_desc = 0
    for career in data['principal']['careers']:
        cid = career['career_id']; runtime = data['runtime']['profiles'][str(cid)]
        index = {r['id']: r for r in runtime['resources']['rows']}; skills = []
        own_options = [r for r in options if r['eCareer'] == cid]
        for principal in career['principal_skills']:
            sid = principal['skill_id']; desc = descriptions.get(sid); exact_desc += desc is not None
            ids = closure(sid, index, material)
            groups = {str(index[s]['group_at8']) for s in ids if s in index}
            groups.add(str(principal.get('definition', {}).get('group_at8', sid)))
            direct_group = str(principal.get('definition', {}).get('group_at8', sid))
            bound = []
            for row in own_options:
                gid = row['iSkillDecoID']; m = meta[str(gid)]; targets = set(m['target_skill_groups'])
                matches = groups & targets
                if not matches: continue
                all_option_bindings[row['iKnackID']] += 1
                physical = group_expansion[str(gid)]
                fields = []
                for did in physical:
                    d = defs[str(did)]
                    fields.append({'physical_id': did, 'scope': d['scope'], 'type': d['type'],
                                   'field_ids': d['fields'], 'field_names': d.get('field_names', []),
                                   'numeric_prefix': d['numeric_prefix'],
                                   'supported_scalar_field_ids': sorted(set(d['fields']) & scalar_fields) if d['scope'] == 0 and d['type'] in (0, 1, 2) else [],
                                   'other_field_ids': sorted(set(d['fields']) - scalar_fields) if d['scope'] == 0 and d['type'] in (0, 1, 2) else list(d['fields'])})
                bound.append({
                    'knack_id': row['iKnackID'], 'name': row['szKnackName'], 'form': row['szKnackUIName'],
                    'unlock_level': row['iUnlockPosActorLevel'], 'description_original': row.get('szKnackTips', ''),
                    'text_contract': text_contract(row.get('szKnackTips', '')),
                    'description_quality_review': quality(row),
                    'decorator_group_id': gid, 'physical_decorator_ids': physical,
                    'binding': 'exact_root_group' if direct_group in matches else 'exact_captured_closure_group',
                    'matched_original_skill_groups': sorted(matches), 'all_original_target_groups': sorted(targets),
                    'original_fields': fields,
                    'precast_callback_present': bool(m.get('has_precast')),
                    'logic_callback_present': bool(m.get('has_logic')),
                    'cooldown_fields_present': bool(m.get('has_cd_fields')),
                    'behavior_override': m.get('behavior_override'),
                    'coverage_status': 'original_decorator_bound_effect_contract_not_verified',
                    'numeric_adapter_limits': 'Selected scalar fields have a generic adapter; field23 remains unapplied, remaining callbacks/fields require dedicated verification. Arithmetic and root-to-child projection are declared offline policies.',
                })
            base = text_contract(desc.get('detailed') or desc.get('tips') or '' if desc else '')
            callbacks = original_callbacks(ids, material, condition_tokens, operation_tokens)
            hints = []
            if 'recast_or_followup' in base['review_questions']: hints.append('Verify the second accepted press is permitted during the active phase and does not repeat entry cost/cooldown.')
            if 'shield_defense_counter' in base['review_questions']: hints.append('Verify incoming-damage settlement; a Buff icon or cast animation does not establish shield/mitigation/counter mechanics.')
            if 'control' in base['review_questions']: hints.append('Verify server target control state, duration, boss immunity and movement/attack suppression; visual1004 alone is not full control proof.')
            if 'resource_cost_or_return' in base['review_questions']: hints.append('Verify original pool, exactly-once cost/return, cap and failed-save rollback; distinguish approved offline values from original operands.')
            if base['placeholder_or_empty']: hints.append('The retained text is missing/placeholder; no behavior may be inferred from this description.')
            if callbacks['operations_outside_generic_executor'] or callbacks['conditions_outside_generic_executor']:
                hints.append('Trace exact dedicated adapters for original operations/conditions not handled by the generic interpreter.')
            skills.append({
                'root_skill_id': sid, 'name': principal['name'], 'symbol': principal['symbol'],
                'passive_symbol': principal.get('passive_symbol', False),
                'is_runtime_learned_root': sid in runtime['skills'],
                'description_original': desc.get('tips') if desc else None,
                'description_source': INPUTS['descriptions'] + '#rows[id=' + str(sid) + ']',
                'text_contract': base,
                'original_definition': {k: principal.get('definition', {}).get(k) for k in ('id', 'group_at8', 'behaviorID', 'costMP', 'cdCheckType', 'cdLength', 'selection')},
                'captured_closure_ids': ids, 'original_callback_material': callbacks,
                'current_code_mentions': source_mentions(sid, sources),
                'observed_generic_dispatch': {
                    'declared_generic_entry': sid in generic_roots,
                    'fixed_base_child': constants['BASE'].get(sid) if sid in generic_roots else None,
                    'declared_family_membership': [name for name in ('COMBOS', 'CHANNELS', 'SUPPORT', 'CONTROL') if sid in constants[name]],
                    'limitation': 'Exact source constants/loader scope only, not proof of successful dispatch or complete description effects. Fixed BASE selects the same child unless a separate original-rule adapter intervenes.',
                },
                'code_mention_limit': 'Integer-reference locations only; not exhaustive dispatch or implementation evidence.',
                'knack_forms': bound,
                'coverage_status': 'description_contract_not_yet_verified_end_to_end',
                'next_checks': hints,
            })
        all_options = []
        for row in own_options:
            gid = row['iSkillDecoID']; m = meta[str(gid)]
            all_options.append({'knack_id': row['iKnackID'], 'name': row['szKnackName'], 'form': row['szKnackUIName'],
                                'description_original': row.get('szKnackTips', ''),
                                'text_contract': text_contract(row.get('szKnackTips', '')),
                                'description_quality_review': quality(row),
                                'decorator_group_id': gid, 'physical_decorator_ids': group_expansion[str(gid)],
                                'target_skill_groups': m['target_skill_groups'],
                                'root_binding_count': all_option_bindings[row['iKnackID']],
                                'root_binding_status': 'captured_root_closure' if all_option_bindings[row['iKnackID']] else 'unresolved_captured_closure_does_not_reach_target',
                                'coverage_status': 'effect_contract_not_verified'})
        career_rows.append({'career_id': cid, 'name': career['display_name'], 'enum': career['enum'],
                            'principal_skill_count': len(skills), 'knack_option_count': len(own_options),
                            'skills': skills, 'all_knack_options': all_options})
    unbound = [r for r in options if not all_option_bindings[r['iKnackID']]]
    contract_counts = Counter(tag for c in career_rows for s in c['skills'] for tag in s['text_contract']['review_questions'])
    result = {
        'schema': 'career-description-effect-contract-inventory-v1',
        'scope': 'Read-only offline inventory of retained14-career principal roots and252 selectable Knack forms.',
        'no_live_operations': True, 'real_store_writes': False,
        'sources': {rel: {'sha256': hashlib.sha256((HERE / rel).read_bytes()).hexdigest()} for rel in [*INPUTS.values(), *sources]},
        'summary': {'careers': len(career_rows), 'principal_roots': sum(c['principal_skill_count'] for c in career_rows),
                    'exact_id_descriptions': exact_desc, 'knack_options': len(options),
                    'bound_knack_options': len(all_option_bindings), 'unbound_knack_options': len(unbound),
                    'placeholder_knack_options': sum(text_contract(r.get('szKnackTips', ''))['placeholder_or_empty'] for r in options),
                    'root_contract_tags': dict(contract_counts), 'end_to_end_contracts_verified_by_this_inventory': 0},
        'generic_executor_static_scope': {'condition_tokens': condition_tokens, 'operation_tokens': operation_tokens,
                                         'scalar_fields': sorted(scalar_fields), 'unapplied_scalar_fields': [23]},
        'interpretation_rules': [
            'Exact original text is evidence of intended behavior, not proof that the local server implements it.',
            'Exact decorator target-group membership binds variants; names and numeric ID families are never used to infer ownership.',
            'Current code mentions and retained callbacks identify audit entry points only.',
            'Generic interpreter AddBuff currently establishes a timed ledger/native notification, not arbitrary original Buff callback execution.',
            'Uncaptured child/callback/timing/formula or placeholder text remains unknown; no invented shield amount, immunity, probability or duration is reported as original.',
            'Existing offline policies stay identified separately and require user acceptance where original evidence is absent.',
        ],
        'careers': career_rows,
        'unbound_knack_options': [{'knack_id': r['iKnackID'], 'career': r['eCareer'], 'name': r['szKnackName'],
                                  'decorator_group_id': r['iSkillDecoID'], 'description_original': r.get('szKnackTips', ''),
                                  'target_groups': meta[str(r['iSkillDecoID'])]['target_skill_groups']} for r in unbound],
        'priority': [
            {'rank': 1, 'root': 17103001, 'reason': 'Human-reproduced Bat/Night gold-cicada second-use/shield contract failure; requires authoritative recast and incoming-damage path.'},
            {'rank': 2, 'contract': 'recast_or_followup', 'reason': 'Shared entry cooldown and BASE fixed-child dispatch may reject description-defined followups; audit owned state and exactly-once charges first.'},
            {'rank': 3, 'contract': 'shield_defense_counter', 'reason': 'Buff presentation without damage-owner integration can make every defensive tooltip ineffective.'},
            {'rank': 4, 'contract': 'selected_knack_callbacks', 'reason': '252 original groups have scalar/callback metadata; generic selected scalar support is not full seven-kill/martial/break-army behavior.'},
            {'rank': 5, 'contract': 'control_and_resource_conditions', 'reason': 'Bind actual hit results, ownership, boss controls, restoration and failed-save boundaries to each contract.'},
        ],
    }
    OUT.mkdir(exist_ok=True)
    path = OUT / 'career_contract_inventory.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(result['summary'], ensure_ascii=False))
    print('Unbound variants retained with original text:', len(result['unbound_knack_options']))
    return result


if __name__ == '__main__': main()
