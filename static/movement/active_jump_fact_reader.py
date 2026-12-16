"""Fixed659 active Buff headers only, supplied read. No process APIs.

Reads <=128 active rows at strideB0, only18-byte headers. Nonrequested row
contents are not returned. Pending is not inspected. Every followed metadata
and header block is rechecked; a mutating vector cannot establish absence.
"""
from pathlib import Path
import hashlib,json,math,struct,time
CORE=Path(__file__).resolve().parents[2]
ACTOR=281475032260659;BUFF_IDS=(11010,11012,11013,19050)
PHASES=('pre_jump','first_jump','second_jump','after_land')
REQUEST=Path(__file__).with_name('active_jump_fact_request.json')
REQUEST_SHA='63d9fc2f120110224c531f005758147a4d05d0e28f78453fd860381789e11fd1'
LIMIT=120*1024


def load_request():
    raw=REQUEST.read_bytes()
    if len(raw)>16384 or hashlib.sha256(raw).hexdigest()!=REQUEST_SHA:raise ValueError('Fixed active facts manifest SHA changed')
    d=json.loads(raw)
    if(d.get('schema')!='fixed-owned-active-jump-buff-facts-request-v1'or d.get('actor')!=ACTOR or d.get('buff_ids')!=list(BUFF_IDS)
       or d.get('phases')!=list(PHASES)or len(d.get('guards',[]))!=4):raise ValueError('Exact original actor659/four Buff scope required')
    for ref in d['sources']:
        path=(CORE/ref['path']).resolve()
        if CORE.resolve()not in path.parents or hashlib.sha256(path.read_bytes()).hexdigest()!=ref['sha256']:raise ValueError('Fixed actor/layout source changed')
    return d


def read_active_jump_facts(rd,base,phase,*,clock=time.monotonic,wall=time.time):
    request=load_request()
    if type(phase)is not str or phase not in PHASES:raise ValueError('Fixed observation phase required')
    if type(base)is not int or not 0x10000<=base<0x800000000000:raise ValueError('Exact module base required')
    started=clock();wall_start=wall();used=0;reserved=0;tracked={};deadline=started+10
    if not math.isfinite(started)or not math.isfinite(wall_start)or wall_start<=0:raise ValueError('Observation clock required')
    def actual(p,n):
        nonlocal used
        now=clock()
        if(type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or not 0<n<=4096
           or p+n>0x800000000000 or used+n>LIMIT or not started<=now<=deadline):raise ValueError('Active facts address/120KiB/10s guard')
        used+=n;raw=rd(p,n)
        if type(raw)is not bytes or len(raw)!=n:raise ValueError('Partial active facts read')
        if not started<=clock()<=deadline:raise ValueError('Active facts deadline/clock regression')
        return raw
    def read(p,n):
        nonlocal reserved
        if(p,n)in tracked:return tracked[p,n]
        if used+reserved+2*n>LIMIT:raise ValueError('Active facts immutable reread budget')
        raw=actual(p,n);tracked[p,n]=raw;reserved+=n;return raw
    def ptr(p):
        if type(p)is not int or not 0x10000<=p<0x800000000000 or p%8:raise ValueError('Active facts pointer alignment/range')
        return p
    at=lambda va:base+va-0x400000
    q=lambda p:struct.unpack('<Q',read(p,8))[0]
    def guards():
        for guard in request['guards']:
            data=bytes.fromhex(guard['bytes'])
            if len(data)!=guard['size']or hashlib.sha256(data).hexdigest()!=guard['sha256']:raise ValueError('Original code proof integrity')
            if actual(at(int(guard['va'],16)),len(data))!=data:raise ValueError('Original active Buff lookup code changed')
    guards()
    world=ptr(q(at(0x6EE5058)));player=ptr(q(world+0x130))
    if q(player)!=at(0x54AEE18)or q(player+0x508)!=ACTOR:raise ValueError('Exact currentMainPlayer659 vtable/RID required')
    maps=ptr(q(at(0x64396A0)+8));table=ptr(q(maps+8));buckets=ptr(q(table+0x10));count=struct.unpack('<I',read(table+0x18,4))[0]
    if not 1<=count<=1048576:raise ValueError('Fixed actor hash count bound')
    sentinel=q(buckets+count*8);head=q(buckets+(ACTOR%count)*8);node=head;seen=set();cache=None
    while node and node!=sentinel:
        ptr(node)
        if node in seen or len(seen)>=64:raise ValueError('Fixed actor hash chain cycle/64 bound')
        seen.add(node);raw=read(node,24);rid,value,node=struct.unpack('<QQQ',raw)
        if rid==ACTOR:cache=ptr(value)if value else None;break
        # Other chain node IDs are hash metadata only. Never dereference the
        # value/cache for any RID except the one fixed type1 owned actor.
    rows=[];scanned=0;vector=None
    if cache is not None:
        header=read(cache+0x3B8,16);begin,end=struct.unpack('<QQ',header)
        if end<begin or(end-begin)%0xB0 or end-begin>0xB0*128:raise ValueError('Active vector stride/128 bound')
        if begin or end:ptr(begin);ptr(end)
        scanned=(end-begin)//0xB0
        vector=dict(begin=hex(begin),end=hex(end),stride=0xB0,count=scanned)
        for i in range(scanned):
            raw=read(begin+i*0xB0,0x18);buff,source,instance=struct.unpack_from('<IQI',raw)
            if not 0<buff<2**31:raise ValueError('Active header template ID bound')
            if buff in BUFF_IDS:
                rows.append(dict(buff=buff,source=source,instance=instance,stack=struct.unpack_from('<H',raw,0x15)[0],
                    forever_raw=raw[0x10],expiry_raw=struct.unpack_from('<I',raw,0x11)[0],header_raw_hex=raw.hex(),
                    collection='active',record_index=i,group=None,group_read=False))
    for(p,n),raw in tracked.items():
        if actual(p,n)!=raw:raise ValueError('Active headers/vector/actor identity changed during snapshot')
    guards();finished=clock();wall_end=wall()
    if not started<=finished<=deadline or not math.isfinite(wall_end)or wall_end<wall_start:raise ValueError('Observation time changed')
    complete=cache is not None
    return dict(schema='fixed659-active-jump-buff-facts-v1',read_only=True,actor=ACTOR,phase=phase,
        observation=dict(wall_start=wall_start,wall_end=wall_end,monotonic_start=started,monotonic_end=finished),
        stable=True,capture_complete=complete,active_absence_known=complete,active_cache_available=complete,
        pending_examined=False,pending_state_known=False,requested=list(BUFF_IDS),rows=rows,
        present_ids=sorted({r['buff']for r in rows}),absent_ids=sorted(set(BUFF_IDS)-{r['buff']for r in rows})if complete else[],
        unknown_ids=[]if complete else list(BUFF_IDS),active_headers_scanned=scanned,vector=vector,
        identity=dict(world=hex(world),player=hex(player),rid=ACTOR,actor_cache=hex(cache)if cache else None),
        lookup=dict(chain_nodes=len(seen),bucket=ACTOR%count,bucket_count=count),
        bytes_read=used,max_bytes=LIMIT,max_seconds=10,manifest_sha256=REQUEST_SHA,
        native_calls=False,process_writes=False,role_store_read=False,portal_read=False,other_actor_objects_read=False,
        notes=['Phase is an observation label,not evidence that a jump phase completed.',
               'Absent means no requested record in a complete stable ACTIVE vector;pending was not inspected.',
               'Expiry/forever/stack are original raw fields;expiry is not interpreted as wall-clock time.',
               'An active marker observation alone doesnot identify its producer or prove native IsAir.'])
