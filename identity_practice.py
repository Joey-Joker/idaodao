"""Original independent practice levels/resources and safe empty initialization.

No cultivation-exp/identity-exp/cookbook proficiency aliasing. Resource ratios
can be inspected, but original server rewards/daily cap are not fabricated.
"""
from pathlib import Path
from functools import lru_cache
from decimal import Decimal
from copy import deepcopy
import xml.etree.ElementTree as ET
import re
import identity_practice_protocol as protocol

PLAY_ENUM={'WABAO':0,'LIANHUA':1,'YABIAO':2,'ANSHA_PVP':3,'ANSHA_PVE':4,
           'SHOULIE':5,'JINA':6,'DIAOYU':7,'YAJI':8,'COOK':9,'XING_SHANG':10,'XIA_SHANG':11}
COOK=9


def _rows(name,tag):
    root=Path(__file__).resolve().parent/'static/identity/resource_tables'
    files=list(root.glob('Data.Table.Practice.'+name+'_*'))
    if len(files)!=1:raise ValueError('original practice resource missing/ambiguous')
    text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',files[0].read_text(encoding='utf8'))
    tree=ET.fromstring(text)
    return [dict(e.attrib) for e in tree.iter(tag) if 'IsStaticArray' not in e.attrib]


@lru_cache(maxsize=1)
def resources():
    levels={};plays={}
    for row in _rows('PracticeLevelTable','mPracticeLevelRes'):
        typ=PLAY_ENUM[row['enumPlayType'].removeprefix('RES_PRACTICE_PLAY_TYPE_')]
        key=(typ,int(row['nPracticeLevel']))
        if key in levels:raise ValueError('duplicate original practice level')
        levels[key]=row
    for row in _rows('PracticePlayTable','mPracticePlayRes'):
        typ=PLAY_ENUM[row['enumPlayType'].removeprefix('RES_PRACTICE_PLAY_TYPE_')];plays[typ]=row
    common=_rows('PracticeCommTable','mPracticeCommRes')
    if len(common)!=1:raise ValueError('original practice common record')
    return {'levels':levels,'plays':plays,'common':common[0]}


def initial_practice(now=0):
    """All original type slots at level1/value0, matching native zero->one getter.

    This conveys an empty independent progression state; it grants no identity,
    recipe, reward, profession talent, title or higher-level material access.
    """
    if type(now) is not int or not 0<=now<2**31:raise ValueError('practice timestamp')
    return {'rows':[{'practice_value':0,'practice_level':1,'daily_basic':0,'daily_total':0,'last_update':now} for _ in range(12)]}


def validate_practice(state):
    if state=={}:return
    try:
        if protocol.decode_snapshot(protocol.initial(state['rows']))!=state:raise ValueError('noncanonical practice state')
        for row in state['rows']:
            if any(v<0 for v in row.values()) or row['practice_level']<1:raise ValueError('practice nonnegative/level bounds')
    except (KeyError,TypeError) as error:raise ValueError('practice state shape') from error


def level_resource(play_type,level):
    try:return resources()['levels'][(play_type,level)]
    except KeyError:raise ValueError('original practice level/alias not established') from None


def lilian_preview(play_type,level,vitality_spent):
    """Original base+add ratio preview. Applying it is explicit local policy.

    C3C.exp is the identity talent currency. 7A47.practice_value and cookbook
    7DCD are distinct progress counters. No daily cap is asserted by this
    preview; ICT_IDENTITY_ATTR_EXP_DAILY_MAX linkage remains unproven.
    """
    if type(vitality_spent) is not int or vitality_spent<0:raise ValueError('actual vitality spend')
    row=level_resource(play_type,level);common=resources()['common']
    base=Decimal(common['fHuoliToLilianRatio']);bonus=Decimal(row['fHuoliToLilianAddRatio'])
    if not base.is_finite() or not bonus.is_finite() or min(base,bonus)<0:raise ValueError('practice ratio')
    return {'base_ratio':str(base),'level_add_ratio':str(bonus),
            'base_identity_exp':int(vitality_spent*base),
            'bonus_identity_exp':int(vitality_spent*bonus),
            'total_identity_exp':int(vitality_spent*(base+bonus)),
            'domain':'C3C identity talent-exp preview, distinct from practice/cookbook counters',
            'policy_required':'Applying reward/daily cap requires explicit local transaction policy; original server linkage not recovered'}


