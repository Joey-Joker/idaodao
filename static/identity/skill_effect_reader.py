"""Bounded supplied-reader only; no process, hook, client call or write APIs."""
import struct
import hashlib


def read_identity_skills(rd,base,wanted,*,full_ids=(927101,),byte_limit=64*1024*1024,
                         node_limit=500000,row_limit=8192):
    wanted=list(wanted);full_ids=set(full_ids)
    if len(wanted)>4096 or len(set(wanted))!=len(wanted) or any(type(i) is not int or not 0<i<2**31 for i in wanted):raise ValueError('identity skill request bounds')
    if not full_ids<=set(wanted):raise ValueError('full-expression IDs must be requested original literals')
    remaining=byte_limit;strings={}
    def read(p,n):
        nonlocal remaining
        if type(p) is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>remaining:raise ValueError('identity resource read bounds')
        remaining-=n;out=rd(p,n)
        if len(out)!=n:raise ValueError('short identity resource read')
        return out
    def u64(p):return struct.unpack('<Q',read(p,8))[0]
    def u32(p):return struct.unpack('<I',read(p,4))[0]
    def string(p,limit=512):
        if not p:return None
        if p in strings:return strings[p]
        data=b''
        for off in range(0,limit,16):
            part=read(p+off,min(16,limit-off));data+=part
            if b'\0' in part:
                value=data.split(b'\0',1)[0].decode('utf-8',errors='strict');strings[p]=value;return value
        raise ValueError('unterminated identity expression string')
    def vector(raw,offset,stride,maximum):
        begin,end,cap=struct.unpack_from('<QQQ',raw,offset)
        if not begin and not end and not cap:return begin,0
        if not begin or end<begin or cap<end or (end-begin)%stride or end-begin>stride*maximum or cap-begin>stride*maximum*4:
            raise ValueError('identity expression vector bounds')
        return begin,(end-begin)//stride
    def expression(pointer):
        if not pointer:return {'pointer':'0x0','frame_count':0,'frames':[]}
        raw=read(pointer,0x68);vt=struct.unpack_from('<Q',raw)[0]
        expected=base+0x556fbf8-0x400000
        if vt!=expected:raise ValueError('unverified identity expression vtable')
        begin,count=vector(raw,0x50,0x30,64)
        frames=[]
        for i in range(count):
            frame_raw=read(begin+i*0x30,0x30);frame={'index':i,'raw':frame_raw.hex()}
            for label,offset in (('conditions',0),('operations',0x18)):
                terms,n=vector(frame_raw,offset,0x28,256);frame[label+'_count']=n;frame[label]=[]
                for j in range(n):
                    cell=read(terms+j*0x28,0x28);name=string(struct.unpack_from('<Q',cell)[0],128)
                    args,argc=vector(cell,0x10,0x10,64)
                    arguments=[]
                    for k in range(argc):
                        data=read(args+k*16,16);flag,text=struct.unpack('<QQ',data)
                        arguments.append({'index':k,'flag':flag,'value':string(text),'raw':data.hex()})
                    frame[label].append({'index':j,'operation_name':name,'raw':cell.hex(),
                        'word8':struct.unpack_from('<I',cell,8)[0],'word12':struct.unpack_from('<I',cell,12)[0],
                        'arguments':arguments,
                        # Compatibility with audited build_effects.normalize_row.
                        'operand_strings':[{'offset':8+16*k,'value':arg['value']} for k,arg in enumerate(arguments)]})
            frames.append(frame)
        return {'pointer':hex(pointer),'vtable':hex(vt),'rtti':'.?AVQSCompiledExpression@@',
                'rtti_source':'exact independently verified native vtable556fbf8',
                'header':raw.hex(),'frame_count':count,'frames':frames}
    at=lambda va:base+va-0x400000
    world=u64(at(0x6ee5058))
    if not world:raise ValueError('original world unavailable')
    manager=u64(world+0x190)
    if not manager:raise ValueError('original SkillData manager unavailable')
    buckets=u64(manager+0x98);bucket_count=u32(manager+0xa0)
    if not buckets or not 0<bucket_count<=1000000:raise ValueError('original SkillData hash bounds')
    seen=set();definitions={};rows=[];errors=[];matched={i:[] for i in wanted};requested=set(wanted)
    def bucket_heads():
        for start in range(0,bucket_count,8192):
            size=min(8192,bucket_count-start)*8
            for (head,) in struct.iter_unpack('<Q',read(buckets+start*8,size)):yield head
    for head in bucket_heads():
        node=head;chain=0
        while node:
            if node in seen:break
            seen.add(node);chain+=1
            if len(seen)>node_limit or chain>10000:raise ValueError('original SkillData node scan bounds')
            header=read(node,24);key,definition,next_node=struct.unpack_from('<I4xQQ',header)
            node=next_node
            if not definition:continue
            if definition in definitions:
                if definitions[definition]!=key:raise ValueError('conflicting SkillData hash keys')
                continue
            definitions[definition]=key
            prefix=read(definition,12);sid,unused,group=struct.unpack('<III',prefix)
            if key!=sid:raise ValueError('SkillData key/definition identity mismatch')
            original_matches=sorted(requested.intersection((sid,group)))
            if not original_matches:continue
            if len(rows)>=row_limit:raise ValueError('identity resource row bounds')
            raw=read(definition,0x1a4);rank=struct.unpack_from('<I',raw,0x28)[0]
            row={'id':sid,'group_at8':group,'rank':rank,'definition':hex(definition),
                 'matched_original_literals':original_matches,'literal_match':sid in requested,'group_match':group in requested,
                 'raw':raw.hex(),'raw_size':len(raw),'raw_sha256':hashlib.sha256(raw).hexdigest(),
                 'function_pointers':{name:hex(struct.unpack_from('<Q',raw,off)[0]) for name,off in (('Add',0x180),('PreCast',0x188),('Logic',0x190))}}
            if full_ids.intersection(original_matches):
                row['functions']={}
                for name,off in (('Add',0x180),('PreCast',0x188),('Logic',0x190)):
                    try:row['functions'][name]=expression(struct.unpack_from('<Q',raw,off)[0])
                    except Exception as error:
                        row['functions'][name]={'error':str(error)};errors.append({'id':sid,'member':name,'error':str(error)})
            rows.append(row)
            for literal in original_matches:matched[literal].append(sid)
    return {'schema':'original-identity-skill-resources-v1','read_only':True,
            'world':hex(world),'manager':hex(manager),'bucket_count':bucket_count,
            'scanned_nodes':len(seen),'scanned_definitions':len(definitions),'rows':rows,
            'requested':wanted,'full_expression_literals':sorted(full_ids),
            'literal_to_rows':{str(k):v for k,v in matched.items()},
            'missing':[k for k,v in matched.items() if not v],'expression_errors':errors,
            'remaining_byte_budget':remaining,
            'mapping_policy':'Exact native ID or exact group_at8 only; never multiply/derive an ID or choose a rank',
            'scope':'Metadata for requested original identity literal IDs; complete Add/PreCast/Logic only for explicitly full-expression literals'}
