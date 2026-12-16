from pathlib import Path
import hashlib,json,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
NPC=HERE.parents[1]/'npc'

def parse(raw):return ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]',rb'\1',raw))

def quote_table(name,ident):
    source=NPC/(name+'.xml');raw=source.read_bytes();needle=('<m_NPCFunctionVector iId="'+str(ident)+'"').encode()
    at=raw.index(needle);end=raw.index(b'</m_NPCFunctionVector>',at)+len(b'</m_NPCFunctionVector>');part=raw[at:end]
    target=HERE/('white_egret_'+name+'_'+str(ident)+'.original.xml')
    with target.open('xb')as f:f.write(part)
    header=(NPC/(name+'.json')).read_bytes()[:1200]
    offsets=re.search(rb'"source_offset"\s*:\s*(\d+)',header)
    table_hash=re.search(rb'"source_sha256"\s*:\s*"([a-f0-9]{64})"',header)
    if offsets is None or table_hash is None:raise ValueError('Retained original table provenance missing '+name)
    if hashlib.sha256(raw).hexdigest()!=table_hash[1].decode():raise ValueError('Original table source SHA changed '+name)
    node=parse(part)
    return dict(table=name,id=ident,source=str(source.relative_to(ROOT)),table_source_offset=int(offsets[1]),relative_offset=at,
        stream_offset=int(offsets[1])+at,length=len(part),sha256=hashlib.sha256(part).hexdigest(),path=str(target.relative_to(ROOT)),
        attributes=node.attrib,arrays={c.tag:[dict(v.attrib)for v in c]for c in node},xml=part.decode('utf8')),node

def main():
    origin=HERE/'white_egret_source_20261112.json';d=json.loads(origin.read_bytes());refs=[]
    for table,ident in(('NpcFuncEntryTable',20186031),('NpcFuncConfigTable',20186031),
        ('NpcFuncListTable',2018603100),('NpcFuncTreeCfgTable',2018603100),('NpcFuncEventGroupTable',745)):
        r,n=quote_table(table,ident);refs.append(r)
        if table=='NpcFuncTreeCfgTable':tree=n
        if table=='NpcFuncListTable':legacy=n
        if table=='NpcFuncEventGroupTable':event=n
    conds=[int(n.attrib['v'])for n in tree.find('cond_idx_lst')if int(n.attrib['v'])]
    for ident in conds:
        r,n=quote_table('NpcFuncCondTable',ident);refs.append(r)
    source=ROOT/'analysis/server_build/out/tablebin_decomp.bin';start=655003484-524288
    with source.open('rb')as f:f.seek(start);window=f.read(1048576)
    needle=b'mNpcId="30000512"';pos=window.index(needle);a=window.rfind(b'<mNPCAvatarConfigs ',max(0,pos-256),pos)
    if a<0:raise ValueError('Original avatar opener missing')
    tag_end=window.index(b'>',pos)+1
    if window[tag_end-2:tag_end]==b'/>':z=tag_end
    else:z=window.index(b'</mNPCAvatarConfigs>',tag_end)+len(b'</mNPCAvatarConfigs>')
    raw=window[a:z];avatar=parse(raw);target=HERE/'white_egret_avatar_30000512.original.xml'
    with target.open('xb')as f:f.write(raw)
    allowed=sorted({int(a['value'])for frame in d['skill']['functions']['NeedsStatusFunc']['frames']for op in frame['conditions']
        if op['operation_name']=='IsInMap'for a in op['arguments'][1:]if int(a['value'])})
    result=dict(schema='original-white-egret-fixed-dependency-facts-v1',source_only=True,no_live_RPM=True,
        source_family=d,avatar=dict(id=30000512,stream_offset=start+a,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),path=str(target.relative_to(ROOT)),
            attributes=avatar.attrib,compose=[v.attrib for c in avatar for v in c],xml=raw.decode('utf8'),
            window=dict(offset=start,length=len(window),sha256=hashlib.sha256(window).hexdigest(),anchor_avatar=30000561,anchor_offset=655003484)),
        npc_functions=refs,source_qualifications=dict(battle_gate=True,allowed_maps=allowed,tree_condition_ids=conds),
        sources={origin.name:hashlib.sha256(origin.read_bytes()).hexdigest()},
        missing_fixed_requests=dict(skill_behaviors=[20182907],buff_definitions=[400719],
            buff_behaviors='Only the actual nonzero behavior referenced by captured400719;do not assume equality before definition capture.',
            note='No new RPM in this assignment;first restore400719 functions/categories/param and root event inventory,then follow only actual referenced IDs.'),
        conclusions=['Book2460110 learns root20182907,CT_INSTANT0/behavior20182907. Original battle and map gates remain part of contract.',
            'Root has one unconditional RespawnMonsterByTarget21argument operation for original NPC20186031. Do not infer units for300/180/100.',
            'NPC20186031 is NPC_FASHION_luweidang_Entrance/梦回白鹭洲;avatar30000512 AVATAR_NPC_KongMoXing,original full NPC/XML and avatar XML retained.',
            'Its only Born operation is self→self AddBuff400719 persistTime0/stack1/byLevel0/reset1/dynamicNone.400719 is absent from current literal Buff material.',
            'Original entry20186031 defaultDialog3993 leads function2018603100(type50),text进入方寸之境,eventGroup745.',
            'EventGroup745 contains type3 params[700256,0,0,0] then zero entries;this is a numeric event contract,not a recovered teleport destination.',
            'Legacy function has nonzero condition type81;tree condition records are preserved separately. Do not treat all-zero parameters as unconditional.',
            'Spawn/visual restoration alone does not restore portal entry interaction. Function/event semantics and their own prerequisites must remain intact.'],
        boundaries=['No unknown Respawn21 parameter-name search,no wholeTable.bin scan,no native calls/process writes/client restart/production changes.',
            'Actual Buff400719 visuals and root behavior phases remain unobserved;no complete-skill success claimed.',
            'EventType3/condition81 interpretation and dialog3993 contents not recovered here;no server teleport or caller ownership semantics invented.'])
    out=HERE/'white_egret_dependency_facts_20261112.json'
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    with out.with_suffix('.txt').open('x',encoding='utf8')as f:f.write('召白鹭固定原依赖\n\n'+'\n'.join(result['conclusions'])+'\n\n未决\n'+'\n'.join(result['boundaries'])+'\n\n下一固定读取\n'+json.dumps(result['missing_fixed_requests'],ensure_ascii=False))
    print(json.dumps(dict(path=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),avatar=result['avatar']['attributes'],conditions=conds),ensure_ascii=False))

if __name__=='__main__':main()
