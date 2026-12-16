"""Build explicitly separate offline rules from audited physical candidates.

No Lua execution, no name-based reward matching, and no writes to user saves.
"""
from pathlib import Path
import hashlib,json,re,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from gift_catalog import compile_equal_choice

SOURCE=ROOT/'static/feature_resources/runtime_20261030_184920/items.jsonl'
BINDINGS=ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl'
SIDE_EFFECTS=('friendly_value','friendly_op_type','friendly_op_id','money_types','money_counts',
    'xiuwei','title_ids','achievement_ids','force_ids','force_points','score_types','score_counts','tongxin_exp','mentor_points')
DYNAMIC=('guarantee_num','guarantee_cycle','step_left','step_right','step_length','step_inc_prob',
    'expired','generic_not_put_back','limit_type','limit_level_intervals','limit_reward_ids')
EXPIRY=('expire_type','expire_duration','expire_cron_bytes','expire_type2','expire_duration2','expire_cron2_bytes')

def build_rules(rows,items,bindings,events):
    done=[e for e in events if e.get('kind')=='loaded_gift_tables_done']
    if len(done)!=1 or done[0].get('failed') or done[0]['errors'] or not done[0]['all']:
        raise ValueError('incomplete_gift_table_snapshot')
    collect=lambda kind:{r['id']:r for e in events if e.get('kind')==kind for r in e['rows']}
    controls=collect('loaded_gift_control_rows');drops=collect('loaded_gift_drop_rows');rewards=collect('loaded_gift_reward_rows')
    policies=collect('loaded_gift_item_policy_rows')
    bindings=dict(bindings)
    for tid,policy in policies.items():
        if policy['binding'] not in (0,1,2):raise ValueError('unknown_loaded_item_binding')
        bindings[tid]=policy['binding']
    def require_policy(tid):
        policy=policies.get(tid)
        if policy is None:raise ValueError('missing_item_expiration_policy')
        if any(policy[k] for k in EXPIRY):raise ValueError('special_item_expiration_not_supported')
    if (len(controls),len(drops),len(rewards))!=(done[0]['controls'],done[0]['drops'],done[0]['rewards']):
        raise ValueError('snapshot_count_mismatch')
    result={};rejected={}
    # User-approved local family designs; these are NOT claimed original pools.
    families={2220165:(30257,[2220166,2220167]),1001558:(9974,[1001554,1001555])}
    for tid,(box,children) in families.items():
        row=rows[str(tid)]
        for target in [tid,*children]:require_policy(target)
        if row['other_effect'].strip()!=f'LuaActorUseRandomBox({box})':raise ValueError('family_source_changed')
        rule=compile_equal_choice(row,[dict(template_id=child,count=1,bound=True) for child in children],items,bindings)
        rule['pool_evidence']='Explicit offline family design, not recovered RandomBox membership.'
        result[str(tid)]=rule
    for key,row in rows.items():
        match=re.fullmatch(r'\s*ItemGiftDropReward\(\s*(\d+)\s*\)\s*;?\s*',row['other_effect'])
        if not match:continue
        try:
            if any(t in row['name'] for t in ('测试','保底','不放回','天）','日）')):raise ValueError('test_or_special_duration_box')
            control=controls.get(int(match[1]))
            if not control or not control['drop_ids'] or control['put_back_refresh']:raise ValueError('missing_or_refreshing_control')
            require_policy(row['id'])
            choices=[];evidence=[]
            for did in control['drop_ids']:
                drop=drops.get(did)
                if drop is None or any(drop[k] for k in DYNAMIC):raise ValueError('dynamic_or_missing_drop')
                reward=rewards.get(drop['reward_id'])
                if reward is None or any(reward[k] for k in SIDE_EFFECTS):raise ValueError('non_physical_or_missing_reward')
                if any(len(reward[k])!=1 for k in ('item_ids','item_counts','item_bind')):raise ValueError('non_single_item_reward')
                tid=reward['item_ids'][0];count=reward['item_counts'][0];bound=reward['item_bind'][0]
                require_policy(tid)
                if bound not in (0,1):raise ValueError('unknown_reward_binding_flag')
                target=items.get(str(tid))
                if not target or target['ext_param_type'] or target['type_param'] or any(t in target['name'] for t in ('天）','日）')):
                    raise ValueError('unknown_or_extended_target')
                choices.append(dict(template_id=tid,count=count,bound=bool(bound)))
                evidence.append(dict(drop_id=did,reward_id=drop['reward_id'],original_prob=drop['prob']))
            rule=compile_equal_choice(row,choices,items,bindings)
            rule.update(pool_evidence='Complete loaded Control -> Drop -> CommonRewardPtt item membership.',
                        control_id=control['id'],original_drop_evidence=evidence)
            result[key]=rule
        except ValueError as error:rejected[key]=dict(name=row['name'],reason=str(error))
    return result,rejected

def main():
    events=[json.loads(line).get('payload',{}) for line in SOURCE.read_text(encoding='utf-8').splitlines()]
    bind_events=[json.loads(line).get('payload',{}) for line in BINDINGS.read_text(encoding='utf-8').splitlines()]
    bindings={r['id']:r['binding'] for e in bind_events if e.get('kind')=='gift_item_binding_rows' for r in e['rows']}
    rows=json.loads((HERE/'item_gift_rows.json').read_text(encoding='utf-8'))['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_text(encoding='utf-8'))['items']
    rules,rejected=build_rules(rows,items,bindings,events)
    doc=dict(schema='tianya-offline-equal-gifts',version=1,source=str(SOURCE),source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        authorization='2026-10-30: user accepted Dansha 50/50 and requested applying the same rule to similar boxes.',
        policy='One physical candidate per use, uniform with replacement. Not original server odds. Complex rewards stay unsupported.',
        rules=rules,rejected=rejected)
    doc['item_policy_evidence']='Same source snapshot: pure enumBinding+98 and both expiry type/duration/cron fields for every enabled source/reward.'
    (HERE/'offline_equal_catalog.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'rules':[(key,r['name'],len(r['random_choices'])) for key,r in rules.items()],'rejected':rejected},ensure_ascii=False))

if __name__=='__main__':main()
