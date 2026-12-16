"""Offline-only candidate; not imported by the running server.

The parent will review/merge after normal stop. Original161 selector1 carries
bStatus(u8),wLayer(BEu16). Only11017's captured unconditional Persist instruction
is projected by source_status_parameters; no other Buff is generalized.
"""
import struct

from native_items import response


def _uint(value, bits):
    if type(value) is not int or not 0 <= value < 2 ** bits:
        raise ValueError('buff integer bound')
    return value


def build_candidate_buff_add(target, buff, source, instance, lifetime_ms, *, statuses=()):
    for value in (target, source):
        if not _uint(value, 64):
            raise ValueError('buff actor')
    for value in (buff, instance, lifetime_ms):
        if not _uint(value, 32):
            raise ValueError('buff identity/lifetime')
    if not isinstance(statuses, (tuple, list)) or len(statuses) > 5:
        raise ValueError('native Buff parameter count')
    parameters = bytearray()
    seen = set()
    for pair in statuses:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise ValueError('native Buff status pair')
        status, layer = pair
        _uint(status, 8)
        if not _uint(layer, 16) or status in seen:
            raise ValueError('native Buff status layer/duplicate')
        seen.add(status)
        parameters += struct.pack('>BBH', 1, status, layer)
    prefix = struct.pack('>IQIBIHB', buff, source, instance, 0, lifetime_ms, 1, len(statuses))
    return response(0x161, struct.pack('>Qi', target, 1) + prefix + parameters + b'\0')


def source_status_parameters(buff, definition):
    """Only the exact captured source11017 can supply native StatusRide23/1."""
    if buff != 11017:
        return ()
    if not isinstance(definition, dict) or definition.get('id') != 11017:
        raise ValueError('Missing original mount Buff definition')
    persist = definition.get('functions', {}).get('PersistFunc', {})
    matches = []
    for frame in persist.get('frames', []):
        if frame.get('conditions'):
            continue
        for operation in frame.get('operations', []):
            if operation.get('operation_name') == 'ModifyStatus':
                values = [argument.get('value') for argument in operation.get('arguments', [])]
                if values == ['StatusRide', '1']:
                    matches.append((23, 1))
    if matches != [(23, 1)]:
        raise ValueError('Original mount StatusRide source not proved')
    return tuple(matches)
