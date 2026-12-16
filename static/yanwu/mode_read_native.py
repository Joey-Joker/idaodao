"""Read fixed Yanwu skills/Buffs through the owned RPM runner; no client calls."""
from pathlib import Path
import argparse,hashlib,json,struct,sys,types

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
import read_entry_buff_conditions as owned
from static.identity.skill_effect_reader import read_identity_skills
from static.combat import entry_buff_condition_reader as buff_reader

SKILLS=(122504463,122504464)
BUFFS=(1002,1015,1016,1036,2122,1299140,1299141,1299144)
MAX_BYTES=64*1024*1024
MAX_SECONDS=45

def source_hashes(request):
    paths=[Path(__file__),CORE/'read_entry_buff_conditions.py',CORE/'read_tiger_tail_skill_conditions.py',
        CORE/'static/identity/skill_effect_reader.py',CORE/'static/combat/entry_buff_condition_reader.py',
        CORE/'static/combat/dungeon_skill_reader.py',owned.PROOF,
        HERE/'mode_ai_10112321.xml',HERE/'mode_ai_10112322.xml',
        *(HERE/f'npc_{i}.xml' for i in (10112320,10112321,10112322))]
    return {p.relative_to(CORE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}

def capture(rd,base,proof,exe_hash,request):
    guards=owned.validate_code_guards(rd,base,proof,exe_hash)
    immutable={}
    def stable_read(address,size):
        raw=rd(address,size)
        key=(address,size)
        if key in immutable and immutable[key]!=raw:raise ValueError('Yanwu skill source changed while reading')
        immutable[key]=raw
        return raw
    def text(pointer):
        if not pointer:return None
        parts=[]
        for off in range(0,4096,16):
            part=stable_read(pointer+off,16);parts.append(part)
            if b'\0' in part:return b''.join(parts).split(b'\0',1)[0].decode('utf-8','strict')
        raise ValueError('Yanwu resource string exceeds 4096-byte bound')
    rows={};requests=[];pending=list(SKILLS);done=set()
    for depth in range(9):
        if not pending:break
        if len(done)+len(pending)>64:raise ValueError('Yanwu declared skill closure exceeds 64 IDs')
        current=read_identity_skills(stable_read,base,pending,full_ids=pending,byte_limit=24*1024*1024,row_limit=256)
        if current['missing'] or current['expression_errors']:raise ValueError('Yanwu skill capture incomplete: '+str((current['missing'],current['expression_errors'])))
        requests.append({k:v for k,v in current.items() if k!='rows'});done.update(pending);next_ids=set()
        for row in current['rows']:
            raw=bytes.fromhex(row['raw'])
            begin,end,cap=struct.unpack_from('<QQQ',raw,0x80)
            if end<begin or cap<end or (end-begin)%4 or end-begin>256*4:raise ValueError('Yanwu skill subSkills vector bounds')
            subs=list(struct.unpack('<'+str((end-begin)//4)+'i',stable_read(begin,end-begin))) if end>begin else []
            if any(not 0<s<2**31 for s in subs):raise ValueError('Yanwu invalid declared subskill')
            i=lambda offset:struct.unpack_from('<i',raw,offset)[0]
            f=lambda offset:struct.unpack_from('<f',raw,offset)[0]
            row.update(subSkills=subs,behaviorID=struct.unpack_from('<I',raw,0x1a0)[0],
                costMP=i(0xf4),cdCheckType=i(0x128),cdLength=f(0x12c),noCDCount=i(0x130),
                selection=dict(cooperatorType=i(0xb0),refPoint=i(0xb4),method=i(0xb8),connectivity=i(0xbc),
                    modelType=i(0xc0),range=f(0xd0),identity=i(0xec),distanceMin=i(0x108),distanceMax=i(0x10c)))
            rows[row['id']]=row;next_ids.update(subs)
        pending=sorted(next_ids-done-rows.keys())
    if pending:raise ValueError('Yanwu declared subskill depth exceeds eight')
    buff_request=dict(exact_buff_ids=list(BUFFS),buff_group_references=[],
        source=dict(path='static/yanwu/mode_ai_10112321.xml',sha256=hashlib.sha256((HERE/'mode_ai_10112321.xml').read_bytes()).hexdigest()))
    namespace=dict(buff_reader.read_entry_buffs.__globals__,load_request=lambda:buff_request)
    reader=types.FunctionType(buff_reader.read_entry_buffs.__code__,namespace)
    reader.__kwdefaults__=buff_reader.read_entry_buffs.__kwdefaults__
    buffs=reader(rd,base)
    if not buffs['capture_complete']:raise ValueError('Yanwu Buff capture incomplete: '+str((buffs['missing_ids'],buffs['expression_errors'])))
    buffs['schema']='original-yanwu-buff-conditions-v1'
    buffs.pop('enhancement_source');buffs.pop('request_sha256')
    for row in buffs['rows']:
        row['strings']={k:text(int(p,16)) for k,p in row['string_pointers'].items()}
    for (address,size),raw in immutable.items():
        if rd(address,size)!=raw:raise ValueError('Yanwu retained skill/string source changed')
    owned.validate_code_guards(rd,base,proof,exe_hash)
    return dict(conditions=dict(capture_complete=True,skill_requests=requests,skills=list(rows.values()),buffs=buffs),native_lookup_code_guards=guards)

def run(session):
    request=dict(exact_skill_ids=list(SKILLS),exact_buff_ids=list(BUFFS))
    bounds=dict(owned.BoundedRead.__call__.__globals__,MAX_BYTES=MAX_BYTES,MAX_SECONDS=MAX_SECONDS)
    init=types.FunctionType(owned.BoundedRead.__init__.__code__,bounds)
    init.__kwdefaults__=owned.BoundedRead.__init__.__kwdefaults__
    bounded=type('YanwuModeRead',(),{'__init__':init,'__call__':types.FunctionType(owned.BoundedRead.__call__.__code__,bounds)})
    namespace=dict(owned.run.__globals__,load_request=lambda:request,source_hashes=source_hashes,
        capture=capture,BoundedRead=bounded,MAX_BYTES=MAX_BYTES,MAX_SECONDS=MAX_SECONDS)
    result=types.FunctionType(owned.run.__code__,namespace)(session)
    result.update(schema='owned-fixed-yanwu-mode-resources-v1',request=request)
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True)
    args=parser.parse_args();owned.validate_session(args.session)
    destination=HERE/('mode_'+args.session+'_native.json');error=destination.with_suffix('.error.json')
    if destination.exists() or error.exists():raise FileExistsError('Yanwu mode capture already exists for this session')
    try:result=run(args.session)
    except Exception as exc:
        with error.open('x',encoding='utf-8') as stream:json.dump(dict(read_only=True,session=args.session,error=repr(exc)),stream,ensure_ascii=False,indent=2)
        raise
    with destination.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(destination)

if __name__=='__main__':main()
