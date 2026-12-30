"""Read saved static JSON only; no process, network, store or runtime edits."""
from pathlib import Path
import hashlib,json,re

BASE=Path(__file__).resolve().parents[1]
IDS={1104310,1109110,1106410,1107530,1104410,1104920,1106530,1200100,
     1200200,1200300,1300000,1400000,1500300,1600300,1200000,1109530}
TOKEN=re.compile(rb'(?<![0-9])(?:'+b'|'.join(str(i).encode()for i in sorted(IDS|{19014}))+rb')(?![0-9])')


def scan():
    out=dict(schema='saved-static-special-jump-search-v1',no_live=True,production_changed=False,
             files_examined=0,bytes_examined=0,json_parsed=0,records=[],buff_operations=[],errors=[],
             boundary='Existing static/**/*.json, excluding this generated report. Raw evidence is not a live byte-equivalence claim.')
    def walk(node,path,rel,digest):
        if isinstance(node,dict):
            sid=node.get('id',node.get('skill_id',node.get('spell_id')))
            if type(sid)is not int or sid not in IDS:
                words=node.get('words')
                if isinstance(words,list)and words and type(words[0])is int and words[0]in IDS:sid=words[0]
            if type(sid)is int and sid in IDS:
                raw=node.get('raw_hex');length=None;match=None
                if isinstance(raw,str):
                    try:
                        data=bytes.fromhex(raw);length=len(data)
                        match=hashlib.sha256(data).hexdigest()==node.get('raw_sha256')
                    except ValueError:pass
                fs=node.get('functions',{})
                out['records'].append(dict(source=rel,source_sha256=digest,json_path=path,id=sid,
                    raw_length=length,raw_sha_matches=match,word_count=len(node.get('words',[])),
                    full568=length==0x238,eight_functions=isinstance(fs,dict)and len(fs)>=8,
                    functions=list(fs)if isinstance(fs,dict)else[],behavior=node.get('behaviorID')))
            if 'operation_name'in node:
                args=[a.get('value')for a in node.get('arguments',[])if isinstance(a,dict)]
                if any(str(a)=='19014'for a in args):
                    out['buff_operations'].append(dict(source=rel,json_path=path,
                        operation=node['operation_name'],arguments=args))
            for key,value in node.items():
                if isinstance(value,(list,dict)):walk(value,path+'.'+str(key),rel,digest)
        elif isinstance(node,list):
            for i,value in enumerate(node):
                if isinstance(value,(list,dict)):walk(value,path+'['+str(i)+']',rel,digest)
    for file in sorted(BASE.rglob('*.json')):
        if file.name in('special_jump_saved_search_20261102.json','special_jump_book_dependencies_20261102.json'):continue
        raw=file.read_bytes();out['files_examined']+=1;out['bytes_examined']+=len(raw)
        if not TOKEN.search(raw):continue
        rel=str(file.relative_to(BASE)).replace('\\','/')
        try:doc=json.loads(raw)
        except(ValueError,RecursionError)as exc:
            out['errors'].append(dict(source=rel,error=type(exc).__name__));continue
        out['json_parsed']+=1;walk(doc,'$',rel,hashlib.sha256(raw).hexdigest())
    out['full_definition_ids']=sorted({r['id']for r in out['records']if r['full568']and r['eight_functions']})
    out['missing_full_definition_ids']=sorted(IDS-set(out['full_definition_ids']))
    out['toggle_or_remove_operations']=[r for r in out['buff_operations']
        if r['operation']in('ClearBuff','DelBuff','DelBuffLayer','RemoveBuff','ToggleBuff')]
    return out


if __name__=='__main__':
    report=scan();path=BASE/'movement/special_jump_saved_search_20261102.json'
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:report[k]for k in('files_examined','bytes_examined','json_parsed',
        'full_definition_ids','missing_full_definition_ids','toggle_or_remove_operations','errors')},ensure_ascii=False))
    print('record_count',len(report['records']),'buff_operations',len(report['buff_operations']))
