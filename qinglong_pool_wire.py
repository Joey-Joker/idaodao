"""青龙秘宝选池、单抽和重置的离线封包。

选池和命中都使用 QinglongRewardTable.id。表行首字段写入界面 ID
（0x35C2843），行内 +8 的 reward_id 单独用于预览（0x35C28FF）。
SFC/UI.sfc 内 Data/UI/QingLongLottery.swf 的方法 488、239、231
将所选 ID 按档依次提交，0x35C3F10 原序复制。方法 656 UpdateRewards
先匹配 slot.param.ID 与 RewardSpinPoolId，随后才保存动画格号。
"""

import struct

from skill_protocol import request_body, response


SELECT_REQUEST, SELECT_REPLY = 0x811D, 0x811E
SPIN_REQUEST, SPIN_REPLY = 0x811F, 0x8120
RESET_REQUEST, RESET_REPLY = 0x8125, 0x8126


def _body(mid, inner, actor):
    body = request_body(mid, inner)
    if int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('青龙奖池请求角色错误')
    return body


def decode_select(inner, actor):
    # ChooseSubmit 的 KeepChoice 只在本地保存，0x3CC6930 仅读数量和行号。
    body = _body(SELECT_REQUEST, inner, actor)
    if len(body) < 4:
        raise ValueError('青龙选池请求缺少数量')
    count, = struct.unpack_from('>i', body)
    if not 0 <= count <= 16 or len(body) != 4 + count * 4:
        raise ValueError('青龙选池数量或长度错误')
    return struct.unpack_from(f'>{count}I', body, 4)


def select_result(error):
    return response(SELECT_REPLY, struct.pack('>i', error))


def _reserved(mid, inner, actor):
    # 单抽和重置共用原字段 iReverse，原发送端未固定其值。
    body = _body(mid, inner, actor)
    if len(body) != 4:
        raise ValueError('青龙单抽或重置请求长度错误')
    return struct.unpack('>i', body)[0]


def decode_spin(inner, actor):
    return _reserved(SPIN_REQUEST, inner, actor)


def spin_result(error, hit_pool_id=0, bonus_item_id=0, bonus_item_num=0):
    # 0x3CC6C40、0x3CC6B10 依次给出 iRet、dwHit_pool_id、stBonus_info 的物品 ID 和数量。
    return response(SPIN_REPLY, struct.pack('>iIII', error, hit_pool_id, bonus_item_id, bonus_item_num))


def decode_reset(inner, actor):
    return _reserved(RESET_REQUEST, inner, actor)


def reset_result(error):
    return response(RESET_REPLY, struct.pack('>i', error))
