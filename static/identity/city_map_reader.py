"""Bounded ReadProcessMemory callback helper; never invoked on import.

Original MapConfig global/stride/SSO match static/dungeons/map_config_reader.py.
Parent performs PID/SHA/creation-time guards and owns the actual read request.
"""
import struct

def read_city_map_config(rd,base,*,byte_limit=2*1024*1024):
    original_rd=rd;used=0
    def bounded(address,size):
        nonlocal used
        if type(size)is not int or not 0<=size<=65536 or used+size>byte_limit:raise ValueError('original city MapConfig byte budget')
        used+=size
        raw=original_rd(address,size)
        if len(raw)!=size:raise ValueError('original city MapConfig partial read')
        return raw
    rd=bounded
    def q(a):return struct.unpack('<Q',rd(a,8))[0]
    table=q(base+0x78d2c70-0x400000)
    if not table:raise ValueError('original MapConfig cache unavailable')
    start,end=q(table+0x20),q(table+0x28);stride=0x1a0
    if not start or end<start or (end-start)%stride or not 1<=(end-start)//stride<=100000:raise ValueError('original MapConfig bounds')
    def text(address):
        raw=rd(address,16);tag=raw[15];length=struct.unpack_from('<I',raw,8)[0]if tag&128 else 15-tag
        if not 0<=length<=512:raise ValueError('original city MapConfig string bounds')
        pointer=struct.unpack_from('<Q',raw)[0]if tag&128 else address
        return rd(pointer,length).decode('utf8')if length else''
    wanted={202618,202587,521731};rows=[]
    for a in range(start,end,stride):
        mid=struct.unpack('<I',rd(a,4))[0]
        if mid not in wanted:continue
        raw=rd(a,stride)
        if any(r['map_id']==mid for r in rows):raise ValueError('original city MapConfig duplicate')
        rows.append(dict(map_id=mid,address=hex(a),name=text(a+8),root_dir=text(a+0x18),config_subdir=text(a+0x28),
            prmt_id=struct.unpack_from('<I',raw,0x38)[0],raw_hex=raw.hex()))
    if q(base+0x78d2c70-0x400000)!=table or(q(table+0x20),q(table+0x28))!=(start,end):
        raise ValueError('original city MapConfig changed during read')
    return dict(read_only=True,table=hex(table),stride=stride,count=(end-start)//stride,rows=rows,
        missing=sorted(wanted-{r['map_id']for r in rows}),stable=True,bytes_read=used)
