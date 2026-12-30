"""Bounded source-only Shenbing SkillData/QS dependency reader.

Caller owns process identity and supplies read-only rd(address, size). This
module has no process APIs, writes, evaluators or native/game/UI calls.
"""
from pathlib import Path
import hashlib,json,struct,time

HERE=Path(__file__).resolve().parent
FUNCTION_OFFSETS={'CostExtraFunc':0xf8,'NeedsCostExtraFunc':0x100,
    'NeedsStatusFunc':0x118,'SelectPositionFunc':0x120,'OnLearnFunc':0x180,
    'PreCastFunc':0x188,'LogicFunc':0x190,'ShowInDynamicFunc':0x198}
MAX_BYTES=8*1024*1024
MAX_ROWS=512
ACTIVE_ROUTER_IDS=(202663011,202663111,202663211,202663311,202664011)


def read_active_cooldowns(rd,base):
    """Use the existing exact World+22A8 reader for the five actual roots."""
    from static.combat.skill_cd_binding_reader import read_skill_cd_bindings
    return read_skill_cd_bindings(rd,base,ACTIVE_ROUTER_IDS)


def load_request():
    request=json.loads((HERE/'active_resource_request.json').read_bytes())
    if request.get('schema')!='original-shenbing-active-request-v1':raise ValueError('Shenbing request schema')
    source=HERE/request['source']['name'];raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=request['source']['sha256']:raise ValueError('Shenbing source catalog changed')
    ids=sorted(request['skill_ids']+request.get('optional_skill_ids',[]))
    if ids!=sorted(set(ids))or not 1<=len(ids)<=128 or any(type(v)is not int or not 0<v<2**31 for v in ids):
        raise ValueError('Shenbing exact original request IDs')
    return request


