"""原GET/USE枚举和时长的本地倒计时；不猜测Cron或历史获得时间。"""
from dataclasses import replace
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from hashlib import sha256
import json

from fashion_coupon_event import COUPONS, COUPON_EXPIRY

SOURCE=Path(__file__).resolve().parent/'static/mall/item_lifetimes.json'
FIXED_GIFT_SOURCE=SOURCE.with_name('fixed_gift_item_lifetimes_20261130.json')
FIXED_GIFT_SHA256='60e267f6d0da5eb2f1cf0eb52fa47ea0cd77b9807e8a83bdf81072ad10f57c29'
CURRENCY_GIFT_SOURCE=SOURCE.with_name('currency_gift_item_lifetimes_20261130.json')
CURRENCY_GIFT_SHA256='d5013405211086b6efa64104ccd99ee51f5fdd81d0d4398c5b7d9170457d747a'
REWARD_GIFT_SOURCE=SOURCE.with_name('reward_gift_item_lifetimes_20261203.json')
REWARD_GIFT_SHA256='4fdd9573775c68936c009d02a7d438a7b6f837cb36880b7aece652dabceee2c3'
BATCH_GIFT_SOURCE=SOURCE.with_name('batch_gift_item_lifetimes_20261203.json')
BATCH_GIFT_SHA256='0cde056a721177ad233ca573aac78b290b212924d58f86145034298a122d7c9d'
WARZONE_GET_SOURCE=SOURCE.with_name('warzone_get_item_lifetimes_20261203.json')
WARZONE_GET_SHA256='7322427426ee1ca85f452962099bcca233b7884e5817a0fcdb0a72ec6339732d'
CACHED_PENDING_SOURCE=SOURCE.with_name('cached_pending_relative_lifetimes31_20261206.json')
CACHED_PENDING_SHA256='37935018ba2964e7246a407af5dc7657bc19a9c625cc24fd9bf478cce43bfb6c'
FOLLOWUP_RELATIVE_SOURCE=SOURCE.with_name('original_followup_relative_lifetimes_20261206.json')
FOLLOWUP_RELATIVE_SHA256='7f082804c0c774abc51a8189ab26ac2814bdc72703aff994c685f20363dfa838'
REGISTERED_SOURCE=SOURCE.with_name('original_source_lifetimes154_20261206.json')
REGISTERED_SHA256='cade21542e204e476a81a4037ecc09925310fef252af6ba6fea2a84657073edc'
REWARD_DATE_SOURCE=SOURCE.with_name('approved_reward_date49_20261206.json')
REWARD_DATE_SHA256='f84be375b167744e84df479fbe0bd2c2a5bdccaf4a2699de19650398a40f0bb1'
# 本批天机奖励沿用已确认的DATE规则；已有实例截止时间仍由activate检查。
LOCAL_DATE_ITEMS=frozenset((2491218,2491219,2491220,2491338,2491339,2491340,
                          2491439,2491440,2491441,3000417,3000418,3000419,
                          3000631,3000632,3000633))
MAX_TIME=2**32-1

# 敬师牌，原 ItemTable 偏移 8086476。周历只控制牌的截止时间。
MENTOR_CALENDAR = {
    '40103305': dict(cron_cycle=1, cron=['0','0','0','1','00','00'],
                     lifetime=dict(expire_type=1, expire_duration=0, expire_type2=0,
                                   expire_duration2=0, expire_cron_bytes=96, expire_cron2_bytes=0))
}

@lru_cache(maxsize=1)
def approved_reward_date_lifetimes():
    raw=REWARD_DATE_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=REWARD_DATE_SHA256:
        raise ValueError('Approved DATE reward lifetime resources changed')
    return json.loads(raw)

@lru_cache(maxsize=1)
def registered_source_lifetimes():
    raw=REGISTERED_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=REGISTERED_SHA256:
        raise ValueError('Original registered source lifetimes changed')
    return json.loads(raw)

@lru_cache(maxsize=1)
def currency_gift_lifetimes():
    raw=CURRENCY_GIFT_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=CURRENCY_GIFT_SHA256:
        raise ValueError('Original currency gift lifetime resources changed')
    return json.loads(raw)['items']

def _calendars():
    from gift_inventory_rules import resources as inventory_resources
    from currency_consumer_catalog import resources as currency_consumer_resources
    return (inventory_resources()['calendar_lifetimes'] | currency_consumer_resources()['calendar_lifetimes']
            | registered_source_lifetimes()['calendar_lifetimes'] | MENTOR_CALENDAR)

