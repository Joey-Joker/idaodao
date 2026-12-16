"""Attach the source fields needed to group unresolved items by shared mechanic."""
from collections import Counter, defaultdict
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / 'phase283_gift_route_acceptance_20261209/remaining_classification.json'
ROWS = ROOT / 'static/gifts/item_gift_rows.json'
ORIGINAL83 = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase225_specialized83_20261206/original_records83.json'
FIELDS = ('min_level', 'max_level', 'sex', 'careers', 'active_open', 'use_num',
          'condition', 'other_effect', 'other_batch_effect', 'client_effect',
          'preprocess', 'skill', 'quest', 'extra_type', 'extra_param', 'batch_max',
          'multi_select', 'choose_num', 'use_rewards', 'gift_drop_ctrl', 'reward_id',
          'cost_item', 'cost_item_id', 'cost_item_counts', 'cooldown', 'explain')

report = json.loads(REPORT.read_bytes())
rows = json.loads(ROWS.read_bytes())['items']
original = json.loads(ORIGINAL83.read_bytes())['records']
groups = defaultdict(list)
for reason, items in report['unregistered_by_reason'].items():
    for entry in items:
        source = rows[entry['id']]
        entry['original_fields'] = {key: source[key] for key in FIELDS}
        if entry['id'] in original:
            native = original[entry['id']]['row']
            entry['native_purpose_fields'] = {key: native[key] for key in
                ('nExtParamType', 'nTypeParam', 'szTypeTips', 'szExplain', 'eExtraEffectType',
                 'nExtraEffectParam', 'nUseRewardArray', 'nRewardID', 'nGiftDropCtrlID',
                 'OtherEffect', 'sSMBLuaScript', 'sSMBContentScript', 'nPackMax',
                 'nUseNum', 'nLimitLVMin', 'nLimitLVMax', 'nSpellIDArray',
                 'dwSkillEffect', 'enumAuctionType')}
        if reason == 'no_fixed_item_script':
            signature = tuple((key, json.dumps(source[key], ensure_ascii=False, sort_keys=True))
                              for key in ('active_open', 'client_effect', 'preprocess', 'skill',
                                          'quest', 'extra_type', 'extra_param', 'use_rewards'))
            groups[signature].append(entry)
REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({
    'scriptless_count': sum(map(len, groups.values())),
    'scriptless_native_types': dict(Counter(
        (entry.get('native_purpose_fields') or {}).get('nExtParamType')
        for entry in report['unregistered_by_reason'].get('no_fixed_item_script', [])).most_common()),
    'scriptless_signatures': [dict(signature=dict(signature), count=len(entries),
                                   examples=[(item['id'], item['name']) for item in entries[:5]])
                              for signature, entries in groups.items()],
}, ensure_ascii=False, indent=2))
