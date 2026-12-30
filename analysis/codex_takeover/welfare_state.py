"""每日签到、累计奖励与事务记录，与背包钱包同次保存。"""
from datetime import datetime,timedelta,timezone
import calendar

ZONE=timezone(timedelta(hours=8))
def today(epoch):return datetime.fromtimestamp(epoch,ZONE).date()
def initial():return dict(months={},total=0,series=0,last=0,claimed_day=0,cycle=0,cycle_rewards=[],reward_counts={},history={})

def validate(p):
    if type(p)is not dict or set(p)!=set(initial()):raise ValueError('福利签到存档字段不符')
    for key in('total','series','last','claimed_day','cycle'):
        if type(p[key])is not int or not 0<=p[key]<=2**31-1:raise ValueError('福利签到计数不符')
    if p['cycle']>30 or p['series']>p['total']:raise ValueError('福利累计签到计数不符')
    if type(p['months'])is not dict or len(p['months'])>3:raise ValueError('福利月份记录不符')
    for key,days in p['months'].items():
        if type(key)is not str or len(key)!=6 or not key.isascii()or not key.isdecimal():raise ValueError('福利签到月份不符')
        year,month=int(key[:4]),int(key[4:]);limit=calendar.monthrange(year,month)[1]
        if type(days)is not list or any(type(d)is not int or not 1<=d<=limit for d in days)or days!=sorted(set(days)):raise ValueError('福利签到日期不符')
    if type(p['cycle_rewards'])is not list or any(type(v)is not int or not 8<=v<=11 for v in p['cycle_rewards'])or p['cycle_rewards']!=sorted(set(p['cycle_rewards'])):raise ValueError('福利累计奖励记录不符')
    if type(p['reward_counts'])is not dict or len(p['reward_counts'])>500:raise ValueError('福利奖励计数不符')
    for k,v in p['reward_counts'].items():
        if type(k)is not str or not k.isdecimal()or str(int(k))!=k or type(v)is not int or not 0<=v<2**31:raise ValueError('福利奖励领取计数不符')
    if type(p['history'])is not dict or len(p['history'])>4096:raise ValueError('福利事务记录不符')
    for k,v in p['history'].items():
        if type(k)is not str or len(k)>128 or type(v)is not str or len(v)>256:raise ValueError('福利事务记录格式不符')
        bytes.fromhex(v)

def register(p,day):
    stamp=int(day.strftime('%Y%m%d'));key=day.strftime('%Y%m')
    if p['last']==stamp:return False
    if p['last']>stamp:raise ValueError('本地日期早于上次签到日期')
    previous=int((day-timedelta(days=1)).strftime('%Y%m%d'))
    p['series']=p['series']+1 if p['last']==previous else 1
    p['total']+=1;p['last']=stamp
    if p['cycle']==30:p['cycle']=0;p['cycle_rewards']=[]
    p['cycle']+=1
    p['months'].setdefault(key,[]).append(day.day)
    p['months']={k:v for k,v in sorted(p['months'].items())[-3:]}
    return True

def bitmaps(p,day):
    result=[];year,month=day.year,day.month
    for _ in range(3):
        result.append(sum(1<<d for d in p['months'].get(f'{year:04d}{month:02d}',[])))
        month-=1
        if not month:year-=1;month=12
    return result
