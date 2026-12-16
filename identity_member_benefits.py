"""会员身份倍率与离线现金镖规则；原奖励配置、已确认10%升级概率。"""
from functools import lru_cache
from pathlib import Path
import copy,re,xml.etree.ElementTree as ET

MULTIPLES=(1,2,3,4,5,10)
# 原33E2664写入普通押镖模块0；原1/4发送路径还使用跨服镖车表，不能视为缉拿/现金镖枚举。
# 2C3877D读取槽3用于玩法302“挖宝”；234AE10的SET_WABAO_MULTIPLY写入同槽。
ESCORT,TREASURE=0,3
CASH_UPGRADE_PERCENT=10
CASH_SOURCE=Path(__file__).resolve().parent/'static/identity/resource_tables/Anonymous.DartDeliveryCashDartUpgradeTable_431978007.xml'

def initial():return dict(multipliers=[1]*5,cash_coupons=0)

def validate(value):
    if type(value)is not dict or set(value)!={'multipliers','cash_coupons'}:raise ValueError('会员身份权益存档字段不符')
    if type(value['multipliers'])is not list or len(value['multipliers'])!=5 or any(type(n)is not int or n not in MULTIPLES for n in value['multipliers']):raise ValueError('会员身份倍率存档不符')
    if type(value['cash_coupons'])is not int or not 0<=value['cash_coupons']<2**63:raise ValueError('本地现金镖券余额不符')
    return copy.deepcopy(value)

def state(identity):
    return validate(identity['activities'].get('member_benefits',initial()))

def grade(config,experience):return sum(experience>=v for v in config['level_exp'])

def maximum(config,experience):
    level=grade(config,experience)
    return config['level_max_multiple'][level-1]if level else 1

def remember(identity,module,multiple):
    progress=state(identity);progress['multipliers'][module]=multiple
    identity['activities']['member_benefits']=progress

def validate_multiple(config,experience,multiple):
    if type(multiple)is not int or multiple not in MULTIPLES or multiple>maximum(config,experience):raise ValueError('会员等级未达到所选身份倍率')
    return multiple

def select(config,experience,module,multiple):
    if type(module)is not int or not 0<=module<5:raise ValueError('会员身份玩法编号不符')
    return validate_multiple(config,experience,multiple)

@lru_cache(maxsize=1)
def cash_configuration():
    text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',CASH_SOURCE.read_text('utf8'))
    rows=[e.attrib for e in ET.fromstring(text).iter('m_Items')if e.attrib.get('upgrade_id')=='1']
    if len(rows)!=1:raise ValueError('原现金镖升级配置缺失或重复')
    row=rows[0]
    return dict(upgrade_id=int(row['upgrade_id']),coupons=int(row['cash_coupon_count']),
        upgrade_item=int(row['cash_upgrade_item_id']),upgrade_item_count=int(row['cash_upgrade_item_count']),
        head_behavior=int(row['cash_dart_head_behavior_id']),original_expired_time=row['expired_time'],
        probability_percent=CASH_UPGRADE_PERCENT,policy='offline-membership-cash-dart-10pct-v1')

def cash_upgrade(level,rng):
    return level>0 and rng.randrange(100)<CASH_UPGRADE_PERCENT
