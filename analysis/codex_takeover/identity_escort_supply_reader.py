"""Exact two-item resource reader using a supplied, already owned RPM callback.

No process discovery, attach, target calls, hooks, writes or file access. The
owner must fence PID/build/session before and after this synchronous read.
Offsets match the retained NormalItem and stShopItem reflection/readers.
"""
import hashlib,math,struct

ITEM_IDS=(2100103,10301022)
DEFAULT_BYTE_LIMIT=96*1024*1024
SCHEMA='original-escort-supply-resources-rpm-v1'

def read_escort_supplies(rd,base,*,byte_limit=DEFAULT_BYTE_LIMIT):
    """Return raw two NormalItems and ALL shelves for exactly these item IDs.

    Scans table230/stride6E8 and558/stride2A0 completely, retaining no foreign
    rows. Null string pointers remain None; no price/currency/source is inferred.
    Default96MiB covers both current tables and bounded strings/heap vectors.
    """
    if not callable(rd)or type(base)is not int or not 0x10000<=base<0x800000000000:raise ValueError('escort supplied RPM/base required')
    if type(byte_limit)is not int or not 4096<=byte_limit<=256*1024*1024:raise ValueError('escort resource byte budget')
    left=byte_limit;calls=0
    def address(p,n):
        if type(p)is not int or type(n)is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or p+n>0x800000000000:raise ValueError('escort read address/size bound')
    def read(p,n):
        nonlocal left,calls
        address(p,n)
        if n>left:raise ValueError('escort resource byte budget exhausted')
        left-=n;calls+=1;raw=rd(p,n)
        if type(raw)not in(bytes,bytearray)or len(raw)!=n:raise ValueError('short escort resource read')
        return bytes(raw)
    def u64(p):return struct.unpack('<Q',read(p,8))[0]
    def string(p):
        if p==0:return None
        out=bytearray()
        for offset in range(0,8192,16):
            part=read(p+offset,16);out+=part
            if b'\0'in part:return bytes(out).split(b'\0',1)[0].decode('utf8','strict')
        raise ValueError('escort resource string bound')
    def sso(raw,off):
        tag=raw[off+15];n=struct.unpack_from('<I',raw,off+8)[0]if tag&128 else 15-tag
        if not 0<=n<=4096:raise ValueError('escort resource SSO bound')
        if tag&128:
            p=struct.unpack_from('<Q',raw,off)[0]
            value=read(p,n)if n else b''
        else:value=raw[off:off+n]
        return value.decode('utf8','strict')
    def vector(raw,off,fmt='i'):
        a,b,cap=struct.unpack_from('<QQQ',raw,off);n=b-a
        if n<0 or n%4 or n>16384 or b>cap:raise ValueError('escort resource vector bound')
        values=list(struct.unpack('<'+str(n//4)+fmt,read(a,n)))if n else[]
        if fmt=='f'and any(not math.isfinite(v)for v in values):raise ValueError('escort nonfinite resource vector')
        return values
    global_world=base+0x6ee5058-0x400000
    world=u64(global_world)
    address(world,1)
    tables=[]
    def table(offset,stride):
        manager=u64(world+offset);address(manager,1)
        header=read(manager+0x78,24);begin,end,cap=struct.unpack('<QQQ',header);size=end-begin
        if size<0 or size%stride or cap<end or not 1<=size//stride<=100000 or size>left:raise ValueError('escort original table bounds/budget')
        address(begin,1);address(end-1,1)
        row=dict(source_table=offset,stride=stride,total=size//stride,table=hex(manager),begin=hex(begin),header_raw=header.hex(),rows=[])
        tables.append((offset,manager,header));return row,begin
    def blocks(begin,n,stride):
        step=65536//stride
        for first in range(0,n,step):
            block=read(begin+first*stride,min(step,n-first)*stride)
            for off in range(0,len(block),stride):yield first+off//stride,block[off:off+stride]
    normal,begin=table(0x230,0x6e8);seen=set()
    for index,raw in blocks(begin,normal['total'],normal['stride']):
        tid=struct.unpack_from('<I',raw)[0]
        if tid not in ITEM_IDS:continue
        if tid in seen:raise ValueError('escort duplicate normal item ID')
        seen.add(tid);i=lambda off:struct.unpack_from('<i',raw,off)[0];p=lambda off:struct.unpack_from('<Q',raw,off)[0]
        cooldown=struct.unpack_from('<f',raw,0x150)[0]
        if not math.isfinite(cooldown):raise ValueError('escort nonfinite original cooldown')
        normal['rows'].append(dict(template_id=tid,index=index,name=string(p(8)),explain=string(p(0x4d0)),
            other_effect=string(p(0xd8)),use_condition=string(p(0xc0)),use_condition_fail_tip=string(p(0xc8)),
            level_min=i(0x18),level_max=i(0x1c),binding=i(0x98),trade_bound=raw[0x9c],use_num=i(0xbc),
            preprocess_type=i(0xd0),skill_effect=i(0xf0),extra_effect_type=i(0xf8),cooldown_ms_raw=cooldown,
            stack_limit=i(0x280),ext_param_type=i(0x284),type_param=i(0x288),raw=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest()))
    normal.update(requested=list(ITEM_IDS),missing=sorted(set(ITEM_IDS)-seen),complete_target_scan=True)
    shelves,begin=table(0x558,0x2a0);seen=set()
    for index,raw in blocks(begin,shelves['total'],shelves['stride']):
        sid,tid=struct.unpack_from('<II',raw)
        if tid not in ITEM_IDS:continue
        if sid in seen:raise ValueError('escort duplicate shelf ID')
        seen.add(sid);i=lambda off:struct.unpack_from('<i',raw,off)[0];p=lambda off:struct.unpack_from('<Q',raw,off)[0]
        costs=[dict(money_type=i(o),cost_param1=i(o+4),price_param1=vector(raw,o+8),cost_range=i(o+0x20),cost_param2=vector(raw,o+0x28))for o in(0x10,0x50,0x90)]
        weight=struct.unpack_from('<f',raw,0x1b4)[0]
        if not math.isfinite(weight):raise ValueError('escort nonfinite shelf weight')
        source=dict(shelf_id=sid,item_id=tid,teji=[i(8),i(12)],shop_ids=vector(raw,0x208),costs=costs,
            add_stock_money_type=i(0xd0),add_stock_cost_param1=i(0xd4),show_condition=string(p(0xd8)),buy_condition=string(p(0xe0)),
            time_limit_condition=i(0xe8),buy_condition_tips=string(p(0xf8)),confirm_condition=string(p(0x108)),confirm_description=string(p(0x110)),
            bound=raw[0x120],default_buy_num=i(0x124),max_buy_num=i(0x128),limited=raw[0x12c],
            refresh_start=sso(raw,0x130),refresh_end=sso(raw,0x140),refresh_mode=i(0x150),refresh_parameter=sso(raw,0x158),
            init_num=i(0x168),refresh_min=i(0x16c),refresh_max=i(0x170),inventory_max=i(0x174),
            personal_limit=i(0x190),combine_limit=raw[0x194],combine_limit_cfg=i(0x198),personal_inventory_max=i(0x19c),
            group_id=i(0x1b0),random_weight=weight,reference_price=raw[0x1b8],pack_num=i(0x1bc),
            family_stock=vector(raw,0x1c0),suit_subitems=vector(raw,0x1d8),bond_price=vector(raw,0x1f0,'f'),labels=vector(raw,0x220),
            sort_order=i(0x23c),name=sso(raw,0x250),discount_tip=sso(raw,0x260),levelup_tip=sso(raw,0x270),sale_end=sso(raw,0x280))
        shelves['rows'].append(dict(index=index,source=source,raw=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest()))
    found={r['source']['item_id']for r in shelves['rows']}
    shelves.update(requested=list(ITEM_IDS),missing=sorted(set(ITEM_IDS)-found),complete_target_scan=True)
    # Both table headers are rechecked AFTER all target heap reads and scans.
    if u64(global_world)!=world:raise ValueError('escort original world changed')
    for offset,manager,header in tables:
        if u64(world+offset)!=manager or read(manager+0x78,24)!=header:raise ValueError('escort original table changed')
    return dict(schema=SCHEMA,read_only=True,requested=list(ITEM_IDS),world=hex(world),normal_items=normal,shelves=shelves,
        bytes_read=byte_limit-left,read_calls=calls,byte_limit=byte_limit,currency_conversion_inferred=False)
