"""原盟会查询、测卦与加入协议；原 decoder 验证见 static/social。"""
import struct

from native_items import response

INFO_REQUEST, INFO_RESPONSE = 0x4ee9, 0x4eea
JOIN_REQUEST, JOIN_RESPONSE = 0x4eeb, 0x4eec
LEAVE_REQUEST, LEAVE_RESPONSE = 0x4eed, 0x4eee
RECOMMEND_REQUEST, RECOMMEND_RESPONSE = 0x4f07, 0x4f08
DIVINATION_REQUEST, DIVINATION_RESPONSE = 0x4f17, 0x4f18
CHOOSE_REQUEST, CHOOSE_RESPONSE = 0x4f22, 0x4f23
SET_CHOOSE_REQUEST, SET_CHOOSE_RESPONSE = 0x4f20, 0x4f21
STATUS_REQUEST, STATUS_RESPONSE = 0x4f28, 0x4f29
ALLIANCE_IDS = range(7)


def build_info(alliance_id, *, family_count=0):
    if alliance_id not in ALLIANCE_IDS:
        raise ValueError('盟会编号不在原资源范围')
    notice = '加入盟会后可创建或申请加入帮派。'.encode('utf8') + b'\0'
    # 无盟会经营记录，发送真实空列表；不把资源表的初始配置值当成现有资产。
    body = struct.pack('>iBqiiiiiI', 0, alliance_id, 0, -1, 0, 0, 0, family_count, len(notice))
    # duty_count；war_info 的原固定 28 字节（声明、战斗状态与时间均为零）。
    return response(INFO_RESPONSE, body + notice + struct.pack('>i', 0) + bytes(28))


def build_status(alliance_id):
    if alliance_id not in ALLIANCE_IDS:
        raise ValueError('盟会编号不在原资源范围')
    # 原0/1/2是崛起/繁荣/鼎盛；本地尚无战力占比，不伪报强弱状态。
    return response(STATUS_RESPONSE, struct.pack('>iBB', -1, alliance_id, 0))


def build_choice():
    # 四盟转双盟的历史投票未开放，与当前角色是否入盟无关。
    return response(CHOOSE_RESPONSE, struct.pack('>BiiiBB', 0, 0, 0, 0, 0, 0))


def build_join_result(join_type, alliance_id, *, result=0):
    return response(JOIN_RESPONSE, struct.pack('>iBB', result, join_type, alliance_id))


def build_divination(alliance_id, *, recommendation=False):
    if alliance_id not in (5, 6):
        raise ValueError('卦象只支持天峰盟或青龙会')
    mid = RECOMMEND_RESPONSE if recommendation else DIVINATION_RESPONSE
    return response(mid, struct.pack('>iB', 0, alliance_id))


def build_choose_rejected(alliance_id):
    return response(SET_CHOOSE_RESPONSE, struct.pack('>iBiiBB', -1, alliance_id, 0, 0, 0, 0))


def build_leave_rejected():
    return response(LEAVE_RESPONSE, struct.pack('>i', -1))
