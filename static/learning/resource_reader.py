"""Pure exact-bucket static resource RPM;no process/native/game operations.

Fixed45 source-bound roots,only declared<=8-depth children. No full hash scan.
Caller enforces aggregate1MiB/10s and the17 original lookup code guards.
"""
from pathlib import Path
import hashlib,json,struct
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
FIXED_IDS=(1101000,1101010,1101700,1102001,1103200,1105001,1106001,1107001,1107002,1107003,1107004,1107005,1107006,1107007,1107008,1108001,1109400,1109410,1109420,1109430,1109440,1109450,1109460,1109470,1109480,1109490,1109500,1109510,1109520,1113000,1113100,1114001,1119000,1119010,1123001,1200000,1200015,2101001,2102001,2104001,2105001,2106001,2107001,2110001,2120001)
SOURCE_PATHS=('static/feature_resources/SkillExplainCfgClientTable_1_rows.json','static/feature_resources/SkillExplainCfgClientTable_2_rows.json','static/careers/equipment_profiles.json')


def validate_request(request):
    if request.get('schema')!='offline-learning-exact-resource-requests-v1'or request.get('read_only')is not True or request.get('skill_ids')!=list(FIXED_IDS):
        raise ValueError('Fixed45 original learning requests required')
    refs=request.get('sources')
    if type(refs)is not list or tuple(r.get('path')for r in refs)!=SOURCE_PATHS:raise ValueError('Fixed learning source paths required')
    for ref in refs:
        if hashlib.sha256((CORE/ref['path']).read_bytes()).hexdigest()!=ref.get('sha256'):raise ValueError('Learning request source changed')
    return request


def resource_context(rd,base):
    q=lambda p:struct.unpack('<Q',rd(p,8))[0]
    world=q(base+0x6AE5058);manager=q(world+0x190)if world else 0;table=q(world+0x1A8)if world else 0
    if not manager or not table:raise ValueError('Static world/resource managers not loaded')
    buckets=q(manager+0x98);count=struct.unpack('<I',rd(manager+0xA0,4))[0]
    begin,end=struct.unpack('<QQ',rd(table+0x78,16))
    if not buckets or not 1<=count<=1000000:raise ValueError('SkillData hash bounds')
    if end<begin or end-begin>25600000 or(end-begin)%256 or not begin:raise ValueError('SkillClient vector bounds')
    return dict(world=world,manager=manager,buckets=buckets,bucket_count=count,client_table=table,client_begin=begin,client_end=end)


