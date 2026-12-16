"""原随机时装姿态；在事务提交时更新独立随机源。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json,random

ROOT=20201409
STOP=20201410
BUFFS=frozenset(range(401655,401661))
ANIMAL_STOPS={
    20201380:(20201372,frozenset((401584,401585,401586))),
    20201381:(20201373,frozenset((401587,401588,401589))),
}
ANIMAL_BUFF_ROOTS={buff:root for root,buffs in ANIMAL_STOPS.values() for buff in buffs}
MENG_ROOTS={20201411:20201415,20201412:20201422}
MENG_MIDDLES=frozenset((*range(20201415,20201420),20201421,*range(20201422,20201428)))
RANDOM_ROOTS=frozenset((ROOT,20201372,20201373,20201555,20201621,*MENG_ROOTS,*MENG_MIDDLES))
_ACTION_GRAPHS={
    20201372:'dbb61c4f63ee7546c95ff2cb3b8ea89ecd8103dfc1e5ab72808b96e508123532',
    20201373:'e52e30095afa26a208870d99c7dc7cd1125c14fd233e9d4d0ff406f791b5eed9',
    20201380:'3c9d748f103b8eee187afd0b20ba0283430dbfd43731cebccaa388984ff24eeb',
    20201381:'bd1cb4c25313506da8ba0d58583c65e2e35853cfbe6432b49572ae84de775f83',
    20201411:'8b2cbf470d0c26fb53f5366c3b0c1db310340d6a6936f6efd416e4127364374b',
    20201412:'2da1097a4b0c1fe52137a8ce6689e91e97048ce699547190b69c95c70b9a6a3a',
    20201415:'67b4b0e04b2e698f6c818937293f130534d30cfe113cf24494f79bbb03084094',
    20201416:'86c361eb5762c732dfae6f280969ac94088c3a5c92c7e7b9f08b600c750f0570',
    20201417:'e5be7bcfe070778760a57debbf5781dbbf9c1a989f14d00cd9e9e70aa58afef2',
    20201418:'7f9fef4d9614a422ee8811ee2f339a0d10e6ef3cdc48abea2f4c38ae67cc515f',
    20201419:'43169e9a7100670d2b0397b77da0b0a68657085b1803af8e340e14faca314a95',
    20201421:'31fdbbf5bbf634c6d2485ba16175c1b9c2cef23cb6f48b0065e13bb165b2fafb',
    20201422:'7695df5cf7a8c24f026cd51d0b7db841f82901138fcd4adcaf28fabaa983dbaa',
    20201423:'3b3da121d451ae76d859dc8c9e60f099851f26450ca3ef3578ce9611e4bffeeb',
    20201424:'56b45200cfe8fa26d56cc071479d5ccdd2afc46ea0d8131dcfcdbfadf62a13ea',
    20201425:'4630fb76fbc5efc71ddae9208bcbc860e1befbe50f1a0d639532b84e34aae665',
    20201426:'ea490d0dadb4fd66b282924aa8836453954b7c1d0a2f572d335b2a3db7ba7189',
    20201427:'0cd694e467c3dc5ec300323da636b8f96ee3b504cc254511970c8e6b2c7ad612',
    20201555:'b76ce95626d5f1b2bbde12b86a97da7a6e249473db386a2685ddc295639fe223',
    20201621:'f108ea44308dfba7159b0747f982b8b0e5ac9bce6a17c416c53e9aaa1e2c98b7',
}
POLICY='LOCAL one inclusive integer0..N;inclusive ranges in source order;peach group last application replaces earlier'
SOURCE=Path(__file__).resolve().parent/'static/mall/fashion_resources/random_cosmetic_native_facts_20261112.json'
SHA='4fb0d86d733cef2e1b0b2caadd7b7d3a0d6cf09f37ca79c5df9539590ccb85c1'


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books,buff_material
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA:raise ValueError('Original peach closure source changed')
    data=json.loads(raw);row=books()['rows'][ROOT]
    if(row['functions']!=data['raw_skills'][str(ROOT)]['functions']or row['selection']['method']!=5
       or row['selection']['identity']!=4 or row['behaviorID']!=0 or row['costMP']!=0 or row['cdLength']!=1000):
        raise ValueError('Original peach root changed')
    for bid in BUFFS:
        current=buff_material()[bid];original=data['raw_buffs'][str(bid)]
        if(current['functions']!=original['functions']or current['group']!=401655 or current['param']!=0
           or current['behavior']!=bid or 115 not in current['all_categories']):raise ValueError('Original peach Buff changed')
    return data


def _matches_action_graph(row):
    graph=json.dumps(row['functions'],sort_keys=True,separators=(',',':')).encode()
    return hashlib.sha256(graph).hexdigest()==_ACTION_GRAPHS[row['id']]


def supported(row):
    if row['id']==ROOT:return row['functions']==material()['raw_skills'][str(ROOT)]['functions']
    return row['id'] in RANDOM_ROOTS and _matches_action_graph(row)


def animal_stop(row,bindings):
    source=ANIMAL_STOPS.get(row['id'])
    return source is not None and bindings[row['id']]<=source[1] and _matches_action_graph(row)


def context_now(context):
    battle=context.get('native_status',{}).get('battle',{})
    if battle.get('known')is not True:raise ValueError('original_cosmetic_random_native_battle_unavailable')
    return dict(context,battle=battle['value'])


def prepare(controller,spell,context):
    if spell not in RANDOM_ROOTS:return context,None
    row=controller.row(spell)
    if not row.get('literal_random_source')or not supported(row):raise ValueError('Original cosmetic random graph unavailable')
    if spell not in MENG_MIDDLES:context=context_now(context)
    draw_row=controller.row(MENG_ROOTS[spell]) if spell in MENG_ROOTS else row
    maximum=int(draw_row['functions']['LogicFunc']['frames'][0]['conditions'][0]['arguments'][0]['value'])
    before=controller.cosmetic_rng.getstate();trial=random.Random(0);trial.setstate(before)
    value=trial.randint(0,maximum)
    return dict(context,cosmetic_random=dict(skill=spell,value=value,maximum=maximum)),(before,trial.getstate())


def meng_logic(controller,row,state,context,packets):
    from literal_skill_books import outgoing

    own=dict(context,target=controller.actor,literal_logic_casts=[])
    _,costs=controller.operations(row,'LogicFunc',state,own,packets)
    # 换家族时原两条条件会选中同一中间技能，离线执行一次。
    (middle, _),=dict.fromkeys(own['literal_logic_casts'])
    dispatch=controller.row(middle)
    own.update(literal_book_root=middle,literal_logic_casts=[],
               cosmetic_random=dict(context['cosmetic_random'],skill=middle))
    casts,extra=controller.operations(dispatch,'LogicFunc',state,own,packets)
    outgoing(controller,dispatch,state,own,packets,state)
    context['literal_logic_casts']=own['literal_logic_casts']
    return casts,costs|extra


def condition(name,values,context):
    draw=context.get('cosmetic_random')
    if draw is None or draw['skill']!=context['literal_book_root']:raise ValueError('Original cosmetic random invocation unavailable')
    if name=='RandomResultGen':
        if values!=[str(draw['maximum'])]:raise ValueError('Original cosmetic random bound changed')
        return True
    low,high=map(int,values)
    return low<=draw['value']<=high


def replace(controller,state,target,buff,packets):
    # LOCAL只作用于这个原家族，不改变其他同组Buff的叠加行为。
    if target!=controller.actor or buff not in BUFFS:raise ValueError('Peach random target outside fixed closure')
    from native_buff_protocol import build_buff_remove
    active=state.get('buffs',{}).get(str(target),{})
    for key,old in list(active.items()):
        if(old['id']!=buff and old['id']in BUFFS and old.get('literal_book_anchor')==ROOT):
            if old['native']:packets.append(build_buff_remove(target,old['id'],old['serial']))
            del active[key]


def validate_commit(controller,proposal,context):
    if 'cosmetic_random_state'not in proposal:return
    if controller.cosmetic_rng.getstate()!=proposal['cosmetic_random_state'][0]:raise ValueError('Cosmetic random state changed before commit')
    spell=proposal['spell']
    if spell in RANDOM_ROOTS and spell not in MENG_MIDDLES:
        controller.check(controller.row(spell),controller.fresh_state(context['scope']),context_now(context))


def installed(controller,plan):
    if 'cosmetic_random_state'not in plan:return
    controller.cosmetic_rng.setstate(plan['cosmetic_random_state'][1])
    if plan['spell']==ROOT:
        controller.emit('peach_random_accepted',spell=ROOT,flow=plan['flow'],value=plan['cosmetic_random_value'],policy=POLICY)
