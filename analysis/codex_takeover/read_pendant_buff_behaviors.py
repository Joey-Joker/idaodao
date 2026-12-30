"""Seven source-declared panda BuffBehaviors, owned RPM only, no native calls."""
from pathlib import Path
import argparse,hashlib,json,math,struct,time,types
import read_entry_buff_conditions as owned_reader
from static.combat.basic_attack_motion_reader import TYPED

HERE=Path(__file__).resolve().parent
SOURCES=tuple(HERE/'static/mall/fashion_resources'/name for name in (
    'c62a418f21b64bfc8f1b2cf24847d83c_pendant_birth_resources.json',
    'c62a418f21b64bfc8f1b2cf24847d83c_pendant_child_birth_resources.json'))
LAYOUT=HERE/'static/movement/buff_behavior11028_layout.json'
DETAILED_LAYOUT=HERE/'static/mall/fashion_resources/pendant_behavior_69_94_98_layout.json'
IDS=(400935,400936,400937,400951,400953,400954,400955)
MAX_BYTES=8*1024*1024
MAX_SECONDS=20
EXTRA_TYPES={2:('stBuffBehavior',28),11:('stSoundBehavior',0x50),
    41:('stReplaceSkillBehavior',0x1c),44:('stBehaviorStateBehavior',0x28),
    47:('stAvatarComponentBehavior',0x30),49:('stKeyEventBehavior',16)}


def request():
    ids=set()
    for p in SOURCES:
        d=json.loads(p.read_bytes())
        if not d['capture_complete']:raise ValueError('Original panda birth source incomplete')
        ids.update(r['behavior']for part in d['conditions']['parts']for r in part['rows']if r['behavior'])
    if tuple(sorted(ids))!=IDS:raise ValueError('Seven original panda BuffBehavior references changed')
    return dict(behavior_ids=list(IDS),source_paths=[str(p.relative_to(HERE))for p in SOURCES])


