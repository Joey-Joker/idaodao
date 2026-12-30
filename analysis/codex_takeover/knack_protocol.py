"""Original KNACK1965..1972 wire codecs. No progression or persistence policy.

Names are native32-byte NUL-terminated fields; wire has a BEu32 byte length
including the sole final NUL. INFO has no actor/error trailer. Active INFO
deco_group_ids are separate from page knack_ids and from the absolute actor
SYNC_DECO1B8 snapshot. Native 3909b70 prints their original field names.
"""
import struct
from skill_protocol import request_body,response

MAX_PAGES=10
MAX_SLOTS=6
MAX_DECO_GROUPS=10
NAME_BYTES=32
REQUESTS=frozenset((0x1965,0x1967,0x1969,0x196b,0x196d,0x196f,0x1971))
_ACTIONS={0x1965:'info',0x1967:'switch',0x1969:'rename',0x196b:'delete',
          0x196d:'select',0x196f:'create',0x1971:'batch_create'}


def _int(v,bits,signed=False):
    lo=-(1<<(bits-1)) if signed else 0
    hi=(1<<(bits-1))-1 if signed else (1<<bits)-1
    if type(v) is not int or not lo<=v<=hi:raise ValueError('integer field bounds')
    return v


def _name(value):
    if not isinstance(value,str):raise ValueError('name must be text')
    raw=value.encode('utf-8')
    if b'\0' in raw or len(raw)>=NAME_BYTES:raise ValueError('native name bounds/NUL')
    return struct.pack('>I',len(raw)+1)+raw+b'\0'


class _Reader:
    def __init__(self,body):self.body=body;self.pos=0
    def read(self,n):
        if self.pos+n>len(self.body):raise ValueError('short KNACK field')
        out=self.body[self.pos:self.pos+n];self.pos+=n;return out
    def u8(self):return self.read(1)[0]
    def i32(self):return struct.unpack('>i',self.read(4))[0]
    def name(self):
        size=struct.unpack('>I',self.read(4))[0]
        if not 1<=size<=NAME_BYTES:raise ValueError('native name length')
        raw=self.read(size)
        if raw[-1:]!=b'\0' or b'\0' in raw[:-1]:raise ValueError('native name terminator')
        return raw[:-1].decode('utf-8')
    def done(self):
        if self.pos!=len(self.body):raise ValueError('trailing KNACK data')


def decode_request(mid,inner,actor):
    """Return action and actual fields; leave semantic page/slot/ID policy to owner.

    Out-of-range u8 page/slot values are retained so the server can return an
    original nonzero-error reply. They must not index a page before validation.
    """
    if mid not in REQUESTS:return None
    body=request_body(mid,inner)
    if struct.unpack_from('>Q',inner,16)[0]!=actor:raise ValueError('KNACK actor mismatch')
    rd=_Reader(body);out={'mid':mid,'action':_ACTIONS[mid]}
    if mid==0x1965:out['query']=rd.i32()
    elif mid in (0x1967,0x196b):out['page']=rd.u8()
    elif mid==0x1969:out.update(page=rd.u8(),name=rd.name())
    elif mid==0x196d:out.update(slot=rd.u8(),knack_id=rd.i32())
    elif mid==0x196f:out.update(is_default=rd.u8(),name=rd.name())
    elif mid==0x1971:
        count=rd.i32()
        if not 0<=count<=MAX_PAGES:raise ValueError('native batch count')
        out['pages']=[{'name':rd.name(),'is_default':rd.u8()} for _ in range(count)]
    rd.done();return out


def _page(page):
    name=_name(page['name']);flag=_int(page['is_default'],8)
    ids=list(page.get('knack_ids',()))
    if len(ids)>MAX_SLOTS:raise ValueError('native page selection count')
    return name+struct.pack('>BB',flag,len(ids))+b''.join(struct.pack('>i',_int(v,32,True)) for v in ids)


def info(active,pages,deco_group_ids=()):
    """INFO activeU8,pageCountU8,pages,BEi32decoGroupCount,BEi32IDs.

    Counts/bounds are native. Checking active<pageCount and uniqueness or
    catalog validity belongs to the authoritative state owner, not this codec.
    """
    active=_int(active,8);pages=list(pages);ids=list(deco_group_ids)
    if len(pages)>MAX_PAGES or len(ids)>MAX_DECO_GROUPS:raise ValueError('native INFO count')
    body=struct.pack('>BB',active,len(pages))+b''.join(_page(p) for p in pages)
    body+=struct.pack('>i',len(ids))+b''.join(struct.pack('>i',_int(v,32,True)) for v in ids)
    return response(0x1966,body)


def switch_page(page,error=0):return response(0x1968,struct.pack('>Bi',_int(page,8),_int(error,32,True)))
def rename_page(page,name,error=0):return response(0x196a,bytes([_int(page,8)])+_name(name)+struct.pack('>i',_int(error,32,True)))
def delete_page(page,error=0):return response(0x196c,struct.pack('>Bi',_int(page,8),_int(error,32,True)))
def select(slot,knack_id,error=0):return response(0x196e,struct.pack('>iBi',_int(error,32,True),_int(slot,8),_int(knack_id,32,True)))
def create_page(error=0):return response(0x1970,struct.pack('>i',_int(error,32,True)))
def batch_create(error=0):return response(0x1972,struct.pack('>i',_int(error,32,True)))


def failure(request,error):
    """Original nonzero-error schemas. Error number must come from owner policy.

    No fabricated error enum is defined here. INFO has no error response field.
    """
    if not _int(error,32,True):raise ValueError('failure requires nonzero error')
    action=request['action']
    if action=='switch':return switch_page(request['page'],error)
    if action=='rename':return rename_page(request['page'],request['name'],error)
    if action=='delete':return delete_page(request['page'],error)
    if action=='select':return select(request['slot'],request['knack_id'],error)
    if action=='create':return create_page(error)
    if action=='batch_create':return batch_create(error)
    raise ValueError('INFO has no original error field')


def decode_info(packet):
    """Strict roundtrip/fixture inspection, not an alternative native dispatch."""
    if len(packet)<12 or struct.unpack_from('>III',packet)!=(len(packet),0x1966,0x1966):raise ValueError('INFO envelope')
    rd=_Reader(packet[12:]);active=rd.u8();count=rd.u8()
    if count>MAX_PAGES:raise ValueError('native page count')
    pages=[]
    for _ in range(count):
        name=rd.name();flag=rd.u8();n=rd.u8()
        if n>MAX_SLOTS:raise ValueError('native page selection count')
        pages.append({'name':name,'is_default':flag,'knack_ids':[rd.i32() for _ in range(n)]})
    n=rd.i32()
    if not 0<=n<=MAX_DECO_GROUPS:raise ValueError('native INFO decorator group count')
    ids=[rd.i32() for _ in range(n)];rd.done()
    return {'active':active,'pages':pages,'deco_group_ids':ids}


# Action-named aliases for small adapters; all call the exact same wire encoders.
switch=switch_page
rename=rename_page
delete=delete_page
create=create_page
