"""Fixed5aa source-derived CastSkill recovery; pure supplied RPM only.

Two fixed parts,<=128 newly read definitions/part,depth<=8,<=1MiB/10s.
Only original declared children/exact CastSkill argument3 integer literals;
never evaluates QS/clientLua,loads resources,grants or executes a skill.
"""
from pathlib import Path
import hashlib,json,re,struct,time
from static.learning.joint_condition_reader import FUNCTION_OFFSETS
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
SOURCE_SESSION='5aa04bf06ca9409c98864b9e1849ac20'
MANIFEST_SHA256='55d7379c367e9528f0456fb7463d98794dd1303c0882981a038f5bc2cef3bd5d'
PARTS=('server','client_prediction')
ROOTS=(61038,61136,1101011,1101021,1105002,1105012,1105013,1106000,1109001,1111001,1118001,1119001,1121090,1122001,1124001,1124002,20182804,20201907)


def load_request():
    raw=(HERE/'common_cast_dependency_manifest.json').read_bytes()
    if len(raw)>8192 or hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA256:raise ValueError('Fixed common CastSkill manifest SHA')
    request=json.loads(raw);ref=request['source'];path=CORE/ref['path'];blob=path.read_bytes()
    if (request.get('schema')!='fixed-source-common-castskill-recovery-v1'or request.get('session')!=SOURCE_SESSION or request.get('roots')!=list(ROOTS)or
        tuple(p['name']for p in request['parts'])!=PARTS or [len(p['roots'])for p in request['parts']]!=[4,14]or
        ref['path']!=f'static/learning/{SOURCE_SESSION}_joint_learning.json'or len(blob)!=ref['bytes']or hashlib.sha256(blob).hexdigest()!=ref['sha256']):raise ValueError('Exact frozen common source required')
    source=json.loads(blob);c=source['conditions']
    if (source.get('session')!=SOURCE_SESSION or source.get('capture_complete')is not True or source.get('read_only')is not True or
        c.get('stable')is not True or c.get('missing')or c.get('expression_errors')or len(c.get('rows',[]))!=61 or
        any(set(r['functions'])!=set(FUNCTION_OFFSETS)for r in c['rows'])):raise ValueError('Complete original61/8QS source required')
    for path,sha in source['sources'].items():
        if Path(path).is_absolute()or'..'in Path(path).parts or hashlib.sha256((CORE/path).read_bytes()).hexdigest()!=sha:raise ValueError('Frozen common source producer changed:'+path)
    existing={r['id']for r in c['rows']};found=set()
    for r in c['rows']:
        for f in r['functions'].values():
            for fr in f['frames']:
                for cell in fr['operations']:
                    v=[a['value']for a in cell['arguments']]
                    if cell['operation_name']=='CastSkill'and len(v)>2 and type(v[2])is str and re.fullmatch('[1-9][0-9]{0,9}',v[2]):found.add(int(v[2]))
    if found-existing!=set(ROOTS):raise ValueError('Exact original CastSkill producer literals changed')
    return request,source