def capture(rd,base,proof,exe_hash,req):
    layout=json.loads(LAYOUT.read_bytes())
    if layout['source']['exe_sha256']!=exe_hash:raise ValueError('BuffBehavior layout build changed')
    for g in layout['guards']:
        if rd(base+int(g['va'],16)-0x400000,16).hex()!=g['expected_hex']:
            raise ValueError('Original BuffBehavior code guard mismatch: '+g['va'])
    detail={}
    if req['detailed']:
        extra=json.loads(DETAILED_LAYOUT.read_bytes())
        if extra['exe_sha256']!=exe_hash:raise ValueError('Panda event layout build changed')
        for g in extra['guards']:
            expected=bytes.fromhex(g['hex'])
            if rd(base+int(g['va'],16)-0x400000,len(expected))!=expected:
                raise ValueError('Original panda event layout guard mismatch: '+g['label'])
        detail={c['type']:c for c in extra['classes']}
    tracked={};rttis={};unknown=[];missing=[];total=0
    def read(p,n):
        raw=rd(p,n);key=(p,n)
        if key in tracked and tracked[key]!=raw:raise ValueError('Panda behavior resource changed')
        tracked[key]=raw
        return raw
    def q(p):return struct.unpack('<Q',read(p,8))[0]
    def u(p):return struct.unpack('<I',read(p,4))[0]
    def vec(p,stride,maximum):
        raw=read(p,24);b,e,c=struct.unpack('<QQQ',raw)
        if b==e==c==0:return []
        if not b or e<b or c<e or(e-b)%stride or e-b>maximum*stride or c-b>maximum*stride*4:
            raise ValueError('Original panda behavior vector bounds')
        return list(range(b,e,stride))
    def image(p,n):
        if not base<=p or p+n>base+0x8000000:raise ValueError('Original image RTTI bounds')
        return read(p,n)
    def rtti(vt):
        if vt in rttis:return rttis[vt]
        cr=image(q(vt-8),24);sig,off,ctor,td,ch,self_rva=struct.unpack('<6I',cr)
        if sig!=1 or base+self_rva!=q(vt-8):raise ValueError('Original event RTTI locator mismatch')
        out=b''
        for at in range(128):
            ch=image(base+td+16+at,1)
            if ch==b'\0':break
            out+=ch
        else:raise ValueError('Original event RTTI name bound')
        name=out.decode('ascii')
        if not name.startswith('.?A')or not name.endswith('@@'):raise ValueError('Original decorated event class required')
        result=dict(name=name,vtable_va=hex(vt-base+0x400000),col_raw=cr.hex(),type_descriptor_va=hex(td+0x400000))
        rttis[vt]=result
        return result
    def string(p):
        if not p:return None
        out=b''
        for at in range(0,4096,16):
            raw=read(p+at,16);out+=raw
            if b'\0'in raw:return out.split(b'\0',1)[0].decode('utf8')
        raise ValueError('Original behavior string bound')
    def finite(v):
        if not math.isfinite(v):raise ValueError('Nonfinite original panda event field')
        return v
    world=q(base+0x6ae5058);manager=q(world+0x398)
    header=read(manager+0x78,0x2c);defs,end,cap=struct.unpack_from('<QQQ',header)
    buckets,count=struct.unpack_from('<QI',header,0x20)
    if not defs or end<defs or cap<end or(end-defs)%0x78 or(end-defs)>100000*0x78 or not buckets or not 0<count<=1000000:
        raise ValueError('Original BuffBehavior manager bounds')
    rows=[]
    for bid in IDS:
        node=q(buckets+bid%count*8);seen=set();index=None
        while node:
            if node in seen or len(seen)>=128:raise ValueError('Original BuffBehavior hash chain bounds')
            seen.add(node);key,slot,nxt=struct.unpack('<iIQ',read(node,16))
            if key==bid:index=slot;break
            node=nxt
        if index is None:missing.append(bid);continue
        if index>=(end-defs)//0x78:raise ValueError('Original BuffBehavior row index bounds')
        p=defs+index*0x78;raw=read(p,0x78)
        if struct.unpack_from('<Q',raw)[0]!=base+0x5385170-0x400000 or struct.unpack_from('<i',raw,0x20)[0]!=bid:
            raise ValueError('Original BuffBehavior type/ID mismatch')
        row=dict(id=bid,definition=hex(p),raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),cases=[])
        for case_index,cs in enumerate(vec(p+0x58,0xb0,32)):
            cr=read(cs,0xb0);case=dict(index=case_index,sex=struct.unpack_from('<i',cr)[0],size_flags=list(cr[4:7]),raw_hex=cr.hex(),phases=[])
            for name,off in(('first',8),('second',0x40),('third',0x78)):
                block=cs+off;rawblock=read(block,0x38);ptrs=[q(v)for v in vec(block+8,8,512)]
                phase=dict(name=name,raw_hex=rawblock.hex(),events=[],type_counts=[]);consumed=0
                for d in vec(block+0x20,4,145):
                    dr=read(d,4);kind,reserved,n=struct.unpack('<BBH',dr)
                    if consumed+n>len(ptrs):raise ValueError('Original compact event counts exceed pointers')
                    phase['type_counts'].append(dict(type=kind,start=consumed,count=n,raw_hex=dr.hex()))
                    for eventp in ptrs[consumed:consumed+n]:
                        total+=1
                        if not eventp or total>4096:raise ValueError('Original panda event pointer/count bounds')
                        er=read(eventp,8);vt=struct.unpack('<Q',er)[0];identity=rtti(vt);size=8
                        if kind in TYPED:
                            expected,size=TYPED[kind]
                            if vt!=base+expected-0x400000:raise ValueError('Original typed movement/animation vtable mismatch')
                        elif kind in EXTRA_TYPES:
                            cls,wanted=EXTRA_TYPES[kind]
                            if identity['name']in('.?AU'+cls+'@@','.?AV'+cls+'@@'):size=wanted
                        elif kind in detail:
                            c=detail[kind]
                            if vt!=base+int(c['vtable'],16)-0x400000 or identity['name']!='.?AU'+c['name']+'@@':
                                raise ValueError('Original panda detailed event identity mismatch')
                            size=c['size']
                        if size>8:er=read(eventp,size)
                        ev=dict(type=kind,address=hex(eventp),rtti=identity,raw_size=size,raw_hex=er.hex(),raw_sha256=hashlib.sha256(er).hexdigest())
                        if size==8:
                            unknown.append(dict(behavior=bid,case=case_index,phase=name,type=kind,rtti=identity['name']))
                            ev['boundary']='Only proved vtable read; unknown native object size not guessed.'
                        else:
                            ev.update(signature=struct.unpack_from('<H',er,8)[0],enabled=er[10],left_time=finite(struct.unpack_from('<f',er,12)[0]))
                            if kind not in(41,49,94,98):ev['duration']=finite(struct.unpack_from('<f',er,16)[0])
                            if kind in(3,5,80):ev['signed_length']=finite(struct.unpack_from('<f',er,20)[0])
                            if kind==5:ev.update(height=finite(struct.unpack_from('<f',er,24)[0]),weaken_scale=finite(struct.unpack_from('<f',er,28)[0]),dynamic_curve=er[32],last_curve=er[33],scale_ratio=finite(struct.unpack_from('<f',er,36)[0]))
                            if kind==6:ev.update(dash_type=struct.unpack_from('<I',er,20)[0],target=struct.unpack_from('<I',er,24)[0],distance=finite(struct.unpack_from('<f',er,28)[0]),max_distance=finite(struct.unpack_from('<f',er,32)[0]),angle=finite(struct.unpack_from('<f',er,36)[0]),reference_position_type=struct.unpack_from('<I',er,48)[0])
                            if kind==2:ev['buff']=struct.unpack_from('<i',er,20)[0]
                            if kind==41:ev.update(source_skill=struct.unpack_from('<i',er,16)[0],destination_skill=struct.unpack_from('<i',er,20)[0],refresh_input=er[24])
                            if kind==44:ev.update(state_name=string(struct.unpack_from('<Q',er,24)[0]),role_filter=struct.unpack_from('<i',er,32)[0])
                            if kind==47:ev.update(avatar_type_key=hex(struct.unpack_from('<Q',er,24)[0]),avatar_name_key=hex(struct.unpack_from('<Q',er,32)[0]),disable_equip=er[40])
                            if kind==11:ev.update(sound_type=struct.unpack_from('<i',er,20)[0],eve_path_key=hex(struct.unpack_from('<Q',er,24)[0]),loop=er[56],use_key_off=er[57])
                            if kind==69:
                                ev['header_info']={c['name']:struct.unpack_from('<i',er,c['offset'])[0]if c['name']=='mShowIcon'else er[c['offset']]
                                    for c in detail[kind]['fields']if c['name']not in('m_nSignature','mEnable','m_fLeftTime','m_fTime')}
                            if kind==94:ev.update(archive_entity_path=string(struct.unpack_from('<Q',er,16)[0]),position_offset=[finite(x)for x in struct.unpack_from('<3f',er,24)])
                            if kind==98:ev.update(pause_unit_ready=er[16],pause_unit_ready_sync=er[17],message=string(struct.unpack_from('<Q',er,24)[0]),set_attach=er[32])
                        phase['events'].append(ev)
                    consumed+=n
                if consumed!=len(ptrs):raise ValueError('Unconsumed original compact event pointers')
                case['phases'].append(phase)
            row['cases'].append(case)
        rows.append(row)
    for(p,n),raw in tuple(tracked.items()):
        if rd(p,n)!=raw:raise ValueError('Original panda BuffBehavior source changed at final check')
    if q(base+0x6ae5058)!=world or q(world+0x398)!=manager:raise ValueError('Original world/behavior manager changed')
    return dict(conditions=dict(schema='original-panda-buff-behavior-events-v1',requested=list(IDS),rows=rows,
        missing=missing,unknown_event_layouts=unknown,total_events=total,inventory_complete=not missing,
        capture_complete=not missing and not unknown,stable=True,read_only=True,
        boundary='Original resource timing/motion only; no spawn coordinates, actor motion arrival or entity TTL inferred.'))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);parser.add_argument('--detailed',action='store_true');args=parser.parse_args();req=dict(request(),detailed=args.detailed)
    paths=[Path(__file__),*SOURCES,LAYOUT,HERE/'read_entry_buff_conditions.py',HERE/'static/combat/basic_attack_motion_reader.py',
        HERE/'static/movement/read_buff_behavior11028.py',HERE/'static/combat/basic_keyevent_layout_20261102.json',HERE/'static/combat/shaolin_buff_behavior_layout_20261102.json']
    if args.detailed:paths.append(DETAILED_LAYOUT)
    hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    env=dict(owned_reader.BoundedRead.__call__.__globals__,MAX_BYTES=MAX_BYTES,MAX_SECONDS=MAX_SECONDS)
    init=types.FunctionType(owned_reader.BoundedRead.__init__.__code__,env);init.__kwdefaults__=owned_reader.BoundedRead.__init__.__kwdefaults__
    bounded=type('PandaBehaviorRead',(),{'__init__':init,'__call__':types.FunctionType(owned_reader.BoundedRead.__call__.__code__,env)})
    runner=types.FunctionType(owned_reader.run.__code__,dict(owned_reader.run.__globals__,load_request=lambda:req,
        source_hashes=hashes,capture=capture,BoundedRead=bounded,MAX_BYTES=MAX_BYTES,MAX_SECONDS=MAX_SECONDS))
    result=runner(args.session);p=HERE/'static/mall/fashion_resources'/(args.session+('_pendant_buff_behaviors_v2.json'if args.detailed else'_pendant_buff_behaviors.json'))
    with p.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(p),capture_complete=result['capture_complete'],events=result['conditions']['total_events'],unknown=result['conditions']['unknown_event_layouts']),ensure_ascii=False))


if __name__=='__main__':main()
