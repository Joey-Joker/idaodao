"""原48A9个人名望完整49B；排名48AA/48AB是另一条消息链。"""
import struct
from native_items import response

SYNC = 0x48a9
FIELDS = ('dwPrestige_cur_value', 'dwPrestige_cur_value_uplimit', 'dwPrestige_period_value',
          'dwPrestige_period_value_uplimit', 'dwFame_cur_value', 'dwFame_period_value',
          'dwFame_pre_period_value', 'dwFame_level', 'dwFame_level_maintance_cost',
          'bFame_exceed_daily_limit', 'dwFame_exp_cur_value', 'dwFame_exp_period_value',
          'dwFame_exp_pre_period_value')


def validate(data):
    if type(data) is not dict or set(data) != set(FIELDS):
        raise ValueError('名望银行字段不完整')
    for field in FIELDS:
        maximum = 255 if field == 'bFame_exceed_daily_limit' else 0xffffffff
        if type(data[field]) is not int or not 0 <= data[field] <= maximum:
            raise ValueError('名望银行字段超出原生范围：' + field)


def build_sync(data):
    validate(data)
    return response(SYNC, struct.pack('>9IB3I', *(data[field] for field in FIELDS)))
