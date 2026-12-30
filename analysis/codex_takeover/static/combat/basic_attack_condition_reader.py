"""Fixed18+1 source-bound basic batches; original8 QS slots and clientLua tail.
Pure supplied-rd only; no process calls,evaluation,UI reads or resource loading.
Typed parser reused from original tiger_tail_condition_reader; immutable bytes
including source strings are rechecked within outer1MiB/10s hard RPM budget.
"""
from pathlib import Path
import hashlib,json,struct,time
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
MANIFEST_SHA256='302c4af16d22ad1829fc5beaa5dcab110ff347552950f72dd5fedb26e9b5ac10'
BATCHES=('legacy_basics','wudu_precast')
LEGACY_IDS=(18101001,18101101,18101301,18101401,16105001,16105101,16105201,16105301,15306001,15306101,15306201,13118001,13118101,13118201,13118401,13118301,13118501,14119001)
FUNCTION_OFFSETS={'CostExtraFunc':0xf8,'NeedsCostExtraFunc':0x100,'NeedsStatusFunc':0x118,'SelectPositionFunc':0x120,
                  'OnLearnFunc':0x180,'PreCastFunc':0x188,'LogicFunc':0x190,'ShowInDynamicFunc':0x198}


def load_manifest():
    raw=(HERE/'basic_attack_condition_manifest.json').read_bytes()
    if len(raw)>131072 or hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA256:raise ValueError('Frozen basic manifest SHA mismatch')
    m=json.loads(raw)
    if m.get('schema')!='fixed-original-basic-attack-conditions-v1'or m.get('read_only')is not True or tuple(b['name']for b in m['batches'])!=BATCHES:raise ValueError('Exact basic manifest required')
    if [len(b['skill_ids'])for b in m['batches']]!=[18,1]or len(m['definitions'])!=19:raise ValueError('Exact18+1 original basic scope required')
    if m['batches'][0]['skill_ids']!=list(LEGACY_IDS)or m['batches'][1]['skill_ids']!=[17100001]:raise ValueError('Fixed basic skill IDs required')
    for source in m['sources']:
        blob=(CORE/source['path']).read_bytes()
        if len(blob)!=source['bytes']or hashlib.sha256(blob).hexdigest()!=source['sha256']:raise ValueError('Basic source changed:'+source['path'])
    return m


