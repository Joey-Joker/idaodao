"""SSR 抽取进度，与背包及扣券在同一存档提交。"""
import re
import datetime

BOUND_LINGSHI_POOL=7
BOUND_LINGSHI_CONFIGS=('13','14','23','24','33','34')
BOUND_LINGSHI_WEEK_LIMIT=5000
POINT_LINGSHI_POOL=8
POINT_LINGSHI_CONFIGS=('15','16','25','26','35','36')
POINT_LINGSHI_WEEK_LIMIT=5000
BOUND_WENXIN_POOL=21
BOUND_WENXIN_CONFIGS=('41','42','49','50','61','62')
BOUND_WENXIN_WEEK_LIMIT=10000
POINT_WENXIN_POOL=20
POINT_WENXIN_CONFIGS=('39','40','47','48','59','60')
POINT_WENXIN_WEEK_LIMIT=10000
WEEKLY_POOLS={
    str(POINT_WENXIN_POOL):(POINT_WENXIN_CONFIGS,POINT_WENXIN_WEEK_LIMIT),
    str(POINT_LINGSHI_POOL):(POINT_LINGSHI_CONFIGS,POINT_LINGSHI_WEEK_LIMIT),
    str(BOUND_LINGSHI_POOL):(BOUND_LINGSHI_CONFIGS,BOUND_LINGSHI_WEEK_LIMIT),
    str(BOUND_WENXIN_POOL):(BOUND_WENXIN_CONFIGS,BOUND_WENXIN_WEEK_LIMIT),
}
# ScoreRewardCfgTable rows 2, 6 and 7.
WEEK_STAGE_DRAWS=(5,10,20,30,50)
WEEK_CYCLE=25
POINT_LINGSHI_STAGE_DRAWS=(1,5,12,22,35)
POINT_LINGSHI_CYCLE=15
POINT_WENXIN_STAGE_DRAWS=(1,6,15,27,40)
POINT_WENXIN_CYCLE=20


def reward_thresholds(pool_id):
    if pool_id==str(POINT_WENXIN_POOL):
        return POINT_WENXIN_STAGE_DRAWS,POINT_WENXIN_CYCLE
    if pool_id==str(POINT_LINGSHI_POOL):
        return POINT_LINGSHI_STAGE_DRAWS,POINT_LINGSHI_CYCLE
    return WEEK_STAGE_DRAWS,WEEK_CYCLE


def initial():
    return dict(pools={},claimed={},history={})