@lru_cache(maxsize=1)
def rules():
    from gift_inventory_rules import date_lifetimes,timed_lifetimes
    from gift_date_fixed_rules import date_lifetimes as fixed_date_lifetimes
    from family_league_rewards import item_lifetimes as league_lifetimes
    from gift_local_control_rules import resources as local_control_resources
    from family_salary_rewards import resources as salary_resources
    from fashion_advance_catalog import resources as fashion_advance_resources
    from gift_timed_fashion_aliases import resources as gift_fashion_resources
    from head_print_item_catalog import resources as head_print_resources
    from currency_consumer_catalog import resources as currency_consumer_resources
    from title_item_catalog import resources as title_consumer_resources
    from gift_region_skills import resources as region_item_resources
    from gift_offline_activity_rules import date_lifetimes as activity_date_lifetimes
    from gift_offline_recovered_rules import date_lifetimes as recovered_date_lifetimes
    from gift_family_wine_rules import item_lifetimes as family_score_wine_lifetimes
    from gift_finite_use_rules import lifetime_rules as finite_use_lifetimes
    raw=FIXED_GIFT_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=FIXED_GIFT_SHA256:
        raise ValueError('Original fixed gift lifetime resources changed')
    reward_raw=REWARD_GIFT_SOURCE.read_bytes()
    if sha256(reward_raw).hexdigest()!=REWARD_GIFT_SHA256:
        raise ValueError('Original reward gift lifetime resources changed')
    batch_raw=BATCH_GIFT_SOURCE.read_bytes()
    if sha256(batch_raw).hexdigest()!=BATCH_GIFT_SHA256:
        raise ValueError('Original batch gift lifetime resources changed')
    warzone_raw=WARZONE_GET_SOURCE.read_bytes()
    if sha256(warzone_raw).hexdigest()!=WARZONE_GET_SHA256:
        raise ValueError('Original warzone GET lifetime resources changed')
    followup_raw=FOLLOWUP_RELATIVE_SOURCE.read_bytes()
    if sha256(followup_raw).hexdigest()!=FOLLOWUP_RELATIVE_SHA256:
        raise ValueError('Original followup relative lifetimes changed')
    cached_raw=CACHED_PENDING_SOURCE.read_bytes()
    if sha256(cached_raw).hexdigest()!=CACHED_PENDING_SHA256:
        raise ValueError('Original cached pending relative lifetimes changed')
    calendar_rows={key:entry['lifetime'] for key,entry in _calendars().items()}
    return (date_lifetimes() | timed_lifetimes() | calendar_rows | fixed_date_lifetimes() | json.loads(warzone_raw)['items'] | json.loads(SOURCE.read_bytes())['items'] | salary_resources()['silver_lifetimes']
            | fashion_advance_resources()[2] | league_lifetimes() | json.loads(raw)['items'] | currency_gift_lifetimes() | json.loads(reward_raw)['items'] | json.loads(batch_raw)['items'] | gift_fashion_resources()[1] | head_print_resources()['lifetimes'] | currency_consumer_resources()['lifetimes'] | title_consumer_resources()['lifetimes'] | local_control_resources()['lifetimes'] | json.loads(cached_raw)['items'] | json.loads(followup_raw)['items'] | region_item_resources()['lifetimes'] | registered_source_lifetimes()['items'] | approved_reward_date_lifetimes()['items'] | activity_date_lifetimes() | recovered_date_lifetimes() | family_score_wine_lifetimes() | finite_use_lifetimes())

def epoch_seconds(now):
    if type(now)not in(int,float) or not 0<=now<=MAX_TIME:
        raise ValueError('Invalid item lifetime wall clock')
    return int(now)

