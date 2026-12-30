"""Original C27..C63 identity wire codecs, independent of progression policy.

Native evidence: static/identity/core_codec_native*.txt and handlers_native.txt.
Sender 20466e0 establishes C27 identity_id then 1-based identity_index.
Codec deduplication means adjacent debug labels are not reliable.
"""
import struct
from skill_protocol import request_body, response

MAX_IDENTITIES = 12
MAX_TALENTS = 100
MAX_TRAIN = 200
MAX_AUTO_LEARN = 200
ATTR_COUNT = 97
REQUESTS = frozenset((0xC27, 0xC29, 0xC2B, 0xC4F, 0xC51))
EXP_FIELDS = ('exp', 'max_exp', 'cost_exp', 'max_cost_exp', 'daily_exp_get', 'last_daily_exp_time')


def _int(value, bits=32, signed=True):
    lo = -(1 << (bits-1)) if signed else 0
    hi = (1 << (bits-1))-1 if signed else (1 << bits)-1
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError('identity integer bounds')
    return value


def _u8(value): return _int(value, 8, False)
def _i32(value): return struct.pack('>i', _int(value))


def decode_request(mid, inner, actor):
    if mid not in REQUESTS: return None
    body = request_body(mid, inner)
    if struct.unpack_from('>Q', inner, 16)[0] != actor:
        raise ValueError('identity actor mismatch')
    count = {0xC27: 2, 0xC29: 1, 0xC2B: 1, 0xC4F: 3, 0xC51: 2}[mid]
    if len(body) != count: raise ValueError('identity request size')
    out = {'mid': mid, 'action': {0xC27:'change', 0xC29:'cancel', 0xC2B:'unlock', 0xC4F:'learn', 0xC51:'one_click_upgrade'}[mid]}
    if mid == 0xC27: out.update(identity_id=body[0], identity_index=body[1])
    elif mid == 0xC29: out['identity_id'] = body[0]
    elif mid == 0xC2B: out['identity_index'] = body[0]
    elif mid == 0xC4F: out.update(identity_id=body[0], talent_id=body[1], talent_level=body[2])
    else: out.update(identity_id=body[0], page=body[1])
    return out


def _nodes(nodes, maximum, value=False):
    nodes = list(nodes)
    if len(nodes) > maximum: raise ValueError('identity native node count')
    data = struct.pack('>H', len(nodes))
    for node in nodes:
        if value:
            data += bytes(_u8(node[k]) for k in ('identity_id','talent_id','talent_level')) + _i32(node['value'])
        else:
            keys = ('identity_id','talent_id','talent_level') if maximum == MAX_AUTO_LEARN else ('talent_id','talent_level')
            data += bytes(_u8(node[k]) for k in keys)
    return data


def _identity(record):
    return bytes(_u8(record[k]) for k in ('identity_index','identity_id','identity_state')) + _i32(record['level']) + _i32(record['consume_exp']) + _nodes(record.get('talents', ()), MAX_TALENTS)


def initial(talent_exp, identities, reset_times=0, last_reset_time=0,
            train=(), has_return_auto_learn_exp=0, auto_learn=()):
    """C3C full snapshot. No actor, error, implicit unlock, or generated talents."""
    identities = list(identities)
    if len(identities) > MAX_IDENTITIES: raise ValueError('identity native record count')
    data = b''.join(_i32(talent_exp[k]) for k in EXP_FIELDS)
    data += _i32(reset_times) + _i32(last_reset_time) + _i32(len(identities))
    data += b''.join(_identity(row) for row in identities)
    data += _nodes(train, MAX_TRAIN, True)
    data += struct.pack('>b', _int(has_return_auto_learn_exp, 8, True))
    data += _nodes(auto_learn, MAX_AUTO_LEARN)
    return response(0xC3C, data)


def single(record): return response(0xC3D, _identity(record))
def attributes(values):
    values = list(values)
    if len(values) != ATTR_COUNT: raise ValueError('identity attributes require 97 entries')
    return response(0xC63, b''.join(_i32(x) for x in values))


def change(error=0): return response(0xC28, _i32(error))
def cancel(error=0): return response(0xC2A, _i32(error))
def unlock(identity_index, error=0): return response(0xC2C, _i32(error) + bytes([_u8(identity_index)]))
def learn(identity_id, talent_id, talent_level, error=0):
    return response(0xC50, bytes(map(_u8, (identity_id, talent_id, talent_level))) + _i32(error))
def one_click_upgrade(identity_id, page, error=0):
    return response(0xC52, bytes(map(_u8, (identity_id, page))) + _i32(error))


def failure(command, error):
    if not _int(error): raise ValueError('identity failure requires nonzero error')
    action = command['action']
    if action == 'change': return change(error)
    if action == 'cancel': return cancel(error)
    if action == 'unlock': return unlock(command['identity_index'], error)
    if action == 'learn': return learn(command['identity_id'], command['talent_id'], command['talent_level'], error)
    if action == 'one_click_upgrade': return one_click_upgrade(command['identity_id'], command['page'], error)
    raise ValueError('unknown identity action')


class _Reader:
    def __init__(self, body): self.body=body; self.pos=0
    def read(self, fmt):
        n=struct.calcsize(fmt)
        if self.pos+n>len(self.body): raise ValueError('short identity data')
        out=struct.unpack_from(fmt,self.body,self.pos); self.pos+=n
        return out[0] if len(out)==1 else out
    def nodes(self, maximum, value=False):
        n=self.read('>H')
        if n>maximum: raise ValueError('identity native node count')
        keys=('identity_id','talent_id','talent_level') if value or maximum==MAX_AUTO_LEARN else ('talent_id','talent_level')
        return [dict(zip(keys+ (('value',) if value else ()),self.read('>'+('BBBi' if value else 'B'*len(keys))))) for _ in range(n)]
    def identity(self):
        out=dict(zip(('identity_index','identity_id','identity_state','level','consume_exp'),self.read('>BBBii')))
        out['talents']=self.nodes(MAX_TALENTS); return out


def decode_snapshot(packet):
    if len(packet)<12: raise ValueError('short identity envelope')
    size,mid,selector=struct.unpack_from('>III',packet)
    if size!=len(packet) or mid!=selector or mid not in (0xC3C,0xC3D,0xC63): raise ValueError('identity envelope')
    rd=_Reader(packet[12:])
    if mid==0xC63: out={'attributes':[rd.read('>i') for _ in range(ATTR_COUNT)]}
    elif mid==0xC3D: out=rd.identity()
    else:
        out={'talent_exp':dict(zip(EXP_FIELDS,rd.read('>6i'))), 'reset_times':rd.read('>i'), 'last_reset_time':rd.read('>i')}
        n=rd.read('>i')
        if not 0<=n<=MAX_IDENTITIES: raise ValueError('identity native record count')
        out['identities']=[rd.identity() for _ in range(n)]
        out['train']=rd.nodes(MAX_TRAIN,True)
        out['has_return_auto_learn_exp']=rd.read('>b')
        out['auto_learn']=rd.nodes(MAX_AUTO_LEARN)
    if rd.pos!=len(rd.body): raise ValueError('trailing identity data')
    return out
