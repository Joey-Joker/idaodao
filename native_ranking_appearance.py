"""用现有角色模型、外观和社交字段编码排行榜雕像实例。

本地角色没有独立副体外观存档，沿用创建角色协议的零 shape 模型和
空装备/染色默认值，并按雕像子协议排序；尚未确认客户端对该默认副体的显示。
"""
import struct

from build_create_role_probe import Reader
from native_role_protocol import OFFLINE_REALM
from native_ranking_queries import encode_actor
from role_appearance_protocol import EMPTY_AVATAR


def _sister_appearance(model):
    reader = Reader(model)
    reader.model()
    reader.end()
    # 创建角色协议始终含副体模型，沿用其保留主模型首尾、清空 shape 的契约。
    sister_model = model[:136] + bytes(4) + model[-124:]
    return bytes(51 * 4 + 4 + 2) + sister_model


def encode_role(session, role):
    """完整 3A18840 实例；副体按 BE 的装备、模型顺序编码。"""
    model = bytes.fromhex(role['model'])
    avatar = session.role_appearance(role)
    if avatar is None:
        avatar = EMPTY_AVATAR
    appearance = (model + avatar + bytes(7 * 4) + struct.pack('>i', role['career'])
                  + struct.pack('>iI', 0, 1) + b'\0')
    social = session.role_social_fields(role)
    return encode_actor(role['actor_id'], role['name'], OFFLINE_REALM, appearance,
                        social['alliance_id'], 0, social['family_name'],
                        _sister_appearance(model))
