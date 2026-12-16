"""Native CHESS and CHESS_SCHEME wire codecs, recovered from current DX12.

19FC/3905C20: bag3905780 + boardCount<=9 * board39059B0.
Bag pairs are (count, pieceID), proved by manager getter336E080.
8A18/3B37360: activeIndex i32 + count<=10 * scheme3B36FE0.
No iRet prefix in19FC. These codecs do not grant/unlock any board.
"""
import struct
from skill_protocol import response,request_body

def i32(value):
    if type(value) is not int or not -(1<<31)<=value<(1<<31):raise ValueError('signed native integer')
    return struct.pack('>i',value)
def board(row):
    slots=row['slots']
    if not isinstance(slots,list) or len(slots)>25:raise ValueError('board slot count')
    return i32(row['id'])+b''.join(i32(s) for s in [*slots,*([0]*(25-len(slots)))])
def data(progress):
    bag=progress.get('bag',{});boards=progress.get('boards',[])
    if len(bag)>450 or len(boards)>9:raise ValueError('native chess capacity')
    body=i32(len(bag))+b''.join(i32(v)+i32(int(k)) for k,v in sorted(bag.items(),key=lambda kv:int(kv[0])))
    body+=i32(len(boards))+b''.join(board(row) for row in boards)
    return response(0x19fc,body)
def text(value):
    if not isinstance(value,str) or '\0' in value:raise ValueError('scheme name')
    encoded=value.encode('utf-8')+b'\0'
    if len(encoded)>32:raise ValueError('scheme name capacity')
    return i32(len(encoded))+encoded
def scheme_data(progress):
    schemes=progress.get('schemes',[])
    if len(schemes)>10:raise ValueError('scheme count')
    body=i32(progress.get('active_scheme',0))+i32(len(schemes))
    for row in schemes:
        boards=row.get('boards',[])
        if len(boards)>9:raise ValueError('scheme board count')
        body+=text(row['name'])+i32(len(boards))+b''.join(board(b) for b in boards)
    return response(0x8a18,body)
def read_text(raw,offset=0):
    if len(raw)-offset<4:raise ValueError('short chess scheme name')
    n=struct.unpack_from('>i',raw,offset)[0]
    if not 1<=n<=32 or len(raw)-offset-4<n:raise ValueError('chess scheme name length')
    value=raw[offset+4:offset+4+n]
    if value[-1:]!=b'\0' or b'\0' in value[:-1]:raise ValueError('chess scheme name terminator')
    try:name=value[:-1].decode('utf-8')
    except UnicodeDecodeError as error:raise ValueError('chess scheme name encoding') from error
    return name,offset+4+n

def decode_request(mid,inner,actor):
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('foreign chess request')
    body=request_body(mid,inner)
    sizes={0x19fb:1,0x19fd:2,0x19ff:8,0x1a01:3,0x1a07:3,0x1a09:3,0x8a17:1,0x8a19:1,0x8a1f:1}
    if mid==0x1a03:
        if len(body)<4:raise ValueError('short chess breakdown list')
        count=struct.unpack_from('>i',body)[0]
        if not 0<=count<=30 or len(body)!=4+12*count:raise ValueError('chess breakdown list capacity or length')
        return {'mid':mid,'entries':[list(struct.unpack_from('>iii',body,4+12*i)) for i in range(count)]}
    if mid in (0x8a1b,0x8a1d):
        offset=4 if mid==0x8a1d else 0
        if len(body)<offset:raise ValueError('short chess scheme request')
        name,end=read_text(body,offset)
        if end!=len(body):raise ValueError('trailing chess scheme request')
        row={'mid':mid,'name':name}
        if offset:row['index']=struct.unpack_from('>i',body)[0]
        return row
    if mid not in sizes:return None
    count=sizes[mid]
    if len(body)!=count*4:raise ValueError('chess request length')
    return {'mid':mid,'values':list(struct.unpack('>'+str(count)+'i',body))}
def initial(actor,progress):return [data(progress),scheme_data(progress)]
