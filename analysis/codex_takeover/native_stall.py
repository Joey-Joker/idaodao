"""原摆摊协议的独立入口；基础期限、收费和期限存档 owner 尚未恢复。

这里只解析请求、构造已核响应并读取旺财秒数，不创建摊位或扣费。
原 codec 地址及生产缺口见 static/mall/pet_stall_duration_20261126.json。
"""
import struct

from pet_passive import max_effect
from skill_protocol import request_body, response

REQ, RSP, NFY = 0x32C9, 0x32CA, 0x32CB
BEGIN, END, OPEN, SHELF_INFO = 0, 1, 2, 9


def decode_request(mid, inner, actor):
    if mid != REQ:
        return None
    body = request_body(mid, inner)
    if int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('摆摊请求角色不匹配')
    if not body:
        raise ValueError('缺少原摆摊操作号')
    tag = body[0]
    if tag in (END, SHELF_INFO):
        if len(body) != 5:
            raise ValueError('原收摊/货架查询必须带 I32 保留字段')
        return dict(action='end' if tag == END else 'shelf_info',
                    reserved=struct.unpack_from('>i', body, 1)[0])
    if tag == OPEN:
        if len(body) != 9:
            raise ValueError('原打开摊位请求必须带 U64 摊主')
        return dict(action='open', pitcher=struct.unpack_from('>Q', body, 1)[0])
    if tag != BEGIN:
        raise ValueError('本入口尚未恢复该摆摊操作: '+str(tag))
    if len(body) < 36:
        raise ValueError('原开摊请求缺少固定 31 字节摊名/代工记录数')
    count = struct.unpack_from('>i', body, 32)[0]
    if not 0 <= count <= 24:
        raise ValueError('原代工技能类别数范围 0..24')
    offset = 36
    records = []
    for _ in range(count):
        if len(body) < offset+8:
            raise ValueError('原代工技能记录头截断')
        skill_type, elements = struct.unpack_from('>ii', body, offset)
        offset += 8
        if not 0 <= elements <= 1600:
            raise ValueError('原代工配方条目数范围 0..1600')
        if len(body) < offset+13*elements:
            raise ValueError('原代工配方记录截断')
        rows = []
        for _ in range(elements):
            rows.append(dict(zip(('recipe_group_id', 'onsale_count', 'pay_way', 'fee'),
                                 struct.unpack_from('>iiBi', body, offset))))
            offset += 13
        records.append(dict(skill_type=skill_type, elements=rows))
    if offset != len(body):
        raise ValueError('原开摊请求尾部有额外字节')
    # 原协议固定字节数组，不假定客户端文本编码，也不把配方 iFee 当开摊费。
    return dict(action='begin', name_raw=body[1:32].hex(), foundry_records=records)


def pet_duration_bonus_seconds(state):
    """原旺财 PSER_MAX 投影；应用到开摊还是剩余期限须由恢复的 owner 决定。"""
    return max_effect(state, 'PST_PITCH_ADDI_SECONDS')


def _scalar(value, bits, signed):
    low = -(1 << (bits-1)) if signed else 0
    high = (1 << (bits-1 if signed else bits))-1
    if type(value) is not int or not low <= value <= high:
        raise ValueError('原摆摊数值范围')
    return value


def begin_reply(pitch_seconds, *, error=0):
    return response(RSP, struct.pack('>iBi', _scalar(error, 32, True), BEGIN,
                                    _scalar(pitch_seconds, 32, True)))


def end_reply(reserved, *, error=0):
    return response(RSP, struct.pack('>iBi', _scalar(error, 32, True), END,
                                    _scalar(reserved, 32, True)))


def empty_open_reply(pitcher, *, error=0):
    # 3C06C70: U64 摊主、U16 操作记录数、U16 货架记录数，两个数组均空。
    return response(RSP, struct.pack('>iBQHH', _scalar(error, 32, True), OPEN,
                                    _scalar(pitcher, 64, False), 0, 0))


def empty_shelf_reply(name_raw, *, error=0):
    if type(name_raw) is not bytes or len(name_raw) != 31:
        raise ValueError('原货架响应需要固定 31 字节摊名')
    return response(RSP, struct.pack('>iB', _scalar(error, 32, True), SHELF_INFO)
                    + name_raw + bytes(2))


def status_notice(actor, pitch_state, name_raw):
    # 3AC19E0/3AC1A90: 状态字节、U32 含终止零的字节数、摊名。
    if (type(name_raw) is not bytes or not 1 <= len(name_raw) <= 31
            or name_raw[-1:] != bytes(1) or bytes(1) in name_raw[:-1]):
        raise ValueError('原摆摊状态摊名必须为 1..31 字节的零结尾字符串')
    return response(NFY, struct.pack('>BQBI', 2, _scalar(actor, 64, False),
                                    _scalar(pitch_state, 8, False), len(name_raw)) + name_raw)
