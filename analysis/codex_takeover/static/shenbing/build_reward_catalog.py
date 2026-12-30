"""Compile exact passive CommonReward snapshots; do not guess missing rewards."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_shenbing_rewards import SCHEMA,physical_grants,RewardError


def build(source,*,resource_path=None,item_path=None):
    source=Path(source);raw=source.read_bytes()
    events=[json.loads(line) for line in raw.splitlines()]
    events=[event.get('payload',event) for event in events]
    done=[e for e in events if e.get('kind')=='shenbing_reward_done']
    errors=[e for e in events if e.get('kind')=='shenbing_reward_error']
    if len(done)!=1 or errors or done[0].get('failed') or done[0].get('errors')!=0:raise ValueError('incomplete_reward_snapshot')
    done=done[0];tables=[e for e in events if e.get('kind')=='shenbing_reward_table' and e.get('name')=='CommonRewardPttTable']
    if len(tables)!=1 or tables[0]['count']!=done['unfiltered_total']:raise ValueError('reward_table_count_mismatch')
    def rows(kind):
        found=[row for event in events if event.get('kind')==kind for row in event['rows']]
        if any(type(r.get('id')) is not int for r in found) or len(found)!=len({r['id'] for r in found}):raise ValueError('duplicate_or_invalid_row_ID')
        return {str(r['id']):r for r in found}
    rewards=rows('shenbing_reward_rows');policies=rows('shenbing_reward_item_policy_rows')
    if len(rewards)!=done['rewards'] or len(policies)!=done['policies']:raise ValueError('reward_snapshot_count_mismatch')
    resource=json.loads(Path(resource_path or ROOT/'static/shenbing/catalog.json').read_text(encoding='utf-8'))
    wanted={row['m_nRewardId'] for row in resource['tables']['ShenbingLevelPttTable'].values() if row['m_nRewardId']}
    if set(done['requested'])!=wanted or len(done['requested'])!=len(wanted):raise ValueError('wrong_requested_reward_IDs')
    if {int(k) for k in rewards}-wanted:raise ValueError('unexpected_reward_IDs')
    if set(done['missing_rewards'])!=wanted-{int(k) for k in rewards}:raise ValueError('wrong_missing_reward_IDs')
    target_items={tid for row in rewards.values() for tid in row['item_ids']}
    if set(done['missing_items'])!=target_items-{int(k) for k in policies}:raise ValueError('wrong_missing_item_IDs')
    items=json.loads(Path(item_path or ROOT/'static/mall/item_catalog.json').read_text(encoding='utf-8'))['items']
    classifications={}
    for rid in sorted(wanted):
        row=rewards.get(str(rid))
        try:
            if row is None:raise RewardError('unrecovered_common_reward')
            grants=physical_grants(row,policies,items)
            classifications[str(rid)]=dict(supported=True,grants=grants,
                item_names=[items[str(g['template_id'])].get('name') for g in grants])
        except RewardError as error:classifications[str(rid)]=dict(supported=False,reason=str(error))
    links={key:dict(shenbing_id=row['m_nShenbingId'],level=row['m_nShenbingLevel'],reward_id=row['m_nRewardId'])
        for key,row in resource['tables']['ShenbingLevelPttTable'].items() if row['m_nRewardId']}
    return dict(schema=SCHEMA,version=1,source=dict(path=str(source.resolve()),sha256=hashlib.sha256(raw).hexdigest(),table=tables[0],done=done),
                rewards=rewards,item_policies=policies,level_links=links,classifications=classifications)


if __name__=='__main__':
    result=build(sys.argv[1]);destination=Path(__file__).with_name('reward_catalog.json')
    destination.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(path=str(destination),recovered=len(result['rewards']),supported=sum(r['supported'] for r in result['classifications'].values()),
        rejected={k:r['reason'] for k,r in result['classifications'].items() if not r['supported']}),ensure_ascii=False))