def quote_play(practice,core,playType,vitalityCost,now,gongli):
    """Atomic local practice/reward reconstruction, no actual vitality spending.

    Parent commits vitality/item consumption and both returned states together.
    Policy: actual spend times original PracticePlay ratio; cumulative level
    thresholds and next-level Gongli; original current-level6+bonus identity
    exp ratio; only original C3C max_exp cap. UTC+8 civil day accounting is
    explicitly local. Unproven identity ATTR_EXP100000 cap is not imposed.
    """
    import identity_core,identity_protocol
    if type(playType) is not int or not 0<=playType<12:raise ValueError('practice play type')
    if type(vitalityCost) is not int or not 0<vitalityCost<2**31:raise ValueError('positive actual vitality cost required')
    if type(now) is not int or not 0<=now<2**31 or type(gongli) is not int or gongli<0:raise ValueError('practice time/gongli')
    if not core:raise ValueError('initialize original identity core/max_exp before practice reward')
    practice_after=deepcopy(practice or initial_practice(now));core_after=deepcopy(core)
    validate_practice(practice_after);identity_core.validate_core(core_after)
    try:action=resources()['plays'][playType]
    except KeyError:raise ValueError('original practice play action missing') from None
    unit_cost=int(action['nHuoliCost']);unit_gain=int(action['nPracticeInc'])
    if unit_cost<=0 or unit_gain<0:raise ValueError('zero-cost practice ratio not established')
    row=practice_after['rows'][playType];old_level=row['practice_level'];old_value=row['practice_value']
    original_level=level_resource(playType,old_level)
    practice_gain=unit_gain*vitalityCost//unit_cost
    value=old_value+practice_gain
    if value>=2**31:raise ValueError('practice value native overflow')
    level=old_level
    while True:
        threshold=int(level_resource(playType,level)['nPracticeLevelMax'])
        next_row=resources()['levels'].get((playType,level+1))
        if next_row is None or value<threshold or gongli<int(next_row.get('nGonliNeed',0)):break
        level+=1
    # Daily practice counters have a separate, unproved original reward source.
    # Keep them unchanged; only this activity's value/level/timestamp changes.
    row.update(practice_value=value,practice_level=level,last_update=now)
    preview=lilian_preview(playType,old_level,vitalityCost)
    exp=core_after['talent_exp'];raw_reward=preview['total_identity_exp']
    earned=max(0,min(raw_reward,exp['max_exp']-exp['exp']))
    old_day=(exp['last_daily_exp_time']+28800)//86400;today=(now+28800)//86400
    if old_day!=today:exp['daily_exp_get']=0
    exp['exp']+=earned;exp['daily_exp_get']+=earned;exp['last_daily_exp_time']=now
    if exp['daily_exp_get']>=2**31:raise ValueError('identity daily tracking native overflow')
    validate_practice(practice_after);identity_core.validate_core(core_after)
    return {'policy':'offline-original-practice-spend-ratio-cumulative-gongli-exp-utc8-v1',
        'practice_after':practice_after,'core_after':core_after,'earned_exp':earned,
        'packets':[protocol.update(playType,row,practice_gain),identity_protocol.initial(**core_after)],
        'metadata':{'play_type':playType,'vitality_cost':vitalityCost,'practice_gain':practice_gain,
            'old_level':old_level,'new_level':level,'original_practice_unit_cost':unit_cost,
            'original_practice_unit_gain':unit_gain,'current_level_ratio':preview,
            'raw_identity_exp':raw_reward,'storage_cap':exp['max_exp'],'storage_cap_lost':raw_reward-earned,
            'identity_daily_tracking_day_utc8':today,'identity_daily_reset':old_day!=today,
            'practice_daily_counters':'preserved; distinct unproved original source',
            'unproven_attr_daily_cap_applied':False,'money_reward':0}}
