"""随角色统一保存的天波府通关及领奖记录。"""
SAVE_VERSION=250
LIMITS=(500,95,0)

def initial():
    return dict(assist_flag=0,modes=[dict(cleared=0,cleared_at=0,best_time=0,best_round=0,claimed=[])for _ in LIMITS])

def progress(travel):return travel.get('tianbofu',initial())

def ensure(travel):return travel.setdefault('tianbofu',initial())

def validate(value):
    if type(value)is not dict or value.keys()!=initial().keys() or type(value['assist_flag'])is not int or value['assist_flag']not in(0,1):
        raise ValueError('天波府存档字段错误')
    if type(value['modes'])is not list or len(value['modes'])!=3:raise ValueError('天波府模式数量错误')
    for row,limit in zip(value['modes'],LIMITS):
        if type(row)is not dict or row.keys()!=initial()['modes'][0].keys():raise ValueError('天波府关卡存档字段错误')
        for key,maximum in(('cleared',limit),('cleared_at',2**31-1),('best_time',181),('best_round',limit)):
            if type(row[key])is not int or not 0<=row[key]<=maximum:raise ValueError('天波府存档数值错误：'+key)
        if bool(row['cleared'])!=bool(row['cleared_at'])or bool(row['best_time'])!=bool(row['best_round'])or row['best_round']>row['cleared']:
            raise ValueError('天波府通关与用时不符')
        ids=row['claimed']
        if type(ids)is not list or ids!=sorted(set(ids))or any(type(n)is not int or not 1<=n<=row['cleared']for n in ids):
            raise ValueError('天波府领奖记录错误')
