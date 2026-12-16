"""每个角色的离线首次礼、自然月礼包领取记录。"""
def initial():return dict(first=0,monthly=0,history={})
def validate(p):
    if type(p)is not dict or set(p)!=set(initial()):raise ValueError('每月福利存档字段不符')
    for k in('first','monthly'):
        if type(p[k])is not int or not 0<=p[k]<2**31:raise ValueError('每月福利领取时间不符')
    if type(p['history'])is not dict or len(p['history'])>4096:raise ValueError('每月福利事务记录不符')
    for k,v in p['history'].items():
        if type(k)is not str or len(k)>128 or type(v)is not str or len(v)>64:raise ValueError('每月福利事务格式不符')
        bytes.fromhex(v)
