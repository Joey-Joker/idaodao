"""Bounded supplied-RPM reader for exact original Shenbing decorator effects.

No process API, code evaluation, UI operation, native call, mutation or discovery.
The owning observer supplies rd(address,count) and its verified module base.
"""
import hashlib,struct,time

IDS=(251021110,251021111,251021120,251021121,251021123,251021124,
     251021137,251021138,251021139,251021140,251021141,251021142,
     251021143,251021144,251021145,251021146,251021147,251021148,
     251023017,251023018)
FUNCTIONS=dict(NeedsCostExtra=0xb0,NeedsStatus=0xc8,PreCast=0x120,Logic=0x128)

def read_advanced_decos(rd,base,*,max_seconds=10,clock=time.monotonic):
    if type(base)is not int or base<=0 or not 0<max_seconds<=10:raise ValueError('bounded base/deadline required')
    deadline=clock()+max_seconds;used=0;limit=2*1024*1024;immutable={};terms=0
    def read(p,n):
        nonlocal used
        if (type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or
            not 0<=n<=65536 or used+n>limit or clock()>deadline):raise ValueError('deco address/2MiB/10second bound')
        data=rd(p,n);used+=n
        if type(data)is not bytes or len(data)!=n:raise ValueError('partial supplied deco read')
        return data
    def fixed(p,n):
        key=p,n
        if key not in immutable:immutable[key]=read(p,n)
        return immutable[key]
    q=lambda p:struct.unpack('<Q',read(p,8))[0]
    world=q(base+0x6ae5058);table=q(world+0x198)if world else 0
    if not table:raise ValueError('original decorator table unavailable')
    header=read(table+0x78,24);begin,end,cap=struct.unpack('<QQQ',header)
    if not begin or end<begin or cap<end or (end-begin)%0x158 or (end-begin)//0x158>200000:raise ValueError('deco table vector bounds')
    wanted=set(IDS);selected={}
    for p in range(begin,end,0x158):
        sid=struct.unpack('<i',read(p,4))[0]
        if sid in wanted:
            if sid in selected:raise ValueError('duplicate original decorator ID')
            selected[sid]=(p,read(p,0x158))
    def vec(raw,off,stride,maximum):
        b,e,c=struct.unpack_from('<QQQ',raw,off)
        if not b and not e and not c:return b,0
        if not b or e<b or c<e or(e-b)%stride or e-b>stride*maximum:raise ValueError('deco operand vector bounds')
        return b,(e-b)//stride
    def string(p,maximum=512):
        if not p:return None
        data=b''
        for i in range(0,maximum,16):
            part=fixed(p+i,min(16,maximum-i));data+=part
            if b'\0'in part:return data.split(b'\0',1)[0].decode('utf8')
        raise ValueError('bounded deco string unterminated')
    def integers(raw,off):
        p,n=vec(raw,off,4,1024)
        return list(struct.unpack('<'+str(n)+'i',fixed(p,n*4)))if n else []
    def strings(raw,off):
        p,n=vec(raw,off,16,1024);result=[]
        for i in range(n):
            value=fixed(p+i*16,16)
            if value[15]&128:
                at,size=struct.unpack_from('<QI',value)
                if size>512:raise ValueError('deco eastl string bounds')
                result.append(fixed(at,size).decode('utf8'))
            else:
                size=15-value[15]
                if size>15:raise ValueError('deco eastl small string bounds')
                result.append(value[:size].decode('utf8'))
        return result
    def expression(p):
        nonlocal terms
        if not p:return dict(null=True,frames=[])
        raw=fixed(p,0x68);vt=struct.unpack_from('<Q',raw)[0]
        if vt!=base+0x556fbf8-0x400000:raise ValueError('deco exact QSCompiledExpression vtable mismatch')
        b,n=vec(raw,0x50,0x30,128);frames=[]
        for i in range(n):
            fr=fixed(b+i*0x30,0x30);frame=dict(index=i)
            for name,offset in (('conditions',0),('operations',0x18)):
                c,count=vec(fr,offset,0x28,256);cells=[]
                for j in range(count):
                    terms+=1
                    if terms>8192:raise ValueError('deco QS8192 term bound')
                    cell=fixed(c+j*0x28,0x28);args,argc=vec(cell,0x10,0x10,64);arguments=[]
                    for k in range(argc):
                        arg=fixed(args+k*16,16);flag,ptr=struct.unpack('<QQ',arg)
                        arguments.append(dict(index=k,flag=flag,value=string(ptr),raw=arg.hex()))
                    cells.append(dict(index=j,operation_name=string(struct.unpack_from('<Q',cell)[0],128),arguments=arguments,raw=cell.hex()))
                frame[name]=cells
            frames.append(frame)
        return dict(null=False,header=raw.hex(),pointer=hex(p),vtable=hex(vt),frames=frames)
    rows=[];errors=[]
    for sid,(p,raw)in sorted(selected.items()):
        i=lambda off:struct.unpack_from('<i',raw,off)[0]
        f=lambda off:struct.unpack_from('<f',raw,off)[0]
        row=dict(id=sid,group_id=i(4),priority=i(0x20),fields=integers(raw,0x28),type=i(0x40),scope=i(0x44),
            source_categories=integers(raw,8),level_group_ids=strings(raw,0x48),skill_categories=integers(raw,0x78),
            appended_categories=integers(raw,0x140),cast_length=f(0x90),life_damage_value=f(0x94),
            life_damage_factor=f(0x98),life_damage_param=f(0x9c),raw=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),functions={})
        for name,off in FUNCTIONS.items():
            at=struct.unpack_from('<Q',raw,off)[0]
            try:row['functions'][name]=expression(at)
            except (ValueError,UnicodeError)as error:
                row['functions'][name]=dict(pointer=hex(at),error=str(error));errors.append(dict(id=sid,function=name,error=str(error)))
        rows.append(row)
    if read(table+0x78,24)!=header or q(base+0x6ae5058)!=world or q(world+0x198)!=table:raise ValueError('deco table scope changed')
    for sid,(p,raw)in selected.items():
        if read(p,len(raw))!=raw:raise ValueError('selected deco row changed')
    for(p,n),raw in immutable.items():
        if read(p,n)!=raw:raise ValueError('selected deco operands changed')
    dispatch={};dispatch_error=None
    # 370BC52..370BCFF: native map root691CF50, node key+20/callback+28.
    # Retain pointers only; the observer never calls these functions.
    try:
        root=q(base+0x691cf50-0x400000);todo=[root]if root else [];seen=set()
        while todo:
            p=todo.pop()
            if p in seen:raise ValueError('deco field dispatch cycle')
            if len(seen)>=256:raise ValueError('deco field dispatch256 bound')
            seen.add(p);raw=fixed(p,0x30);left,right=struct.unpack_from('<QQ',raw)
            key=struct.unpack_from('<i',raw,0x20)[0];fn=struct.unpack_from('<Q',raw,0x28)[0]
            if not 0<=key<128 or key in dispatch:raise ValueError('deco field dispatch key')
            dispatch[key]=dict(pointer=hex(fn),module_va=hex(fn-base+0x400000)if fn else None)
            if left:todo.append(left)
            if right:todo.append(right)
        for p in seen:
            if read(p,0x30)!=immutable[p,0x30]:raise ValueError('deco field dispatch changed')
        if q(base+0x691cf50-0x400000)!=root:raise ValueError('deco field dispatch root changed')
    except (ValueError,struct.error)as error:dispatch_error=str(error)
    return dict(schema='original-shenbing-advanced-decos-v1',read_only=True,requested=list(IDS),rows=rows,
        missing=sorted(wanted-set(selected)),expression_errors=errors,stable=True,truncated=False,
        table_rows=(end-begin)//0x158,used_bytes=used,read_byte_limit=limit,function_offsets=FUNCTIONS,
        field_dispatch=dispatch,field_dispatch_error=dispatch_error,
        semantics=dict(scope1_targets='row+78 SkillCategory vector, not +48 strings',appended_categories='row+140',float_fields='90/94/98/9C'))