def read_basic_conditions(rd,base,batch,*,max_seconds=10,clock=time.monotonic):
    manifest=load_manifest()
    if type(batch)is not str or batch not in BATCHES:raise ValueError('Fixed basic batch enum required')
    selected=next(b for b in manifest['batches']if b['name']==batch);SKILL_IDS=tuple(selected['skill_ids'])
    if type(base)is not int or base<=0:raise ValueError('module base required')
    if type(max_seconds)not in(int,float) or not .1<=max_seconds<=10:raise ValueError('bounded read deadline')
    # Reserve64KiB for the wrapper's owner/Portal/code guards inside its1MiB
    # total read limit. No full hash scan or full bucket-array read is needed.
    deadline=clock()+max_seconds;remaining=960*1024;atoms={};tracked={};expressions={}
    def read(p,n):
        nonlocal remaining
        if clock()>deadline:raise ValueError('Basic condition read deadline')
        if type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or not 0<=n<=65536 or n>remaining:raise ValueError('Basic read byte/address bounds')
        remaining-=n;out=rd(p,n)
        if type(out)is not bytes or len(out)!=n:raise ValueError('short supplied read')
        key=(p,n)
        if key in tracked and tracked[key]!=out:raise ValueError('Immutable basic resource changed while reading')
        tracked[key]=out
        return out
    def u64(p):return struct.unpack('<Q',read(p,8))[0]
    def u32(p):return struct.unpack('<I',read(p,4))[0]
    def text(p,limit=512):
        if not p:return None
        if (p,limit)in atoms:return atoms[(p,limit)]
        raw=b''
        for off in range(0,limit,16):
            part=read(p+off,min(16,limit-off));raw+=part
            if b'\0'in part:
                value=raw.split(b'\0',1)[0].decode('utf-8',errors='strict');atoms[(p,limit)]=value;return value
        raise ValueError('unterminated bounded source atom')
    def vec(raw,off,stride,maximum):
        b,e,c=struct.unpack_from('<QQQ',raw,off)
        if not b and not e and not c:return b,0
        if not b or e<b or c<e or (e-b)%stride or e-b>stride*maximum or c-b>stride*maximum*4:raise ValueError('QS vector bounds')
        return b,(e-b)//stride
    def expression(p):
        if not p:return {'pointer':'0x0','frames':[],'null':True}
        if p in expressions:return expressions[p]
        raw=read(p,0x68);vt=struct.unpack_from('<Q',raw)[0]
        if vt!=base+0x556fbf8-0x400000:raise ValueError('QSCompiledExpression exact vtable mismatch')
        first,n=vec(raw,0x50,0x30,64);frames=[]
        for i in range(n):
            fr=read(first+i*0x30,0x30);frame={'index':i,'raw':fr.hex()}
            for label,off in (('conditions',0),('operations',0x18)):
                b,count=vec(fr,off,0x28,256);cells=[]
                for j in range(count):
                    cell=read(b+j*0x28,0x28);args,argc=vec(cell,0x10,0x10,64);arguments=[]
                    for k in range(argc):
                        arg=read(args+k*16,16);flag,s=struct.unpack('<QQ',arg)
                        arguments.append(dict(index=k,flag=flag,value=text(s),raw=arg.hex()))
                    cells.append(dict(index=j,operation_name=text(struct.unpack_from('<Q',cell)[0],128),
                        raw=cell.hex(),arguments=arguments,word8=struct.unpack_from('<I',cell,8)[0],word12=struct.unpack_from('<I',cell,12)[0]))
                frame[label]=cells
            frames.append(frame)
        result=dict(pointer=hex(p),vtable=hex(vt),class_name='.?AVQSCompiledExpression@@',header=raw.hex(),frames=frames,null=False)
        expressions[p]=result;return result
    # No target calls: original singleton pointer and existing hash walk only.
    world=u64(base+0x6ae5058);manager=u64(world+0x190) if world else 0
    if not manager:raise ValueError('SkillData manager unavailable')
    header=(u64(manager+0x98),u32(manager+0xa0));buckets,count=header
    if not buckets or not 1<=count<=1000000:raise ValueError('SkillData hash header bounds')
    # Original chain:49E7220->8D4050->7DA420->729AD0 signextends the int32 key;
    # 8D409E->78EA80->6A9B00 takes unsigned hash%u32count. All our IDs>0.
    # 91FAF0 walks+10;7F52A0->7242D0 compares node's first int32;return+8.
    got={};missing=[];node_cache={};heads={};node_sources={}
    def skill_vec(address,off,floating=False):
        raw=read(address+off,24);b,n=vec(raw,0,4,1024)
        return {'values':list(struct.unpack('<'+str(n)+('f'if floating else 'i'),read(b,n*4)))if n else []}
    for sid in SKILL_IDS:
        bucket_index=sid%count;head=u64(buckets+bucket_index*8)
        if bucket_index in heads and heads[bucket_index]!=head:raise ValueError('Exact bucket head changed')
        heads[bucket_index]=head;node=head;seen=set();definition=0
        while node:
            if node in seen or len(seen)>=128:raise ValueError('Exact SkillData chain cyclic/over128')
            seen.add(node)
            if node not in node_cache:node_cache[node]=read(node,24)
            raw=node_cache[node];key,pointer,next_node=struct.unpack('<I4xQQ',raw)
            if key==sid:definition=pointer;node_sources[sid]=node;break
            node=next_node
        if not definition:missing.append(sid);continue
        raw=read(definition,0x238);words=list(struct.unpack_from('<32I',raw))
        if words[0]!=sid:raise ValueError('Exact SkillData key/record ID mismatch')
        i32=lambda off:struct.unpack_from('<i',raw,off)[0]
        f32=lambda off:struct.unpack_from('<f',raw,off)[0]
        ptr=lambda off:hex(struct.unpack_from('<Q',raw,off)[0])
        got[sid]={'id':sid,'definition':hex(definition),'words':words,'group_at8':words[2],
            'byte_at28':raw[0x28],'subSkills':skill_vec(definition,0x80),
            'behaviorID':struct.unpack_from('<I',raw,0x1a0)[0],'costMP':i32(0xf4),
            'logicFunction':ptr(0x190),'preCastFunction':ptr(0x188),
            'selection':{'cooperatorType':i32(0xb0),'refPoint':i32(0xb4),'method':i32(0xb8),
                'connectivity':i32(0xbc),'modelType':i32(0xc0),'range':f32(0xd0),'identity':i32(0xec),
                'distanceMin':i32(0x108),'distanceMax':i32(0x10c)},
            'cdCheckType':i32(0x128),'cdLength':f32(0x12c),'noCDCount':i32(0x130),
            'gcdGroups':skill_vec(definition,0x138),'gcdLengths':skill_vec(definition,0x150,True),
            'gcdFactors':skill_vec(definition,0x168,True),'raw_hex':raw.hex(),
            'raw_sha256':hashlib.sha256(raw).hexdigest(),'raw_size':len(raw),
            'lookup':{'bucket_index':bucket_index,'head':hex(head),'node':hex(node_sources[sid])}}
    for sid,row in got.items():
        expected=manifest['definitions'][str(sid)]
        if (row['group_at8']!=expected['group_at8']or row['byte_at28']!=expected['rank_byte']or
            row['behaviorID']!=expected['behavior_id']or row['subSkills']['values']!=expected['declared_children']):raise ValueError('Original basic membership/definition changed:'+str(sid))
    for sid,row in got.items():
        expected=manifest['definitions'][str(sid)]
        if row['words'][30]!=expected['cast_group_type']or (row['logicFunction']=='0x0')is not expected['original_logic_function_null']:
            raise ValueError('Original basic cast-group/LogicFunc changed:'+str(sid))
    rows=[];errors=[]
    for sid in SKILL_IDS:
        if sid not in got:continue
        row=got[sid];raw=bytes.fromhex(row['raw_hex']);address=int(row['definition'],16);functions={}
        if read(address,0x238)!=raw:raise ValueError('SkillData row changed before expression read')
        for name,off in FUNCTION_OFFSETS.items():
            p=struct.unpack_from('<Q',raw,off)[0]
            try:functions[name]=expression(p)
            except (ValueError,UnicodeDecodeError)as exc:raise ValueError('Basic expression '+str(sid)+':'+name+':'+str(exc))from exc
        if read(address,0x238)!=raw:raise ValueError('SkillData row changed after expression read')
        tail=raw[0x21c:0x230];stage=struct.unpack_from('<I',tail)[0];string=tail[4:];flags=struct.unpack_from('<I',string,12)[0]
        if flags&0x80000000:
            pointer=struct.unpack_from('<Q',string)[0];value=text(pointer,8192)
            if pointer==0:raise ValueError('Non-null indirect clientLua string required')
            client=dict(storage='indirect',pointer=hex(pointer),value=value,flags=flags,raw_hex=string.hex())
        else:client=dict(storage='inline',value=string.split(b'\0',1)[0].decode('utf8',errors='strict'),flags=flags,raw_hex=string.hex())
        rows.append(dict(row,functions=functions,client_lua_stage=stage,client_lua=client,client_lua_evaluated=False,learning_fields=dict(client_skill=raw[0x3c],need_not_learn=raw[0x3d],show_after_learn=raw[0x46],category_id=struct.unpack_from('<I',raw,0x230)[0])))
    if u64(base+0x6ae5058)!=world or u64(world+0x190)!=manager or (u64(manager+0x98),u32(manager+0xa0))!=header:raise ValueError('SkillData scope/hash changed')
    for index,head in heads.items():
        if u64(buckets+index*8)!=head:raise ValueError('Exact bucket head changed after read')
    for node,raw in node_cache.items():
        if read(node,24)!=raw:raise ValueError('Exact skill chain changed after read')
    for(p,n),raw in list(tracked.items()):
        if read(p,n)!=raw:raise ValueError('Immutable basic metadata/source changed after read')
    return dict(schema='original-basic-attack-conditions-v1',read_only=True,
        method='supplied_read_only_rd_only',requested=list(SKILL_IDS),missing=missing,
        batch=batch,manifest_sha256=MANIFEST_SHA256,stable=True,truncated=False,scanned=len(node_cache),rows=rows,expression_errors=errors,
        function_offsets=FUNCTION_OFFSETS,remaining_byte_budget=remaining,read_byte_limit=960*1024,
        read_bytes=960*1024-remaining,
        layout_evidence='SkillData singletonRVA6ae5058/world+190/hash+90;reflection49EDC79..49EEC6D;NeedsStatus49EE13D/151/170(size8);QS frames+50 stride30/cells28/args10',
        policy='Source metadata only; no condition evaluation, guessed default child, native call or branch permission.')
