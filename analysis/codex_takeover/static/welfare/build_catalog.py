"""将当前原生福利配置编译为离线只读目录。"""
from pathlib import Path
import hashlib,json

HERE=Path(__file__).resolve().parent
def main():
    source=HERE/'c62a418f21b64bfc8f1b2cf24847d83c_resources.json'
    data=json.loads(source.read_bytes())
    if not data['capture_complete']or not data['read_only']or data['process_writes']:raise ValueError('Complete read-only welfare snapshot required')
    groups={str(r['iID']):{k:v for k,v in r.items()if k!='raw_hex'}for r in data['tables']['reward_groups']['rows']}
    rewards={str(r['iID']):{k:v for k,v in r.items()if k!='raw_hex'}for r in data['tables']['reward_items']['rows']}
    items=json.loads((HERE.parent/'mall/item_catalog.json').read_bytes())['items']
    for row in rewards.values():
        if len(row['iItemIdArray'])!=len(row['iItemNumArray']):raise ValueError('Reward item arrays differ')
        if any(str(t)not in items for t in row['iItemIdArray']):raise ValueError('Reward item policy missing')
    if any(str(i)not in rewards for g in groups.values()for i in g['iRewardItemIdArray']):raise ValueError('Reward reference missing')
    out=dict(schema='original-welfare-rewards-v1',source=source.name,sha256=hashlib.sha256(source.read_bytes()).hexdigest(),groups=groups,rewards=rewards)
    (HERE/'catalog.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print('groups',len(groups),'rewards',len(rewards))
if __name__=='__main__':main()
