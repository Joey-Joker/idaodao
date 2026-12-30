"""返场进度与钥匙、奖励一起持久化；许愿保留到原生下一期。"""
import re


def initial():
    return dict(phase=0, total=0, garments={}, last_wishes=[], wishes=[], claimed=[], history={})


def validate(state):
    if type(state) is not dict or set(state) != {'phase', 'total', 'garments', 'last_wishes', 'wishes', 'claimed', 'history'}:
        raise ValueError('返场存档字段错误')
    for field in ('phase', 'total'):
        if type(state[field]) is not int or not 0 <= state[field] < 2**31:
            raise ValueError('返场期次或累计次数错误')
    for field in ('last_wishes', 'wishes', 'claimed'):
        values = state[field]
        if (type(values) is not list or len(values) > (6 if field == 'claimed' else 3)
                or any(type(v) is not int or not 0 < v < 2**31 for v in values)
                or len(set(values)) != len(values)):
            raise ValueError('返场许愿或领取记录错误')
    if type(state['garments']) is not dict or len(state['garments']) > 2000:
        raise ValueError('返场外观进度错误')
    for key, row in state['garments'].items():
        if type(key) is not str or not re.fullmatch(r'[1-9][0-9]{0,9}', key) or int(key) >= 2**31:
            raise ValueError('返场外观编号错误')
        if type(row) is not dict or set(row) != {'bitmap', 'guarantee', 'completed'}:
            raise ValueError('返场拼图字段错误')
        for field in row:
            if type(row[field]) is not int or not 0 <= row[field] < (2**32 if field == 'bitmap' else 2**31):
                raise ValueError('返场拼图计数错误')
    if type(state['history']) is not dict or len(state['history']) > 4096:
        raise ValueError('返场事务记录已满或格式错误')
    for key, packet in state['history'].items():
        if type(key) is not str or re.fullmatch(r'[a-f0-9]{32}\.[a-f0-9]{64}', key) is None:
            raise ValueError('返场事务编号错误')
        if type(packet) is not str or re.fullmatch(r'(?:[a-f0-9]{2}){16,1024}', packet) is None:
            raise ValueError('返场事务响应错误')
