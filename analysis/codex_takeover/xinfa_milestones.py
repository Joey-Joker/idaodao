"""原普通/镇派里程碑资格与奖励，离线每次领取当前一档或一轮。"""
from copy import deepcopy
from functools import cache
import json
from pathlib import Path

import xinfa_catalog as catalog
from xinfa_tengxin import check_gates
from xinfa_tengxin_protocol import milestone_claim_response
from native_system_chat import build_system_chat

POLICY='offline-xinfa-milestone-next-stage-single-claim-v1'
NOTICE='普通衍心里程碑采用离线逐档领取：每次领取当前一档，循环档每次一轮；门槛和奖励按原表。'
TOWN_NOTICE='镇派衍心里程碑采用离线逐档领取：每次领取当前一档，循环档每次一轮；门槛和奖励按原表。'


@cache
def rules(group_id=1):
    kind={1:'ordinary',2:'town'}[group_id]
    data=json.loads((Path(__file__).parent/f'static/xinfa/{kind}_milestone_rewards_20261130.json').read_text('utf8'))
    group,=[r for r in catalog.rows('XinFa2MilestoneTable') if catalog.integer(r,'m_nMilestoneGroupID')==group_id]
    if data['schema']!=kind+'-xinfa-milestone-rewards-v1' or data['group']!=group:
        raise ValueError('衍心里程碑原配置不一致')
    stages=[]
    for sid,threshold,rid,loop in zip(*(catalog.array(group,key) for key in
            ('m_nMilestoneStageID','m_nMilestoneThreshold','m_nRewardID','m_nIsLoop')),strict=True):
        reward=data['rewards'][str(rid)]
        if any(reward[key] for key in ('m_nFriendlyValue','m_eFriendlyValueOpType','m_iFriendlyValueOpId',
                'm_nMoneyTypeArray','m_nMoneyNumArray','m_nXiuwei','m_nTitleIdArray','m_nAchvIdArray',
                'm_nForceIdArray','m_nForcePointArray','m_nTongXinExp','m_nMentorPointForAllMaster',
                'm_nScoreTypeArray','m_nScoreNumArray','m_bNeedNotify')):
            raise ValueError('衍心里程碑包含未接通奖励效果')
        grants=[dict(template_id=tid,count=count,flags=bound) for tid,count,bound in zip(
            reward['m_nItemIdArray'],reward['m_nItemNumArray'],reward['m_nItemBindArray'],strict=True)]
        stages.append(dict(id=sid,threshold=threshold,reward_id=rid,loop=bool(loop),grants=grants))
    return stages


def current_stage(row):
    """原304F940：固定档优先，循环档用累计次数减已领轮次×阈值。"""
    counts={} if row is None else {r['id']:r['progress'] for r in row['nx_pity']}
    total=0 if row is None else row['total_count']
    stages=rules(1 if row is None else row['group_id'])
    stage=next((s for s in stages if not s['loop'] and not counts.get(s['id'],0)),None)
    if stage is None:stage=next((s for s in stages if s['loop']),None)
    if stage is None:return None
    claimed=counts.get(stage['id'],0)
    return dict(stage,claimed=claimed,can_claim=total-claimed*stage['threshold']>=stage['threshold']
                if stage['loop'] else total>=stage['threshold'])


def quote(role,progress,request,now):
    check_gates(role)
    group_id=request['group_id']
    if group_id not in (1,2):raise ValueError('衍心里程碑组无效')
    row=progress.get('milestones',{}).get(str(group_id))
    if row is None:raise ValueError('尚无该组衍心里程碑次数')
    stages={s['id']:s for s in rules(group_id)}
    # 既有存档键nx_pity实际对应原iStage_progress_num/astStage_progress，保留键名。
    counts=row['nx_pity']
    if (row['group_id']!=group_id or any(type(row[k]) is not int or not 0<=row[k]<2**63
            for k in ('total_count','claimed')) or type(counts) is not list or len(counts)>len(stages)):
        raise ValueError('普通衍心里程碑计数存档无效')
    seen=set()
    for entry in counts:
        if (type(entry) is not dict or set(entry)!={'id','progress'} or type(entry['id']) is not int
                or entry['id'] not in stages or entry['id'] in seen or type(entry['progress']) is not int
                or not 0<=entry['progress']<=row['total_count']//stages[entry['id']]['threshold']
                or not stages[entry['id']]['loop'] and entry['progress']>1):
            raise ValueError('普通衍心里程碑档位存档无效')
        seen.add(entry['id'])
    if row['claimed']!=sum(r['progress'] for r in counts):raise ValueError('普通衍心累计领取次数不一致')
    selected=current_stage(row)
    if selected is None or not selected['can_claim']:raise ValueError('尚未达到当前普通衍心里程碑门槛')
    new=deepcopy(progress);updated=new['milestones'][str(group_id)]
    entry=next((r for r in updated['nx_pity'] if r['id']==selected['id']),None)
    if entry is None:updated['nx_pity'].append(dict(id=selected['id'],progress=1))
    else:entry['progress']+=1
    updated['claimed']+=1
    return dict(progress=new,grants=deepcopy(selected['grants']),
        response=milestone_claim_response(group_id,1,updated['claimed'],updated),
        notifications=[build_system_chat(NOTICE if group_id==1 else TOWN_NOTICE,server_time=int(now))],
        source=dict(policy=POLICY,group_id=group_id,stage_id=selected['id'],reward_id=selected['reward_id'],
                    threshold=selected['threshold'],loop=selected['loop']))
