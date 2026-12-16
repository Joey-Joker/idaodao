"""Three fixed supplied-RPM batches; no process APIs or native execution.

Original FullSkill/QS layouts reuse the audited TigerTail/learning readers.
Only exact original buckets are read. New outgoing edges are recorded, never
followed. Aggregate reads include immutable-source rereads within each batch.
"""
from pathlib import Path
import hashlib,json,math,re,struct,time
from static.combat.tiger_tail_condition_reader import FUNCTION_OFFSETS
from static.combat.entry_buff_condition_reader import FUNCTION_OFFSETS as BUFF_FUNCTION_OFFSETS
from static.learning.resource_reader import resource_context
CORE=Path(__file__).resolve().parents[2]
REQUEST=Path(__file__).with_name('special_jump_resource_request.json')
REQUEST_SHA='882b5b828d09ecfc49d77c175f52b93b8ab783c4431ca11ff2efa3e10cba73a6'
BATCHES=('career_skills','jump_sources','switch_buffs')
LIMIT=960*1024


def load_request():
    raw=REQUEST.read_bytes()
    if len(raw)>65536 or hashlib.sha256(raw).hexdigest()!=REQUEST_SHA:raise ValueError('Fixed special-jump manifest SHA changed')
    d=json.loads(raw)
    if d.get('schema')!='fixed-special-jump-resource-requests-v1'or d.get('read_only')is not True or tuple(b['name']for b in d['batches'])!=BATCHES:
        raise ValueError('Fixed special-jump request schema')
    if [len(b['skill_ids'])for b in d['batches']]!=[29,35,0]or [b['buff_ids']for b in d['batches']]!=[[],[],[19014,19015]]:
        raise ValueError('Exact29+35+2 source request')
    for source in d['sources']:
        path=(CORE/source['path']).resolve()
        if CORE.resolve()not in path.parents or hashlib.sha256(path.read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('Preserved request source changed:'+source['path'])
    return d


def read_special_jump_resources(rd,base,batch,*,clock=time.monotonic):
    request=load_request()
    if type(batch)is not str or batch not in BATCHES:raise ValueError('Fixed special-jump batch required')
    if type(base)is not int or not 0x10000<=base<0x800000000000:raise ValueError('Exact module base required')
    spec=next(b for b in request['batches']if b['name']==batch);started=clock();deadline=started+10
    used=0;reserved=0;tracked={};expressions={};strings={};nodes={};terms=0
    def actual(p,n):
        nonlocal used
        if (type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or
            not 0<=n<=65536 or p+n>0x800000000000 or used+n>LIMIT or clock()>deadline):
            raise ValueError('Special-jump address/960KiB/10second guard')
        used+=n;raw=rd(p,n)
        if type(raw)is not bytes or len(raw)!=n:raise ValueError('Partial supplied special-jump read')
        if clock()>deadline:raise ValueError('Special-jump deadline after read')
        return raw
    def read(p,n):
        nonlocal reserved
        if(p,n)in tracked:return tracked[p,n]
        if used+reserved+2*n>LIMIT:raise ValueError('Special-jump immutable reread reserve bound')
        raw=actual(p,n);tracked[p,n]=raw;reserved+=n;return raw
    q=lambda p:struct.unpack('<Q',read(p,8))[0]
    u=lambda p:struct.unpack('<I',read(p,4))[0]
    def vector(raw,off,stride,maximum):
        b,e,c=struct.unpack_from('<QQQ',raw,off)
        if not b and not e and not c:return 0,0
        if not b or e<b or c<e or(e-b)%stride or e-b>stride*maximum or c-b>stride*maximum*4:raise ValueError('Original source vector bounds')
        return b,(e-b)//stride
    def text(p,maximum=512):
        if not p:return None
        if(p,maximum)in strings:return strings[p,maximum]
        raw=b''
        for i in range(0,maximum,16):
            piece=read(p+i,min(16,maximum-i));raw+=piece
            if b'\0'in piece:
                value=raw.split(b'\0',1)[0].decode('utf8');strings[p,maximum]=value;return value
        raise ValueError('Unterminated bounded original atom')
    def expression(p):
        nonlocal terms
        if not p:return dict(pointer='0x0',null=True,frames=[])
        if p in expressions:return expressions[p]
        raw=read(p,0x68);vt=struct.unpack_from('<Q',raw)[0]
        if vt!=base+0x556FBF8-0x400000:raise ValueError('Original QS exact vtable mismatch')
        b,n=vector(raw,0x50,0x30,64);frames=[]
        for i in range(n):
            fr=read(b+i*0x30,0x30);frame=dict(index=i,raw=fr.hex())
            for label,off in(('conditions',0),('operations',0x18)):
                ptr,count=vector(fr,off,0x28,256);cells=[]
                for j in range(count):
                    terms+=1
                    if terms>8192:raise ValueError('Original QS8192 term bound')
                    cell=read(ptr+j*0x28,0x28);args,argc=vector(cell,0x10,16,64);values=[]
                    for k in range(argc):
                        atom=read(args+k*16,16);flag,string=struct.unpack('<QQ',atom)
                        values.append(dict(index=k,flag=flag,value=text(string),raw=atom.hex()))
                    cells.append(dict(index=j,operation_name=text(struct.unpack_from('<Q',cell)[0],128),
                        raw=cell.hex(),word8=struct.unpack_from('<I',cell,8)[0],word12=struct.unpack_from('<I',cell,12)[0],arguments=values))
                frame[label]=cells
            frames.append(frame)
        result=dict(pointer=hex(p),vtable=hex(vt),null=False,header=raw.hex(),frames=frames);expressions[p]=result;return result
    before=resource_context(read,base);world=before['world']
    bm=q(world+0x2F0)
    if not bm:raise ValueError('Original Buff resource manager unavailable')
    bb,bc=q(bm+0x98),u(bm+0xA0)
    if not bb or not 1<=bc<=1000000:raise ValueError('Original Buff hash bounds')
    context=dict(before,buff_manager=bm,buff_buckets=bb,buff_bucket_count=bc)
    def lookup(sid,buckets,count):
        head=q(buckets+8*(sid%count));node=head;seen=set()
        while node:
            if node in seen or len(seen)>=128 or len(nodes)>=4096:raise ValueError('Original exact-bucket cycle/node bound')
            seen.add(node)
            if node not in nodes:nodes[node]=read(node,24)
            key,p,nxt=struct.unpack('<I4xQQ',nodes[node])
            if key==sid:return p,dict(bucket=sid%count,head=hex(head),node=hex(node))
            node=nxt
        return 0,dict(bucket=sid%count,head=hex(head),node=None)
    def skill_vector(raw,off,floating=False):
        b,n=vector(raw,off,4,1024);data=read(b,n*4)if n else b''
        values=list(struct.unpack('<'+str(n)+('f'if floating else'i'),data))if n else []
        if floating and not all(math.isfinite(v)for v in values):raise ValueError('Nonfinite original skill vector')
        return dict(values=values)
    rows=[];missing=[];edges=[];deferred=[]
    all_skills={sid for b in request['batches']for sid in b['skill_ids']}
    for sid in spec['skill_ids']:
        p,loc=lookup(sid,before['buckets'],before['bucket_count'])
        if not p:missing.append(sid);continue
        raw=read(p,0x238);w=list(struct.unpack_from('<32I',raw))
        if w[0]!=sid:raise ValueError('Exact FullSkill key/record mismatch')
        expected=request['expected_prefix'].get(str(sid))
        if expected and (w[2]!=expected['group']or raw[0x28]!=expected['rank']or w[15]&0xffffff!=expected['flags_word15']):
            raise ValueError('Original preserved skill prefix changed:'+str(sid))
        i=lambda off:struct.unpack_from('<i',raw,off)[0]
        f=lambda off:struct.unpack_from('<f',raw,off)[0]
        row=dict(id=sid,definition=hex(p),lookup=loc,words=w,group_at8=w[2],byte_at28=raw[0x28],
            behaviorID=struct.unpack_from('<I',raw,0x1A0)[0],costMP=i(0xF4),subSkills=skill_vector(raw,0x80),
            selection=dict(cooperatorType=i(0xB0),refPoint=i(0xB4),method=i(0xB8),connectivity=i(0xBC),modelType=i(0xC0),
                range=f(0xD0),identity=i(0xEC),distanceMin=i(0x108),distanceMax=i(0x10C)),
            cdCheckType=i(0x128),cdLength=f(0x12C),noCDCount=i(0x130),gcdGroups=skill_vector(raw,0x138),
            gcdLengths=skill_vector(raw,0x150,True),gcdFactors=skill_vector(raw,0x168,True),
            raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),raw_size=len(raw),
            learning_fields=dict(client_skill=raw[0x3C],need_not_learn=raw[0x3D],passive=raw[0x3E],show_after_learn=raw[0x46],category_id=i(0x230)))
        row['functions']={name:expression(struct.unpack_from('<Q',raw,off)[0])for name,off in FUNCTION_OFFSETS.items()}
        tail=raw[0x220:0x230];flags=struct.unpack_from('<I',tail,12)[0];pointer=struct.unpack_from('<Q',tail)[0]
        if flags&0x80000000 and not pointer:raise ValueError('Original indirect client Lua null')
        row.update(client_lua_stage=i(0x21C),client_lua=dict(flags=flags,raw_hex=tail.hex(),storage='indirect'if flags&0x80000000 else'inline',
            value=text(pointer,8192)if flags&0x80000000 else tail.split(b'\0',1)[0].decode('utf8')),client_lua_evaluated=False)
        outgoing=[dict(source=sid,target=x,kind='declared_child')for x in row['subSkills']['values']]
        for name,fn in row['functions'].items():
            for frame in fn['frames']:
                for op in frame['operations']:
                    if op['operation_name']!='CastSkill':continue
                    args=[v['value']for v in op['arguments']]
                    if len(args)>2 and type(args[2])is str and re.fullmatch('[1-9][0-9]{0,9}',args[2]):
                        outgoing.append(dict(source=sid,target=int(args[2]),kind='CastSkill:'+name))
                    else:deferred.append(dict(source=sid,kind='symbolic_CastSkill',arguments=args))
        for edge in outgoing:
            edges.append(edge)
            if type(edge['target'])is not int or not 0<edge['target']<2**31:raise ValueError('Original outgoing ID bound')
            if edge['target']not in all_skills:deferred.append(edge)
        rows.append(row)
    buffs=[];missing_buffs=[]
    for sid in spec['buff_ids']:
        p,loc=lookup(sid,bb,bc)
        if not p:missing_buffs.append(sid);continue
        raw=read(p,0xC0)
        if struct.unpack_from('<I',raw)[0]!=sid:raise ValueError('Exact Buff key/record mismatch')
        categories=skill_vector(raw,0x90)['values']
        buffs.append(dict(id=sid,definition=hex(p),lookup=loc,raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),
            behavior=struct.unpack_from('<I',raw,0x20)[0],group=struct.unpack_from('<i',raw,0x70)[0],
            maxStack=struct.unpack_from('<i',raw,0x78)[0],categories=list(struct.unpack_from('<4i',raw,0x7C)),extra_categories=categories,
            flags={k:raw[v]for k,v in dict(show=0xB0,showSource=0xB1,debuff=0xB2,removable=0xB3,highlight=0xB8).items()},
            functions={name:expression(struct.unpack_from('<Q',raw,off)[0])for name,off in BUFF_FUNCTION_OFFSETS.items()}))
    # Every followed address, including QS atoms and exact hash nodes/heads,
    # is rechecked. Reserved bytes guarantee this cannot be silently omitted.
    for(p,n),raw in tracked.items():
        if actual(p,n)!=raw:raise ValueError('Immutable special-jump resource changed')
    after=resource_context(actual,base)
    aq=lambda p:struct.unpack('<Q',actual(p,8))[0]
    au=lambda p:struct.unpack('<I',actual(p,4))[0]
    after=dict(after,buff_manager=aq(world+0x2F0),buff_buckets=aq(bm+0x98),buff_bucket_count=au(bm+0xA0))
    if context!=after:raise ValueError('Static resource context changed')
    return dict(schema='original-fixed-special-jump-resources-v1',batch=batch,read_only=True,stable=True,truncated=False,
        requested=spec['skill_ids'],requested_buffs=spec['buff_ids'],rows=rows,buff_rows=buffs,missing=missing,missing_buffs=missing_buffs,
        fixed_capture_complete=not missing and not missing_buffs,dependency_closure_complete=False,
        closure_scope='Fixed source-derived requests only;cross-batch completeness must be checked after all three outputs',
        original_edges=edges,deferred_outgoing=deferred,context_before=context,context_after=after,
        scanned_nodes=len(nodes),read_bytes=used,read_byte_limit=LIMIT,elapsed_seconds=clock()-started,
        function_offsets=FUNCTION_OFFSETS,buff_function_offsets=BUFF_FUNCTION_OFFSETS,manifest_sha256=REQUEST_SHA,
        resource_loading=False,native_calls=False,process_writes=False,condition_evaluation=False)
