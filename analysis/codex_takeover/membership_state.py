"""本地会员领取状态；经验来自实际商城点券消费记录。"""
def initial():return dict(first_day=0,daily_time=0,levels=[],hidden=False,history={},recorded_exp=0,exp_records=[])

def decode(p,version):
    if version>=35:return p
    if type(p)is not dict or set(p)!=set(initial())-{'recorded_exp','exp_records'}:raise ValueError('旧会员存档字段不符')
    return dict(p,recorded_exp=0,exp_records=[])

def record(p,amount,now):
    if amount:
        p['exp_records'].append(dict(time=int(now),amount=amount));p['exp_records']=p['exp_records'][-500:]
        p['recorded_exp']+=amount

def sync_history(p,total,now):
    missing=total-p['recorded_exp']
    if missing<0:raise ValueError('会员消费累计记录倒退')
    record(p,missing,p['first_day']or now)

def record_purchase(p,previous,amount,now):
    sync_history(p,previous,now);record(p,amount,now)
def validate(p):
    if type(p)is not dict or set(p)!=set(initial()):raise ValueError('会员存档字段不符')
    for key in('first_day','daily_time'):
        if type(p[key])is not int or not 0<=p[key]<2**31:raise ValueError('会员领取日期不符')
    if type(p['hidden'])is not bool:raise ValueError('会员显示状态不符')
    if type(p['recorded_exp'])is not int or not 0<=p['recorded_exp']<2**63:raise ValueError('会员消费记录游标不符')
    if type(p['exp_records'])is not list or len(p['exp_records'])>500:raise ValueError('会员消费记录数量不符')
    for row in p['exp_records']:
        if type(row)is not dict or set(row)!={'time','amount'}or type(row['time'])is not int or not 0<row['time']<2**31 or type(row['amount'])is not int or not 0<row['amount']<2**63:raise ValueError('会员消费记录字段不符')
    if type(p['levels'])is not list or p['levels']!=sorted(set(p['levels']))or any(type(x)is not int or not 0<=x<5 for x in p['levels']):raise ValueError('会员等级领取记录不符')
    if type(p['history'])is not dict or len(p['history'])>4096:raise ValueError('会员事务记录不符')
    for k,v in p['history'].items():
        if type(k)is not str or len(k)>128 or type(v)is not str or len(v)>256:raise ValueError('会员事务格式不符')
        bytes.fromhex(v)
