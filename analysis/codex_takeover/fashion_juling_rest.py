"""聚灵暂离的原体型动作与终段状态。"""
import hashlib
import json
import struct

ROOT = 20200935
CHANTS = frozenset((20200944, 20200945, 20200946))
POSTURE = 20200947
ROW_DIGESTS = {
    ROOT: '6b56db35994c4e46f52cd2088461710fba5d4f6160ac51b3abe6a5c0eb780739',
    20200944: 'a0874aa51063dcddab173041692bbef6debdeadbe6a704172720783ae792fcd0',
    20200945: '34d20d2d514370e0e2d1b76bcaa7d753f25ce7e48037f9e1ab53c1341ca5ba6a',
    20200946: '49367edac994dc1ee78c65d29f68583af7365f61ba8a4ac5e4294805b4a5c3b4',
    POSTURE: '886ae444f1ca3128b5eed2731bc9a7553d6591c45e54da30b3dda33b6d59cb4b',
}


def verify(rows):
    for spell, digest in ROW_DIGESTS.items():
        raw = json.dumps(rows[spell], sort_keys=True, separators=(',', ':')).encode()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Original Juling rest skill changed: ' + str(spell))


def chant_length(row):
    return struct.unpack('<f', struct.pack('<I', row['words'][23]))[0]


def settle(worker, casts, state, context, packets):
    """原蓄力DEFAULT执行即时子动作，按当时的实穿部件选择姿态。"""
    if casts != [POSTURE]:
        raise ValueError('Original Juling rest posture dispatch changed')
    row = worker.row(POSTURE)
    worker.check(row, state, context)
    for frame in row['functions']['PreCastFunc']['frames']:
        if (any(op['operation_name'] == 'BlockEvent' for op in frame['operations'])
                and worker.condition(frame['conditions'], state, context)):
            raise ValueError('original_cosmetic_PreCastFunc_blocked')
    worker.operations(row, 'PreCastFunc', state, context, packets)