def read_active_resources(rd,base,*,max_seconds=15.,clock=time.monotonic):
    if type(base)is not int or not base>0 or type(max_seconds)not in(int,float)or not .1<=max_seconds<=20:
        raise ValueError('Bounded module/deadline required')
    request=load_request();started=clock();deadline=started+max_seconds
    remaining=MAX_BYTES;immutable={};atoms={}
    def read(p,n,*,remember=False):
        nonlocal remaining
        if (clock()>deadline or type(p)is not int or not 0x10000<=p<0x800000000000 or
            type(n)is not int or not 0<=n<=65536 or p+n>0x800000000000 or n>remaining):
            raise ValueError('Shenbing read address/8MiB/deadline bound')
        remaining-=n;raw=rd(p,n)
        if type(raw)is not bytes or len(raw)!=n:raise ValueError('Shenbing partial source read')
        if remember:
            key=(p,n)
            if key in immutable and immutable[key]!=raw:raise ValueError('Shenbing immutable source changed')
            immutable[key]=raw
        return raw
    u64=lambda p:struct.unpack('<Q',read(p,8,remember=True))[0]
    u32=lambda p:struct.unpack('<I',read(p,4,remember=True))[0]
    def text(p,limit=512):
        if not p:return None
        if(p,limit)in atoms:return atoms[p,limit]
        raw=b''
        for off in range(0,limit,16):
            part=read(p+off,min(16,limit-off),remember=True);raw+=part
            if b'\0'in part:
                result=raw.split(b'\0',1)[0].decode('utf-8',errors='strict');atoms[p,limit]=result;return result
        raise ValueError('Shenbing unterminated source atom')
    def vector(raw,offset,stride,maximum):
        begin,end,cap=struct.unpack_from('<QQQ',raw,offset)
        if begin==end==cap==0:return 0,0
        if not begin or end<begin or cap<end or(end-begin)%stride or end-begin>maximum*stride or cap-begin>maximum*stride*4:
            raise ValueError('Shenbing source vector bound')
        return begin,(end-begin)//stride
    def scalar_vector(p,offset,floating=False):
        raw=read(p+offset,24,remember=True);b,n=vector(raw,0,4,1024)
        return dict(values=list(struct.unpack('<'+str(n)+('f'if floating else'i'),read(b,n*4,remember=True)))if n else[])
    def expression(p):
        if not p:return dict(pointer='0x0',frames=[],null=True)
        raw=read(p,0x68,remember=True);vt=struct.unpack_from('<Q',raw)[0]
        if vt!=base+0x556fbf8-0x400000:raise ValueError('Original QSCompiledExpression vtable mismatch')
        begin,n=vector(raw,0x50,0x30,128);frames=[]
        for index in range(n):
            fr=read(begin+index*0x30,0x30,remember=True);frame=dict(index=index,raw=fr.hex())
            for label,offset in(('conditions',0),('operations',0x18)):
                b,count=vector(fr,offset,0x28,512);cells=[]
                for i in range(count):
                    cell=read(b+i*0x28,0x28,remember=True);arguments,nargs=vector(cell,0x10,0x10,64);args=[]
                    for k in range(nargs):
                        arg=read(arguments+k*16,16,remember=True);flag,value=struct.unpack('<QQ',arg)
                        args.append(dict(index=k,flag=flag,value=text(value),raw=arg.hex()))
                    cells.append(dict(index=i,operation_name=text(struct.unpack_from('<Q',cell)[0],128),
                        arguments=args,raw=cell.hex(),word8=struct.unpack_from('<I',cell,8)[0],word12=struct.unpack_from('<I',cell,12)[0]))
                frame[label]=cells
            frames.append(frame)
        return dict(pointer=hex(p),vtable=hex(vt),class_name='.?AVQSCompiledExpression@@',
                    header=raw.hex(),frames=frames,null=False)
    world=u64(base+0x6ae5058);manager=u64(world+0x190)if world else 0
    if not manager:raise ValueError('Original SkillData manager missing')
    buckets=u64(manager+0x98);bucket_count=u32(manager+0xa0)
    if not buckets or not 1<=bucket_count<=1000000:raise ValueError('SkillData exact hash bound')
    node_cache={};heads={};sources={}
    def lookup(sid):
        bucket=sid%bucket_count;head=u64(buckets+bucket*8)
        if bucket in heads and heads[bucket]!=head:raise ValueError('SkillData bucket changed')
        heads[bucket]=head;node=head;seen=set()
        while node:
            if node in seen or len(seen)>=128:raise ValueError('SkillData exact chain cyclic/bounded')
            seen.add(node)
            if node not in node_cache:node_cache[node]=read(node,24,remember=True)
            key,pointer,nxt=struct.unpack('<I4xQQ',node_cache[node])
            if key==sid:sources[sid]=node;return pointer
            node=nxt
        return 0
    requested=sorted(set(request['skill_ids']+request.get('optional_skill_ids',[])))
    todo=[(sid,0,None)for sid in requested];done=set();rows=[];missing=[];errors=[];edges=[]
    while todo:
        sid,depth,parent=todo.pop(0)
        if sid in done:continue
        if len(done)>=MAX_ROWS:raise ValueError('Shenbing512 dependency definitions bound')
        done.add(sid);pointer=lookup(sid)
        if not pointer:missing.append(sid);continue
        raw=read(pointer,0x238,remember=True);words=list(struct.unpack_from('<32I',raw))
        if words[0]!=sid:raise ValueError('Shenbing FullSkill key/definition mismatch')
        i32=lambda off:struct.unpack_from('<i',raw,off)[0]
        f32=lambda off:struct.unpack_from('<f',raw,off)[0]
        row=dict(id=sid,definition=hex(pointer),words=words,group_at8=words[2],byte_at28=raw[0x28],
            subSkills=scalar_vector(pointer,0x80),behaviorID=struct.unpack_from('<I',raw,0x1a0)[0],
            costMP=i32(0xf4),cdCheckType=i32(0x128),cdLength=f32(0x12c),noCDCount=i32(0x130),
            gcdGroups=scalar_vector(pointer,0x138),gcdLengths=scalar_vector(pointer,0x150,True),gcdFactors=scalar_vector(pointer,0x168,True),
            selection=dict(cooperatorType=i32(0xb0),refPoint=i32(0xb4),method=i32(0xb8),connectivity=i32(0xbc),
                modelType=i32(0xc0),range=f32(0xd0),identity=i32(0xec),distanceMin=i32(0x108),distanceMax=i32(0x10c)),
            raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),raw_size=len(raw),
            depth=depth,dependency_parent=parent,functions={})
        for name,offset in FUNCTION_OFFSETS.items():
            function=struct.unpack_from('<Q',raw,offset)[0]
            try:row['functions'][name]=expression(function)
            except ValueError as error:
                errors.append(dict(id=sid,function=name,error=str(error)))
                row['functions'][name]=dict(pointer=hex(function),error=str(error))
        children=[(child,'subSkills')for child in row['subSkills']['values']]
        for name,function in row['functions'].items():
            for frame in function.get('frames',[]):
                for op in frame['operations']:
                    if op['operation_name']=='CastSkill':
                        values=[a['value']for a in op['arguments']]
                        if len(values)<3 or not isinstance(values[2],str)or not values[2].isdigit():
                            errors.append(dict(id=sid,function=name,error='CastSkill exact positive numeric child unavailable'));continue
                        children.append((int(values[2]),name+':CastSkill'))
        for child,relation in children:
            if type(child)is not int or not 0<child<2**31:raise ValueError('Invalid original Shenbing child')
            edges.append(dict(parent=sid,child=child,relation=relation))
            if child in done:continue
            if depth>=8:raise ValueError('Shenbing8 dependency depth bound')
            todo.append((child,depth+1,sid))
        rows.append(row)
    # Exact source identity reread, not a mutation-resistant gameplay claim.
    for(p,n),raw in immutable.items():
        if read(p,n)!=raw:raise ValueError('Shenbing source changed during capture')
    return dict(schema='original-shenbing-active-resources-v1',read_only=True,stable=True,truncated=False,
        requested=requested,required_roots=request['skill_ids'],optional_skill_ids=request.get('optional_skill_ids',[]),
        request_source=request['source'],rows=rows,edges=edges,
        missing=sorted(missing),expression_errors=errors,capture_complete=not missing and not errors,
        world=hex(world),manager=hex(manager),bucket_count=bucket_count,scanned=len(node_cache),
        function_offsets=FUNCTION_OFFSETS,read_byte_limit=MAX_BYTES,read_bytes=MAX_BYTES-remaining,
        elapsed_seconds=clock()-started,
        policy='Original source only; callback predicates are not evaluated and dependencies are not learned.')
