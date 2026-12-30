"""序章原根动作与延迟姿态：同一Entry轮询，保留原Buff和临时权限。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json

ROOT=20201402
CHILD=20201403
STOP=20201405
SOURCE=Path(__file__).resolve().parent/'static/mall/fashion_resources/prologue_original_server_closure_20261112.json'
SHA='c776a3ba0e4eea9d318dee9f612a9cccf70ceaea61522ed2add58a479aade49a'
BEHAVIORS=SOURCE.with_name('prologue_original_behavior_facts_20261112.json')
BEHAVIOR_SHA='da6372d85091d34a441e65e5d5891ab0fbf632ae1ad2044f3e22799031c8a030'
POLICY='LOCAL original gender CastSkill literals as milliseconds after root DEFAULT;single sequential Entry scheduler'


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books,buff_material
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA:raise ValueError('Original prologue source changed')
    if hashlib.sha256(BEHAVIORS.read_bytes()).hexdigest()!=BEHAVIOR_SHA:raise ValueError('Original prologue behavior inventory changed')
    data=json.loads(raw);actual=books()
    if actual['books'][2020118]!=data['book']:raise ValueError('Original prologue learning changed')
    for sid,row in data['skills'].items():
        if actual['rows'][int(sid)]!=row:raise ValueError('Original prologue skill changed')
    for bid,row in data['buffs'].items():
        if buff_material()[int(bid)]!=row:raise ValueError('Original prologue Buff changed')
    return data


def supported(row):
    if row['id']!=ROOT:return False
    source=material()['skills'][str(ROOT)]
    return all(row[k]==source[k]for k in('functions','selection','words','behaviorID','costMP','cdLength'))


def cast_supported(row,name,values):
    return(supported(row)and name=='LogicFunc'and len(values)==5
        and values[:3]==['EventSource','EventTarget',str(CHILD)]
        and values[3]in('18140','19320')and values[4]=='0')


def context_now(spell,context):
    if spell!=ROOT:return context
    battle=context.get('native_status',{}).get('battle',{})
    if battle.get('known')is not True:raise ValueError('original_prologue_native_battle_unavailable')
    return dict(context,battle=battle['value'])


def sequence(plan,casts):
    if(len(casts)!=1 or casts[0][0]!=CHILD or casts[0][1]not in(18140,19320)
       or [s['skill']for s in plan['stages']]!=[ROOT,CHILD]
       or any(s['delay']for s in plan['stages'])):
        raise ValueError('Original prologue sequential cast binding changed')
    plan['stages'][0]['hold']=casts[0][1]/1000
    plan['prologue_cast_delay_ms']=casts[0][1]
    plan['prologue_cast_delay_policy']=POLICY


def validate_commit(controller,plan,context):
    if 'prologue_cast_delay_ms'not in plan:return
    controller.check(controller.row(ROOT),controller.fresh_state(context['scope']),context_now(ROOT,context))
