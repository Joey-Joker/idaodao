"""Original 0x100F local-player camp/prestige snapshot codec.

This is not a server-authored friendship matrix. Values and hostile flags must
come from an explicit account/resource policy. The native consumer indexes its
decoded fixed arrays by original CampTable ID, independently of wire counts;
callers must pass every loaded camp ID as required_camp_ids before real use.
No process, UI or persistent-state operations are performed here.
"""
from dataclasses import dataclass
import struct
from native_items import response

CAMP_INFO_SYNC = 0x100F
CAMP_INFO_DECODER = 0x3AC1040
CAMP_INFO_HANDLER = 0x25725A0
CAMP_INFO_CONSUMER = 0x2571380
CAMP_INFO_NATIVE_SIZE = 0x223
MAX_CAMPS = 256
MAX_HOSTILE_BYTES = 32


@dataclass(frozen=True)
class CampInfo:
    prestige_values: tuple
    hostile_flags: bytes

    def hostile(self, camp_id):
        _camp_id(camp_id)
        if camp_id // 8 >= len(self.hostile_flags):
            raise ValueError('camp hostile bit not supplied')
        return bool(self.hostile_flags[camp_id // 8] & (1 << (camp_id % 8)))


def _camp_id(value):
    if type(value) is not int or not 0 <= value < MAX_CAMPS:
        raise ValueError('camp ID outside native array')
    return value


def _validated(prestige_values, hostile_flags, required_camp_ids):
    try:
        values = tuple(prestige_values)
    except TypeError as exc:
        raise ValueError('camp prestige array') from exc
    if len(values) > MAX_CAMPS or any(type(v) is not int or not -32768 <= v <= 32767 for v in values):
        raise ValueError('camp prestige signed-word range/count')
    if not isinstance(hostile_flags, (bytes, bytearray, memoryview)):
        raise ValueError('camp hostile byte array')
    flags = bytes(hostile_flags)
    if len(flags) > MAX_HOSTILE_BYTES:
        raise ValueError('camp hostile byte count')
    for camp_id in required_camp_ids:
        _camp_id(camp_id)
        if camp_id >= len(values) or camp_id // 8 >= len(flags):
            raise ValueError('snapshot does not cover required camp ID')
    return CampInfo(values, flags)


def build_camp_info(prestige_values, hostile_flags, *, required_camp_ids):
    """Build 100F response; required_camp_ids is explicit, () for codec-only tests.

    Wire: signed BE16 prestige count, signed BE16 values, U8 hostile-byte
    count, then that many raw bytes. There is no actor RID or status field.
    Supplying all 256 values and 32 bytes covers any valid resource camp ID.
    """
    info = _validated(prestige_values, hostile_flags, required_camp_ids)
    body = struct.pack('>h', len(info.prestige_values))
    body += struct.pack('>' + 'h' * len(info.prestige_values), *info.prestige_values)
    body += bytes([len(info.hostile_flags)]) + info.hostile_flags
    return response(CAMP_INFO_SYNC, body)


def decode_camp_info_body(body):
    """Strict wire reader for independent fixtures; never invokes native consumer."""
    if not isinstance(body, (bytes, bytearray, memoryview)) or len(body) < 3:
        raise ValueError('camp body truncated')
    body = bytes(body)
    count = struct.unpack_from('>h', body)[0]
    if not 0 <= count <= MAX_CAMPS:
        raise ValueError('camp prestige count')
    flag_offset = 2 + count * 2
    if len(body) <= flag_offset:
        raise ValueError('camp prestige array truncated')
    flag_count = body[flag_offset]
    if flag_count > MAX_HOSTILE_BYTES or len(body) != flag_offset + 1 + flag_count:
        raise ValueError('camp hostile array size')
    values = struct.unpack_from('>' + 'h' * count, body, 2)
    return CampInfo(values, body[flag_offset + 1:])


def build_camp_native_image(prestige_values, hostile_flags, *, required_camp_ids):
    """Packed decoded image for pure native codec verification; this is NOT wire."""
    info = _validated(prestige_values, hostile_flags, required_camp_ids)
    image = bytearray(CAMP_INFO_NATIVE_SIZE)
    struct.pack_into('<h', image, 0, len(info.prestige_values))
    struct.pack_into('<' + 'h' * len(info.prestige_values), image, 2, *info.prestige_values)
    image[0x202] = len(info.hostile_flags)
    image[0x203:0x203 + len(info.hostile_flags)] = info.hostile_flags
    return bytes(image)
