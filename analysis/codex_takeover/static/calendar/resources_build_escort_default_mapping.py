"""原SAFE路线与默认周目标20811：只读资源契约交叉核对。"""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent


def main():
    files = {'statistics': HERE / 'protocol_statistic_snapshot2.json',
             'previous_mapping': HERE / 'resources_escort_weekly_mapping.json',
             'routes': STATIC / 'identity/escort_catalog.json',
             'goals': HERE / 'resources_weekly_catalog.json',
             'publisher_xml_extract': HERE / 'resources_escort_publish_modes.json'}
    data = {k: json.loads(p.read_text('utf-8')) for k, p in files.items()}
    stats = data['statistics']['rows']
    assert data['statistics']['capture_complete'] and not data['statistics']['missing']
    equivalence = []
    for old, new, kind in ((4275, 4176, 'GROUP'), (4276, 4177, 'SAFE'), (4277, 4178, 'TEAM')):
        a, b = stats[str(old)], stats[str(new)]
        assert bytes.fromhex(a['raw_hex'])[4:] == bytes.fromhex(b['raw_hex'])[4:]
        assert a['type'] == b['type'] == 116
        assert a['words'][2] == b['words'][2] == 0
        equivalence.append(dict(existing_id=old, default_id=new, kind=kind,
                                raw_existing=a, raw_default=b, trailing_28_bytes_equal=True))
    original = {r['key']: r for r in data['previous_mapping']['routes']}
    assert len(original) == len(data['routes']['routes']) == 24
    safe, unavailable, unresolved = [], [], []
    for r in data['routes']['routes']:
        raw = r['original']
        assert original[r['key']]['original'] == raw
        eligible = not raw.get('mIdentityDaily') and bool(raw.get('mCostItem')) and int(raw.get('mCompleteRewardCargoMoney', '0')) > 0
        assert eligible == original[r['key']]['eligible_by_existing_route_guard']
        if not eligible:
            unavailable.append(r['key'])
            continue
        if raw.get('mSafeRaidDart') != '1':
            unresolved.append(r['key'])
            continue
        publish = original[r['key']]['publisher']
        assert '安全镖不可被打劫，奖励碎银' in publish['npcDefaultDialog']
        assert [int(p['Number']) for p in r['points']] == list(range(1, len(r['points']) + 1))
        assert [int(p['PathIndex']) for p in r['points']] == list(range(1, len(r['points']) + 1))
        safe.append(dict(key=r['key'], map_id=r['map_id'], npc_id=r['npc_id'], path_id=r['path_id'],
                         dart_id=r['dart_id'], original=raw, publisher=publish,
                         minimum_level=int(raw['mLevelRequest']), minimum_party=int(raw['mMinMultiEscortNum']),
                         maximum_party=int(raw['mMaxMultiEscortNum']), original_point_count=len(r['points']),
                         original_first_point=r['points'][0], original_last_point=r['points'][-1],
                         confirmed_statistics=[4276, 4177]))
    assert len(safe) == 12 and len(unresolved) == 8 and len(unavailable) == 4
    goal = data['goals']['goals']['20811']
    assert goal['IsWeeklyDefault'] and goal['iSGuhong'] == 1
    assert goal['iRelatedSttArray'] == [4176, 4177, 4178] and goal['iSttRelation'] == 1 and goal['iSttReqValue'] == 1
    result = dict(schema='original-safe-escort-default-weekly20811-v1',
                  scope='resource and existing source evidence only; no game process or user save access',
                  default_goal=goal, expression_equivalence=equivalence,
                  safe_routes=safe, unresolved_non_safe_routes=unresolved,
                  excluded_identity_daily_routes=unavailable,
                  resource_qualification='same source type116, mode0 and SAFE parameter1; same 12 exact mSafeRaidDart=1 original routes',
                  event_contract=dict(event='escort_finish', trusted_source='before.identity.activities.contracts.escort.active.route_key',
                      transition='active id matches command id; previously uncompleted id becomes completed; proposed active clears',
                      counter_delta={'4276': 1, '4177': 1},
                      number_of_completions='one successful route, independent of original quality or local multiplier/cash upgrade',
                      transaction='route completion/reward and weekly counters in same existing durable proposal and receipt'),
                  limitations=['Resource equality does not recover the original server writer; native getter evidence is supplied separately by protocol task.',
                               '4176/4178 cannot be credited for SAFE, nor inferred from current optional wire dart_type=0.',
                               'Non-safe GROUP versus TEAM assignment remains unresolved.',
                               'Source equality of other expression IDs does not itself authorize granting unassigned goals.'],
                  sources={k: dict(file=str(p.relative_to(STATIC)), sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for k, p in files.items()})
    (HERE / 'resources_escort_default_mapping.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(expression_pairs=len(equivalence), raw_trailing_bytes_checked=3*28,
                         same_original_routes=24, safe_confirmed=len(safe), non_safe_unresolved=len(unresolved), excluded=len(unavailable)), ensure_ascii=False))


if __name__ == '__main__':
    main()