def read_common_casts(rd,base,part,*,clock=time.monotonic):
    if type(part)is not str or part not in PARTS:raise ValueError('Fixed common dependency part required')
    request,source=load_request();roots=next(p['roots']for p in request['parts']if p['name']==part)
    deadline=clock()+10;remaining=960*1024;tracked={};strings={};expressions={}
    def read(p,n):
        nonlocal remaining
        if type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or not 0<=n<=65536 or p+n>0x800000000000 or n>remaining or clock()>deadline:raise ValueError('Common dependency1MiB/10s address budget')
        remaining-=n;raw=rd(p,n)
        if type(raw)is not bytes or len(raw)!=n:raise ValueError('Partial supplied common dependency read')
        if clock()>deadline:raise ValueError('Common dependency10s deadline after read')
        key=(p,n)
        if key in tracked and tracked[key]!=raw:raise ValueError('Immutable common dependency changed')
        tracked[key]=raw;return raw
    q=lambda p:struct.unpack('<Q',read(p,8))[0]
    def text(p,limit=512):
        if not p:return None
        if(p,limit)in strings:return strings[(p,limit)]
        raw=b''
        for i in range(0,limit,16):
            piece=read(p+i,min(16,limit-i));raw+=piece
            if b'\0'in piece:
                value=raw.split(b'\0',1)[0].decode('utf8');strings[(p,limit)]=value;return value
        raise ValueError('Common dependency bounded unterminated source')
    def vec(raw,offset,stride,maximum):
        b,e,c=struct.unpack_from('<QQQ',raw,offset)
        if not b and not e and not c:return 0,0
        if not b or e<b or c<e or(e-b)%stride or e-b>stride*maximum or c-b>stride*maximum*4:raise ValueError('Common dependency vector bounds')
        return b,(e-b)//stride
    def expression(p):
        if not p:return dict(pointer='0x0',null=True,frames=[])
        if p in expressions:return expressions[p]
        raw=read(p,0x68);vt=struct.unpack_from('<Q',raw)[0]
        if vt!=base+0x556fbf8-0x400000:raise ValueError('QSCompiledExpression exact vtable')
        b,n=vec(raw,0x50,0x30,64);frames=[]
        for i in range(n):
            fr=read(b+i*0x30,0x30);frame=dict(index=i,raw=fr.hex())
            for name,off in(('conditions',0),('operations',0x18)):
                at,count=vec(fr,off,0x28,256);cells=[]
                for j in range(count):
                    cell=read(at+j*0x28,0x28);args,argc=vec(cell,0x10,16,64);arguments=[]
                    for k in range(argc):
                        arg=read(args+k*16,16);flag,s=struct.unpack('<QQ',arg);arguments.append(dict(index=k,flag=flag,value=text(s),raw=arg.hex()))
                    cells.append(dict(index=j,operation_name=text(struct.unpack_from('<Q',cell)[0],128),raw=cell.hex(),arguments=arguments,word8=struct.unpack_from('<I',cell,8)[0],word12=struct.unpack_from('<I',cell,12)[0]))
                frame[name]=cells
            frames.append(frame)
        out=dict(pointer=hex(p),null=False,vtable=hex(vt),header=raw.hex(),frames=frames);expressions[p]=out;return out
    world=q(base+0x6ae5058);manager=q(world+0x190)if world else 0
    if not manager:raise ValueError('Static SkillData unavailable')
    buckets=q(manager+0x98);count=struct.unpack('<I',read(manager+0xa0,4))[0]
    if not buckets or not 1<=count<=1000000:raise ValueError('SkillData hash bound')
    expected=source['native_before']
    if world!=expected['world']or manager!=expected['manager']or buckets!=expected['buckets']or count!=expected['bucket_count']:raise ValueError('Exact same original source native resource context required')
    source_rows={r['id']:r for r in source['conditions']['rows']};todo=[(sid,0)for sid in roots];queued=set(roots);done=set();rows=[];missing=[];edges=[];reused=set();nodes={};heads={};unresolved=[]
    def enqueue(parent,sid,depth,kind):
        if type(sid)is not int or not 0<sid<2**31:raise ValueError('Source-derived skill ID bound')
        edges.append(dict(source=parent,target=sid,kind=kind))
        if sid in source_rows:
            old=source_rows[sid];raw=read(int(old['definition'],16),0x238)
            if raw.hex()!=old['raw_hex']:raise ValueError('Original source-reused skill changed')
            reused.add(sid);return
        if sid in queued:return
        if depth>8 or len(queued)>=128:raise ValueError('Common dependency closure128/depth8 bound')
        queued.add(sid);todo.append((sid,depth))
    while todo:
        sid,depth=todo.pop(0)
        if sid in done:continue
        done.add(sid);idx=sid%count;head=q(buckets+idx*8);heads[idx]=head;node=head;seen=set();p=0
        while node:
            if node in seen or len(seen)>=128:raise ValueError('Exact dependency hash cycle/128 bound')
            seen.add(node)
            if node not in nodes:nodes[node]=read(node,24)
            key,pointer,nxt=struct.unpack('<I4xQQ',nodes[node])
            if key==sid:p=pointer;break
            node=nxt
        if not p:missing.append(sid);continue
        raw=read(p,0x238);words=list(struct.unpack_from('<32I',raw))
        if words[0]!=sid:raise ValueError('Exact dependency key/definition mismatch')
        def vector(offset,floating=False):
            a,n=vec(raw,offset,4,1024);data=read(a,n*4)if n else b''
            return dict(values=list(struct.unpack('<'+str(n)+('f'if floating else'i'),data)))
        i=lambda o:struct.unpack_from('<i',raw,o)[0];f=lambda o:struct.unpack_from('<f',raw,o)[0]
        row=dict(id=sid,definition=hex(p),words=words,group_at8=words[2],byte_at28=raw[0x28],behaviorID=struct.unpack_from('<I',raw,0x1a0)[0],
            subSkills=vector(0x80),costMP=i(0xf4),selection=dict(cooperatorType=i(0xb0),refPoint=i(0xb4),method=i(0xb8),connectivity=i(0xbc),modelType=i(0xc0),range=f(0xd0),identity=i(0xec),distanceMin=i(0x108),distanceMax=i(0x10c)),
            cdCheckType=i(0x128),cdLength=f(0x12c),noCDCount=i(0x130),gcdGroups=vector(0x138),gcdLengths=vector(0x150,True),gcdFactors=vector(0x168,True),
            raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),raw_size=len(raw),
            learning_fields=dict(client_skill=raw[0x3c],need_not_learn=raw[0x3d],show_after_learn=raw[0x46],category_id=struct.unpack_from('<I',raw,0x230)[0]))
        row['functions']={name:expression(struct.unpack_from('<Q',raw,off)[0])for name,off in FUNCTION_OFFSETS.items()}
        tail=raw[0x220:0x230];flags=struct.unpack_from('<I',tail,12)[0];pointer=struct.unpack_from('<Q',tail)[0]
        if flags&0x80000000 and not pointer:raise ValueError('Non-null original indirect clientLua string required')
        row.update(client_lua_stage=struct.unpack_from('<I',raw,0x21c)[0],client_lua=dict(flags=flags,raw_hex=tail.hex(),storage='indirect'if flags&0x80000000 else'inline',value=text(pointer,8192)if flags&0x80000000 else tail.split(b'\0',1)[0].decode('utf8')),client_lua_evaluated=False)
        rows.append(row)
        for child in row['subSkills']['values']:enqueue(sid,child,depth+1,'declared_child')
        for name,fn in row['functions'].items():
            for frame in fn['frames']:
                for cell in frame['operations']:
                    if cell['operation_name']!='CastSkill':continue
                    args=[a['value']for a in cell['arguments']]
                    if len(args)>2 and type(args[2])is str and re.fullmatch('[1-9][0-9]{0,9}',args[2]):enqueue(sid,int(args[2]),depth+1,'CastSkill:'+name)
                    else:unresolved.append(dict(id=sid,function=name,operation='CastSkill',arguments=args))
    if q(base+0x6ae5058)!=world or q(world+0x190)!=manager or q(manager+0x98)!=buckets or struct.unpack('<I',read(manager+0xa0,4))[0]!=count:raise ValueError('Dependency resource context changed')
    for(p,n),raw in list(tracked.items()):
        if read(p,n)!=raw:raise ValueError('Immutable dependency metadata/source changed after read')
    return dict(schema='original-source-derived-common-cast-dependencies-v1',read_only=True,stable=True,truncated=False,part=part,
        source_session=SOURCE_SESSION,manifest_sha256=MANIFEST_SHA256,roots=roots,requested=sorted(done),rows=rows,missing=sorted(missing),source_reused_ids=sorted(reused),edges=edges,
        unresolved_symbolic_targets=unresolved,function_offsets=FUNCTION_OFFSETS,read_bytes=960*1024-remaining,read_byte_limit=960*1024,
        client_lua_evaluated=False,resource_loading=False,native_calls=False,process_writes=False,
        policy='Original source-bound metadata only;no child permission/grant/evaluation/trajectory.')