def read_learning_resources(rd,base,request=None):
    request=validate_request(json.loads((HERE/'resource_request.json').read_text(encoding='utf8'))if request is None else request)
    before=resource_context(rd,base);q=lambda p:struct.unpack('<Q',rd(p,8))[0]
    buckets=before['buckets'];count=before['bucket_count'];heads={};nodes={};definitions={};vectors={};rows=[];missing=[];done=set();todo=[(sid,0)for sid in FIXED_IDS]
    def vector(raw,offset,floating=False):
        begin,end,capacity=struct.unpack_from('<QQQ',raw,offset)
        if not begin and not end and not capacity:return dict(values=[])
        if not begin or end<begin or capacity<end or(end-begin)%4 or end-begin>4096 or capacity-begin>16384:raise ValueError('Original skill vector bounds')
        n=(end-begin)//4;data=rd(begin,end-begin)
        if data:vectors[begin]=data
        return dict(values=list(struct.unpack('<'+str(n)+('f'if floating else'i'),data)))
    while todo:
        sid,depth=todo.pop(0)
        if sid in done:continue
        if len(done)>=256:raise ValueError('Learning declared child closure over256')
        done.add(sid);index=sid%count;head=q(buckets+8*index)
        if index in heads and heads[index]!=head:raise ValueError('Skill bucket head changed')
        heads[index]=head;node=head;seen=set();pointer=0
        while node:
            if node in seen or len(seen)>=128:raise ValueError('Skill bucket cycle/over128')
            seen.add(node)
            if node not in nodes:nodes[node]=rd(node,24)
            raw=nodes[node];key,p,next_node=struct.unpack('<I4xQQ',raw)
            if key==sid:pointer=p;break
            node=next_node
        if not pointer:missing.append(sid);continue
        raw=rd(pointer,0x238);definitions[pointer]=raw;words=list(struct.unpack_from('<32I',raw))
        if words[0]!=sid:raise ValueError('Exact learning key/row mismatch')
        i=lambda off:struct.unpack_from('<i',raw,off)[0];f=lambda off:struct.unpack_from('<f',raw,off)[0]
        row=dict(id=sid,definition=hex(pointer),words=words,group_at8=words[2],byte_at28=raw[0x28],
            subSkills=vector(raw,0x80),behaviorID=struct.unpack_from('<I',raw,0x1A0)[0],costMP=i(0xF4),
            logicFunction=hex(struct.unpack_from('<Q',raw,0x190)[0]),preCastFunction=hex(struct.unpack_from('<Q',raw,0x188)[0]),
            selection=dict(cooperatorType=i(0xB0),refPoint=i(0xB4),method=i(0xB8),connectivity=i(0xBC),modelType=i(0xC0),range=f(0xD0),identity=i(0xEC),distanceMin=i(0x108),distanceMax=i(0x10C)),
            cdCheckType=i(0x128),cdLength=f(0x12C),noCDCount=i(0x130),gcdGroups=vector(raw,0x138),gcdLengths=vector(raw,0x150,True),gcdFactors=vector(raw,0x168,True),
            raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),raw_size=len(raw),
            learning_fields=dict(client_skill=raw[0x3C],need_not_learn=raw[0x3D],show_after_learn=raw[0x46],category_id=struct.unpack_from('<I',raw,0x230)[0]))
        rows.append(row)
        if row['subSkills']['values']and depth>=8:raise ValueError('Learning declared child depth over8')
        for child in row['subSkills']['values']:
            if type(child)is not int or not 0<child<2**31:raise ValueError('Original child ID bounds')
            todo.append((child,depth+1))
    wanted=set(FIXED_IDS);ui=[];ui_raw={};heap_names={};client_ids={};seen_ui=set()
    for p in range(before['client_begin'],before['client_end'],256):
        key_raw=rd(p,4);client_ids[p]=key_raw;sid=struct.unpack('<I',key_raw)[0]
        if sid not in wanted:continue
        raw=rd(p,256);ui_raw[p]=raw;words=list(struct.unpack('<64I',raw));name_raw=raw[8:24].split(b'\0')[0]
        if words[0]!=sid or sid in seen_ui:raise ValueError('Original SkillClient key changed/duplicate')
        seen_ui.add(sid)
        if words[5]&0x80000000:
            pointer=struct.unpack_from('<Q',raw,8)[0]
            if not pointer:raise ValueError('Original SkillClient name pointer')
            name_raw=bytearray()
            for index in range(192):
                char=rd(pointer+index,1)[0]
                if char==0:break
                name_raw.append(char)
            else:raise ValueError('Original SkillClient name over192')
            heap_names[pointer]=bytes(name_raw)+b'\0'
        try:name=name_raw.decode('utf8')or None
        except UnicodeDecodeError:name=None
        ui.append(dict(id=sid,name=name,words=words,raw_hex=raw.hex()))
    for pointer,raw in definitions.items():
        if rd(pointer,len(raw))!=raw:raise ValueError('Immutable FullSkill changed')
    for pointer,raw in nodes.items():
        if rd(pointer,24)!=raw:raise ValueError('Exact lookup node changed')
    for index,head in heads.items():
        if q(buckets+8*index)!=head:raise ValueError('Exact bucket head changed after read')
    for pointer,raw in ui_raw.items():
        if rd(pointer,256)!=raw:raise ValueError('Immutable SkillClient row changed')
    for pointer,raw in client_ids.items():
        if rd(pointer,4)!=raw:raise ValueError('Immutable SkillClient index changed')
    for pointer,raw in {**vectors,**heap_names}.items():
        if rd(pointer,len(raw))!=raw:raise ValueError('Immutable skill vector/name changed')
    after=resource_context(rd,base)
    if after!=before:raise ValueError('Static resource context changed')
    return dict(schema='original-learning-resource-snapshot-v1',read_only=True,stable=True,requested=list(FIXED_IDS),
        rows=rows,ui=ui,missing=sorted(missing),truncated=False,context_before=before,context_after=after,
        exact_buckets=len(heads),lookup_nodes=len(nodes),original_fullskill_source='static/protocol/skill_resource_reflection_full.txt')
