"""原场景机关激活与通知；机关不是NPC，协议不直接结算任务。"""
import struct
from dataclasses import dataclass

from native_items import response
from skill_protocol import request_body

ENTER, LEAVE = 0x821, 0x82b
UPDATE = 0x835
ACTIVATE_REQ, ACTIVATE_NOTIFY = 0xbce, 0xbd7


@dataclass(frozen=True)
class InteractEntity:
    template: int
    actor: int
    instance: int
    x: int
    y: int
    z: int
    pos_type: int
    layer: int = 0
    direction: float = 0.0
    name: str = ''
    title: str = ''
    resource: str = ''
    owners: tuple = ()
    can_disappear: bool = False
    can_read: bool = False
    disabled: bool = False
    locked: bool = False


def _body(entity, data_type=11, data=b''):
    strings = []
    for text, maximum in ((entity.name, 32), (entity.title, 32), (entity.resource, 16)):
        raw = text.encode('utf-8') + b'\0'
        if b'\0' in raw[:-1] or len(raw) > maximum:
            raise ValueError('原生机关字符串长度或终止符不符')
        strings.append(struct.pack('>I', len(raw)) + raw)
    if len(entity.owners) > 40:
        raise ValueError('原生机关所有者超过40项')
    wire = (struct.pack('>iQ', entity.template, entity.actor) + b''.join(strings)
            + struct.pack('>iiiiBfi', entity.instance, entity.x, entity.y, entity.z, entity.layer, entity.direction, data_type)
            + data
            + struct.pack('>4B', entity.can_disappear, entity.can_read, entity.disabled, entity.locked)
            + struct.pack('>iB', entity.pos_type, len(entity.owners))
            + struct.pack('>' + 'Q' * len(entity.owners), *entity.owners) + struct.pack('>QQB', 0, 0, 0))
    return wire


def build_enter(entity):
    # 普通机关使用原工厂可创建的类型11，模板仍由 EntityTable 解析。
    return response(ENTER, _body(entity))


def build_parcel_enter(entity, find_id):
    # 3952F90 stDrop，独立箱子使用 bParcel_type=1，无尸体及单件道具链接。
    drop = struct.pack('>iQBIIii', 0, 0, 1, 0, 0, find_id, 0)
    return response(ENTER, _body(entity, 1, drop))


def build_update(entity):
    # 原835与821共享完整Entity结构；不是采集完成专用回执。
    return response(UPDATE, _body(entity))


def decode_activate(inner, actor):
    if len(inner) < 28 or int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('机关激活请求角色不符')
    body = request_body(ACTIVATE_REQ, inner)
    if len(body) < 12:
        raise ValueError('机关激活请求不完整')
    count = struct.unpack_from('>i', body)[0]
    if not 0 <= count <= 20 or len(body) != 12 + count * 8:
        raise ValueError('机关激活数量或长度不符')
    entities = struct.unpack_from('>' + 'Q' * count, body, 4)
    if struct.unpack_from('>Q', body, 4 + count * 8)[0] != actor:
        raise ValueError('机关激活实际角色不符')
    return entities


def build_activate_notify(entity, actor, event_type):
    # BD7末字段是iEvent_type_id；原consumer仅0走普通成功分支，不将它冒充通用iRet。
    return response(ACTIVATE_NOTIFY, struct.pack('>QQi', entity, actor, event_type))


def build_leave(entity):
    return response(LEAVE, struct.pack('>Q', entity))


def build_collect_phase(skill, actor, entity, phase, duration_ms=0):
    if phase not in (2, 0x200, 0x400):
        raise ValueError('采集仅使用原开始、打断、结束阶段')
    events = b'\x02' + struct.pack('>i', duration_ms) if phase == 2 else b''
    # 原15F目标为实际Entity RID，flow0用于本地服务端发起；event2携带原读条毫秒。
    body = (struct.pack('>IQQBQHHB', skill, actor, 0, 1, entity, 0, phase, int(bool(events)))
            + events + struct.pack('>II', 0, 0))
    return response(0x15f, body)