def initial_fields(template_id,now):
    if template_id in COUPONS:
        return COUPON_EXPIRY,0
    from gift_daily_rules import PERMANENT_VITALITY_ITEMS
    if template_id in PERMANENT_VITALITY_ITEMS:return 0,0
    if template_id in (1083006,1083010,3330300):
        from weekly_calendar_state import week_start
        # 丹樨葡萄酿和行侠券在获得后的下下周一零点到期（北京时间）。
        return epoch_seconds(week_start(epoch_seconds(now)) + 14 * 86400), 0
    if template_id == 1001407:
        from weekly_calendar_state import week_start
        sunday = week_start(now) + 6 * 86400
        return epoch_seconds(sunday if now < sunday else sunday + 7 * 86400), 0
    if template_id == 88143:
        from weekly_calendar_state import LOCAL_TIME
        local = datetime.fromtimestamp(epoch_seconds(now), LOCAL_TIME)
        reset = local.replace(hour=0, minute=1, second=0, microsecond=0)
        if local >= reset:
            reset += timedelta(days=1)
        return epoch_seconds(reset.timestamp()), 0
    row=rules().get(str(template_id))
    if row is None:return 0,0
    from currency_consumer_catalog import resources as currency_consumer_resources
    calendar=_calendars().get(str(template_id))
    if calendar is not None:
        from weekly_calendar_state import week_start
        cron=calendar['cron']
        if (calendar['lifetime']!=row or calendar['cron_cycle']!=1 or len(cron)!=6
            or cron[:3]!=['0','0','0']or not 1<=int(cron[3])<=7
            or not 0<=int(cron[4])<=23 or not 0<=int(cron[5])<=59
            or row['expire_type']!=1 or row['expire_duration']
            or any(row[k]for k in('expire_type2','expire_duration2','expire_cron2_bytes'))):
            raise ValueError('item_calendar_rule_not_recovered:'+str(template_id))
        deadline=week_start(now)+(int(cron[3])-1)*86400+int(cron[4])*3600+int(cron[5])*60
        return epoch_seconds(deadline if now<deadline else deadline+7*86400),0
    from gift_inventory_rules import date_lifetimes
    from gift_date_fixed_rules import date_lifetimes as fixed_date_lifetimes
    from title_item_catalog import resources as title_consumer_resources
    from gift_local_control_rules import resources as local_control_resources
    from gift_offline_activity_rules import date_lifetimes as activity_date_lifetimes
    from gift_offline_recovered_rules import date_lifetimes as recovered_date_lifetimes
    if (template_id in LOCAL_DATE_ITEMS or template_id in (2410000,2410001) or str(template_id) in approved_reward_date_lifetimes()['items'] or str(template_id) in registered_source_lifetimes()['approved_date_source_ids'] or str(template_id) in local_control_resources()['date_lifetimes'] or str(template_id) in date_lifetimes() or str(template_id) in fixed_date_lifetimes() or str(template_id) in currency_consumer_resources()['lifetimes'] or str(template_id)in title_consumer_resources()['lifetimes'] or str(template_id) in activity_date_lifetimes() or str(template_id) in recovered_date_lifetimes()) and tuple(row[k] for k in (
            'expire_type','expire_duration','expire_type2','expire_duration2',
            'expire_cron_bytes','expire_cron2_bytes'))==(1,0,0,0,0,0):
        return 0,0
    if (row['expire_type']not in(2,3) or row['expire_duration']<=0 or
        any(row[k]for k in('expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes'))):
        raise ValueError('item_lifetime_rule_not_recovered:'+str(template_id))
    if row['expire_type']==3:return 0,row['expire_duration']
    deadline=epoch_seconds(now)+row['expire_duration']
    if deadline>MAX_TIME:raise ValueError('Item lifetime deadline exceeds native U32')
    return deadline,0

def expires_at(item):
    if item.template_id in COUPONS:
        return min(item.expire_time or COUPON_EXPIRY,COUPON_EXPIRY)
    return item.expire_time


def activate(item,now):
    """成功使用/穿戴才启动USE；已启动的时效不因换栏或重登重置。

    保留字段为0的旧GET实例，但拒绝猜测其生日。旧USE装备此前不能
    穿戴，首次成功穿戴才可按原始时长启动。计时持续至到期，不暂停。
    """
    cutoff=epoch_seconds(now)
    if deadline:=expires_at(item):
        if deadline<=cutoff:raise ValueError('item_expired')
        return item
    from gift_daily_rules import PERMANENT_VITALITY_ITEMS
    if item.template_id in PERMANENT_VITALITY_ITEMS:return item
    row=rules().get(str(item.template_id))
    if row is None:return item
    _,duration=initial_fields(item.template_id,now)
    if row['expire_type']==1:
        if str(item.template_id) in _calendars():raise ValueError('legacy_calendar_birth_time_missing')
        return item
    if row['expire_type']==2:raise ValueError('legacy_get_birth_time_missing')
    remaining=item.expire_duration or duration
    if remaining>duration:raise ValueError('Item remaining duration exceeds original lifetime')
    deadline=cutoff+remaining
    if deadline>MAX_TIME:raise ValueError('Item lifetime deadline exceeds native U32')
    return replace(item,expire_time=deadline,expire_duration=0)
