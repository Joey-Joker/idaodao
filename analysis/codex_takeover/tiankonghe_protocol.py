"""天地世相原 0x404 天空盒广播；字段依据保留的客户端解码器。"""
import struct
from native_items import response


def build_skybox(sky_id, actor, remaining_seconds):
    if type(sky_id) is not int or not 0 <= sky_id < 2**31:
        raise ValueError('Invalid original skybox ID')
    if type(actor) is not int or not 0 <= actor < 2**64:
        raise ValueError('Invalid original skybox actor')
    if type(remaining_seconds) is not int or not 0 <= remaining_seconds < 2**31:
        raise ValueError('Invalid original skybox remaining seconds')
    # 原 39AF2F0 解码 iiQi；3672490 不读取第二个 int32，保留为 0。
    # remaining_seconds=0 由原消费者清除当前天空效果。
    return response(0x404, struct.pack('>iiQi', sky_id, 0, actor, remaining_seconds))