def validate(state):
    if type(state)is not dict or set(state)!={'pools','claimed','history'}:
        raise ValueError('Invalid 神池 progress')
    if any(type(state[k])is not dict for k in state):raise ValueError('Invalid 神池 progress maps')
    if len(state['pools'])>32 or len(state['claimed'])>32 or len(state['history'])>4096:
        raise ValueError('神池 progress capacity exceeded')
    def number(value):
        if type(value)is not int or not 0<=value<2**31:raise ValueError('Invalid 神池 counter')
    def key(value):
        if type(value)is not str or not value.isascii() or not value.isdecimal() or str(int(value))!=value:
            raise ValueError('Invalid 神池 resource ID')
        number(int(value))
    for pool_id,pool in state['pools'].items():
        key(pool_id)
        fields={'count','guarantee','groups','special','extra'}
        optional={'weeks','week_rewards','week_mail'} if pool_id in WEEKLY_POOLS else {'day','daily'}
        if pool_id in ('14','15'):optional.add('offline_misses')
        if pool_id=='15':optional.add('free')
        if type(pool)is not dict or not fields<=set(pool)<=fields|optional:
            raise ValueError('Invalid 神池 pool')
        if ('day'in pool)!=('daily'in pool) or ('weeks'not in pool and {'week_rewards','week_mail'}&pool.keys()):
            raise ValueError('Incomplete 神池 period record')
        if 'weeks'in pool:
            configs,limit=WEEKLY_POOLS[pool_id]
            weeks=pool['weeks']
            if type(weeks)is not dict or len(weeks)>320:raise ValueError('Invalid 绑点唤灵 weekly history')
            for monday,counts in weeks.items():
                if type(monday)is not str:raise ValueError('Invalid 绑点唤灵 week')
                day=datetime.date.fromisoformat(monday)
                if day.isoformat()!=monday or day.weekday():raise ValueError('Invalid 绑点唤灵 week')
                if (type(counts)is not dict or not counts or not set(counts)<=set(configs)
                    or any(type(n)is not int or not 1<=n<=limit for n in counts.values())
                    or sum(counts.values())>limit):
                    raise ValueError('Invalid 绑点唤灵 weekly count')
        if 'week_rewards'in pool:
            rows=pool['week_rewards']
            if type(rows)is not dict or not set(rows)<=set(weeks):raise ValueError('Invalid 绑点唤灵 reward weeks')
            thresholds,step=reward_thresholds(pool_id)
            for week,row in rows.items():
                if type(row)is not dict or set(row)!={'stages','cycle'}:raise ValueError('Invalid 神池 weekly reward record')
                stages=row['stages'];cycle=row['cycle'];draws=sum(weeks[week].values());base=thresholds[-1]
                if (type(stages)is not list or any(type(n)is not int or not 1<=n<=len(thresholds)
                    or thresholds[n-1]>draws for n in stages) or stages!=sorted(set(stages))):
                    raise ValueError('Invalid 神池 weekly milestone claims')
                if type(cycle)is not int or not base<=cycle<=max(base,draws) or (cycle-base)%step:
                    raise ValueError('Invalid 绑点唤灵 cycle claims')
        if 'week_mail'in pool:
            rows=pool['week_mail']
            if type(rows)is not dict or not set(rows)<=set(weeks):raise ValueError('Invalid 绑点唤灵 mail weeks')
            for row in rows.values():
                if type(row)is not dict or set(row)!={'read_at','claimed'} or type(row['claimed'])is not bool:
                    raise ValueError('Invalid 绑点唤灵 mail record')
                number(row['read_at'])
        if 'day'in pool:
            if type(pool['day'])is not str or datetime.date.fromisoformat(pool['day']).isoformat()!=pool['day']:
                raise ValueError('Invalid 神池 daily period')
            number(pool['daily'])
            if pool_id in ('14','15') and pool['daily']>5000:
                raise ValueError('Local lottery daily limit exceeded')
        if 'offline_misses'in pool:
            if type(pool['offline_misses'])is not int or not 0<=pool['offline_misses']<20:
                raise ValueError('Invalid local lottery miss counter')
        if 'free'in pool:
            if ('day'not in pool or type(pool['free'])is not int
                or not 0<=pool['free']<=min(1,pool['daily'])):
                raise ValueError('Invalid 琳琅奇珍 free draw counter')
        for name in ('count','special','extra'):number(pool[name])
        if type(pool['guarantee'])is not list or len(pool['guarantee'])!=5:raise ValueError('Invalid 神池 guarantee counters')
        for value in pool['guarantee']:number(value)
        group_limit=143 if pool_id=='14' else 128
        if type(pool['groups'])is not dict or len(pool['groups'])>group_limit:raise ValueError('Invalid 神池 group records')
        for group_id,record in pool['groups'].items():
            key(group_id)
            if type(record)is not list or len(record)!=2:raise ValueError('Invalid 神池 group counter')
            for value in record:number(value)
    for activity,count in state['claimed'].items():key(activity);number(count)
    for token,packet in state['history'].items():
        if type(token)is not str or not re.fullmatch(r'[a-f0-9]{32}\.[a-f0-9]{64}',token):
            raise ValueError('Invalid 神池 request identity')
        if type(packet)is not str or len(packet)>16000 or not re.fullmatch(r'(?:[a-f0-9]{2}){24,8000}',packet):
            raise ValueError('Invalid 神池 durable result')
