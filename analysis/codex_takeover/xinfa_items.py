"""Exact original ActorCollectXinFa book conditions, with atomic-plan outputs.

Caller must commit inventory consumption and progress together. This module
never consumes a physical item or evaluates arbitrary Lua.
"""
import copy,json,re
from pathlib import Path
from functools import lru_cache
from xinfa_protocol import bag_update

HERE=Path(__file__).resolve().parent/'static/xinfa'
CONDITION=re.compile(r'\s*return\s+ActorCollectXinFa\(\s*(\d+)\s*\)\s*==\s*0\s*')
@lru_cache(None)
def book_rules():
    catalog=json.loads((HERE/'catalog.json').read_text(encoding='utf-8'))['tables']
    definitions={int(r['m_nID']):r for r in catalog['XinFaTable']['rows']}
    cycles={(int(r['m_nID']),int(r['m_nCycle'])):r for r in catalog['XinFaTuPoTable']['rows']}
    result={}
    for row in json.loads((HERE/'item_rows.json').read_text(encoding='utf-8')):
        match=CONDITION.fullmatch(row['condition'])
        if not match:continue
        sid=int(match[1]);cycle=cycles.get((sid,0))
        if sid not in definitions or cycle is None:continue
        if (row['use_num']!=1 or row['other_effect'] or row['other_batch_effect'] or row['client_effect'] or row['preprocess'] or
            row['skill'] or row['quest'] or row['xinfa_drop_ctrl'] or row['reward_id'] or row['use_rewards'] or
            row['extra_type'] or row['extra_param'] or row['cost_item'] or row['cost_item_id'] or row['cost_item_counts'] or
            row['careers']!=[-1] or row['sex']!=[1,2,3]):continue
        result[row['id']]={'xinfa_id':sid,'min_level':row['min_level'],'max_level':row['max_level'],
            'hold_attr_id':int(cycle.get('m_nHoldAttrID','0')),
            'cultivation_level_caps':{k:int(cycle.get('m_n'+k,'0')) for k in ('Lidao','Qijin','Gengu','Dongcha','Shenfa','Renjin','Gongli')}}
    return result

def quote_learn_item(role,progress,template_id):
    rule=book_rules().get(template_id)
    if rule is None:raise ValueError('未核验的心法学习物品')
    if role['level']<rule['min_level'] or (rule['max_level'] and role['level']>rule['max_level']):raise ValueError('角色等级不满足心法书要求')
    new=copy.deepcopy(progress);bag=new.setdefault('bag',{})
    if any(r['id']==rule['xinfa_id'] for r in bag.values()):raise ValueError('该心法已经收藏')
    pos=next((p for p in range(100) if str(p) not in bag),None)
    if pos is None:raise ValueError('心法背包已满')
    # Definition UpgradeExp is zero; Lv1 requires cumulative threshold 10/15.
    # A fresh zero-experience book must use level0, never inconsistent level1.
    row=dict(id=rule['xinfa_id'],exp=0,level=0,cycle=0,primary=[0]*8)
    bag[str(pos)]=row
    return dict(progress=new,costs={},materials=[{'template_id':template_id,'count':1}],grants=[],skills=[],
        response=bag_update(pos,row,1),effect_ids=[rule['hold_attr_id']] if rule['hold_attr_id'] else [],
        source={'template_id':template_id,'xinfa_id':rule['xinfa_id'],'min_level':rule['min_level']})
