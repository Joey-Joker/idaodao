"""Frozen original group-representative name probe, then optional Rose QS.

Pure supplied RPM; no process/native/UI calls, writes or expression execution.
The ID neighborhood is a declared search boundary,NOT an ownership inference.
Only original UTF8 names matching fixed Rose/drinking words select deep reads.
"""
from pathlib import Path
import hashlib,importlib.util,json,struct,time
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'static/combat/shared_buff_resources.json'
TERMS=('蔷薇','饮血','回血')
MAX_BYTES=8*1024*1024

def _private():
    p=ROOT/'static/combat/entry_buff_condition_reader.py'
    spec=importlib.util.spec_from_file_location('shenbing_name_only_buff_decoder',p)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def _request():
    raw=SOURCE.read_bytes();d=json.loads(raw)
    if d.get('schema')!='original-shared-buff-materials-v1'or d['counts']['membership']!=23697:
        raise ValueError('original Buff membership source required')
    groups=sorted({r['group']for r in d['membership_index']if 1198800<=r['id']<=1199400})
    if not 0<len(groups)<=256:raise ValueError('bounded original candidate group representatives')
    members={g:sorted(r['id']for r in d['membership_index']if r['group']==g)for g in groups}
    representatives=[min(members[g])for g in groups]
    return dict(source=dict(path='static/combat/shared_buff_resources.json',sha256=hashlib.sha256(raw).hexdigest()),
                members=members,representatives=sorted(representatives),groups=groups)

def read_passive_candidate_names(rd,base,*,clock=time.monotonic,max_seconds=15.):
    if type(base)is not int or base<=0 or not 0<max_seconds<=15:raise ValueError('bounded candidate base/deadline')
    req=_request();started=clock();deadline=started+max_seconds;used=0
    def read(at,n):
        nonlocal used
        if type(at)is not int or not 0x10000<=at<0x800000000000 or type(n)is not int or not 0<=n<=65536 or used+n>MAX_BYTES or clock()>deadline:
            raise ValueError('candidate Buff8MiB/deadline/address bound')
        value=rd(at,n);used+=n
        if type(value)is not bytes or len(value)!=n:raise ValueError('partial candidate Buff RPM')
        return value
    def capture(ids,*,qs,seconds):
        decoder=_private();decoder.load_request=lambda:dict(exact_buff_ids=ids,buff_group_references=[],source=req['source'])
        decoder.REQUEST_SHA=req['source']['sha256']
        if not qs:decoder.FUNCTION_OFFSETS={}
        result=decoder.read_entry_buffs(read,base,clock=clock,max_seconds=min(10,seconds))
        strings={}
        def text(at,maximum):
            if not at:return None
            value=b''
            for offset in range(0,maximum,16):
                key=at+offset,16
                if key not in strings:strings[key]=read(*key)
                part=strings[key];value+=part
                if b'\0'in part:return value.split(b'\0',1)[0].decode('utf-8')
            raise ValueError('candidate UTF8 string bound')
        errors=[]
        for row in result['rows']:
            for field in(('name','description')if qs else('name',)):
                try:row[field+'_utf8']=text(int(row['string_pointers'][field],16),4096 if field=='description' else 512)
                except (ValueError,UnicodeError)as error:errors.append(dict(id=row['id'],field=field,error=str(error)))
        for(at,n),value in strings.items():
            if read(at,n)!=value:raise ValueError('candidate Buff name changed')
        for row in result['rows']:
            if read(int(row['definition'],16),0xc0)!=bytes.fromhex(row['raw_hex']):raise ValueError('candidate Buff prefix changed')
        result['string_errors']=errors;result['capture_complete']&=not errors
        return result
    names=capture(req['representatives'],qs=False,seconds=max_seconds*.35)
    matched={r['group']for r in names['rows']if isinstance(r.get('name_utf8'),str)and any(term in r['name_utf8']for term in TERMS)}
    ids=sorted({sid for group in matched for sid in req['members'][group]})
    if len(ids)>256:raise ValueError('Rose-name-selected Buff member256 bound')
    full=capture(ids,qs=True,seconds=max(.001,min(10,deadline-clock())))if ids else None
    return dict(schema='original-shenbing-passive-candidate-names-v1',read_only=True,source=req['source'],
        search_boundary='Groups with retained original membership IDs1198800..1199400,one minimum-ID representative per group; not all native Buff names.',
        fixed_selection_terms=list(TERMS),group_representatives=req['representatives'],
        names=names,selected_groups=sorted(matched),selected_ids=ids,selected_definitions=full,
        capture_complete=names['capture_complete']and(full is None or full['capture_complete']),
        bytes_read=used,read_byte_limit=MAX_BYTES,elapsed_seconds=clock()-started,
        inference_limit='Matching a name selects evidence only. God11 ownership/level binding must be corroborated by native rows/behavior,never by numeric adjacency alone.')
