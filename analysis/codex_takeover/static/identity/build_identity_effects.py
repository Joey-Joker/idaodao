"""Normalize supplied RPM snapshot only; never opens or attaches to a process."""
import sys,json,hashlib,struct
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'shenbing'))
from build_effects import normalize_row


def build(source,destination=None):
    source=Path(source);raw=source.read_bytes();data=json.loads(raw)
    if data.get('read_only') is not True or data.get('method')!='ReadProcessMemory':raise ValueError('owned RPM source required')
    snapshot=data['snapshot']
    if snapshot.get('schema')!='original-identity-skill-resources-v1' or snapshot.get('read_only') is not True:raise ValueError('original identity capture schema')
    rows=snapshot['rows'];skills={}
    for row in rows:
        sid=row['id']
        if str(sid) in skills:raise ValueError('duplicate identity SkillData')
        rawrow=bytes.fromhex(row['raw'])
        if len(rawrow)!=0x1a4 or hashlib.sha256(rawrow).hexdigest()!=row['raw_sha256']:raise ValueError('identity raw row changed')
        normalized=normalize_row(row)
        for name,offset in (('Add',0x180),('PreCast',0x188),('Logic',0x190)):
            fn=row.get('functions',{}).get(name)
            if not fn or fn.get('error'):raise ValueError('incomplete original identity function '+str(sid)+' '+name)
            if fn.get('pointer')!=hex(struct.unpack_from('<Q',rawrow,offset)[0]):raise ValueError('identity function/raw pointer disagreement')
            if fn.get('frame_count')!=len(fn.get('frames',[])):raise ValueError('identity expression frame count')
        active={name:row['functions'][name] for name in ('PreCast','Logic') if row['functions'][name]['pointer']!='0x0'}
        if not normalized['unsupported']:normalized['classification']='passive_flat_add'
        elif row['functions']['Add']['pointer']=='0x0' and active:
            normalized['classification']='active_pending'
            normalized['active_functions']=active
        else:normalized['classification']='unknown_no_add_effect'
        skills[str(sid)]=normalized
    result={'schema':'original-identity-skill-effects-v1','source':{'path':str(source.resolve()),'sha256':hashlib.sha256(raw).hexdigest(),
            'session':data['session'],'request_sha256':data['request_sha256']},
            'skills':skills,'literal_to_rows':snapshot['literal_to_rows'],
            'missing':snapshot['missing'],'expression_errors':snapshot['expression_errors'],
            'unsupported_skill_ids':[int(k) for k,v in skills.items() if v['unsupported']],
            'scope':'Only captured literal/group metadata and full expressions explicitly requested; metadata-only rows remain unsupported'}
    destination=HERE/'skill_effects.json' if destination is None else Path(destination)
    destination.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    return result


if __name__=='__main__':
    data=build(sys.argv[1],sys.argv[2] if len(sys.argv)>2 else None)
    print(json.dumps({'rows':len(data['skills']),'unsupported':len(data['unsupported_skill_ids']),'missing':data['missing']}))
