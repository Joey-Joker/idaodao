import json,hashlib,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def main():
    path=Path(sys.argv[1]);identity=json.loads(path.with_name('identity.json').read_text(encoding='utf-8'))
    if identity.get('read_only') is not True:raise ValueError('Pure original resource snapshot required')
    events=[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    print('events',[(r.get('type'),r.get('payload',{}).get('kind'),list(r.get('payload',{}))) for r in events])
    result=[];todo=events
    while todo:
        value=todo.pop()
        if isinstance(value,dict):
            if 'requested' in value and isinstance(value.get('skills'),dict) and isinstance(value.get('statements'),dict):result.append(value)
            todo.extend(v for v in value.values() if isinstance(v,(list,dict)))
        else:todo.extend(v for v in value if isinstance(v,(list,dict)))
    if len(result)!=1:raise ValueError('Expected one combat snapshot')
    snap=result[0];(HERE/'current_combat_capture.json').write_text(json.dumps(dict(identity=identity,source=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),snapshot=snap),ensure_ascii=False,indent=2),encoding='utf-8')
    for row in snap['statements']['rows']:
        print('\nSKILL',row['id'])
        for name,fn in row['functions'].items():
            if fn.get('pointer')=='0x0':continue
            print(name,fn.get('rtti'),fn.get('frame_error'),len(fn.get('frames',[])))
            for frame in fn.get('frames',[]):
                for kind in ('conditions','operations'):
                    for op in frame.get(kind,[]):
                        print(' ',kind,op.get('operation_name'),op.get('operand_strings'),op.get('payload_raw'))
if __name__=='__main__':main()
