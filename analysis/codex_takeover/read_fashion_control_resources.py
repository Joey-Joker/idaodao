"""Read the exact shared cancel skill referenced by original fashion Buff callbacks."""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/mall/fashion_resources/ecf7116d434d4b1eb65593a35afe7236_book_buffs.json'
IDS=(20182906,)


def capture(rd,base,proof,exe_hash,request):
    from static.shenbing import active_resource_reader as skills
    reader=types.FunctionType(skills.read_active_resources.__code__,dict(skills.read_active_resources.__globals__,load_request=lambda:request))
    reader.__kwdefaults__=skills.read_active_resources.__kwdefaults__
    data=reader(rd,base)
    for row in data['rows']:
        raw=bytes.fromhex(row['raw_hex']);header=raw[0x140:0x158]
        begin,end,capacity=struct.unpack('<QQQ',header)
        if end<begin or capacity<end or(end-begin)%4 or end-begin>4096:raise ValueError('Original control categories bounds')
        row['additional_categories']=list(struct.unpack('<'+'i'*((end-begin)//4),rd(begin,end-begin)))if end>begin else[]
        if rd(int(row['definition'],16)+0x140,24)!=header:raise ValueError('Original control categories changed')
    from static.combat.skill_cd_binding_reader import read_skill_cd_bindings
    cooldowns=read_skill_cd_bindings(rd,base,request['skill_ids'])
    return dict(conditions=dict(skills=data,cooldowns=cooldowns,capture_complete=data['capture_complete']))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args()
    raw=SOURCE.read_bytes();data=json.loads(raw)
    if not data['capture_complete']:raise ValueError('Original cosmetic Buff source incomplete')
    referenced={int(op['arguments'][1]['value'])for part in data['conditions']['parts']for row in part['rows']
        for fn in row['functions'].values()for frame in fn['frames']for op in frame['conditions']
        if op['operation_name']=='IsEventSkillAttrib'and op['arguments'][0]['value']=='ID'}
    if not set(IDS)<=referenced:raise ValueError('Exact original fashion cancel reference missing')
    request=dict(skill_ids=list(IDS),source=dict(path=str(SOURCE.relative_to(HERE)),sha256=hashlib.sha256(raw).hexdigest()))
    paths=[Path(__file__),SOURCE,HERE/'static/shenbing/active_resource_reader.py']
    sources=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    runner=types.FunctionType(original.run.__code__,dict(original.run.__globals__,load_request=lambda:request,source_hashes=sources,capture=capture))
    result=runner(args.session);path=HERE/'static/mall/fashion_resources'/(args.session+'_fashion_controls_complete.json')
    with path.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(path)


if __name__=='__main__':main()
