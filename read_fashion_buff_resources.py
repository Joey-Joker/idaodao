"""只读采集原始动作书明确引用的 Buff 定义。"""
from pathlib import Path
import argparse,hashlib,json,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent


def capture(rd,base,proof,exe_hash,request):
    from static.combat import entry_buff_condition_reader as buffs
    ids=request['exact_buff_ids'];parts=[]
    for start in range(0,len(ids),240):
        part=dict(exact_buff_ids=ids[start:start+240],buff_group_references=[],source=request['source'])
        namespace=dict(buffs.read_entry_buffs.__globals__,load_request=lambda:part,MAX_BYTES=24*1024*1024)
        reader=types.FunctionType(buffs.read_entry_buffs.__code__,namespace)
        reader.__kwdefaults__=buffs.read_entry_buffs.__kwdefaults__
        parts.append(reader(rd,base))
    return dict(conditions=dict(parts=parts,capture_complete=all(p['capture_complete']for p in parts)))


def capture_categories(rd,base,proof,exe_hash,request):
    from static.combat import extra_buff_category_reader as extra
    source=HERE/request['definitions_source']
    raw=source.read_bytes();data=json.loads(raw)
    definitions={str(r['id']):r for p in data['conditions']['parts']for r in p['rows']}
    reader=types.FunctionType(extra.read_extra_categories.__code__,dict(extra.read_extra_categories.__globals__,
        load_source=lambda:dict(definitions=definitions)))
    reader.__kwdefaults__=extra.read_extra_categories.__kwdefaults__
    result=reader(rd,base)
    result['source']=dict(path=str(source.relative_to(HERE)),sha256=hashlib.sha256(raw).hexdigest())
    result['schema']='original-fashion-book-buff-categories-v1'
    return dict(conditions=result)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);parser.add_argument('--extra',action='store_true')
    parser.add_argument('--temporary',action='store_true');parser.add_argument('--source-session')
    parser.add_argument('--skill-source',type=Path);args=parser.parse_args()
    source_token=args.source_session or args.session
    if args.source_session:original.validate_session(args.source_session)
    source=HERE/args.skill_source if args.skill_source else HERE/'static/mall/fashion_resources'/(source_token+'_buff_skills.json'if args.temporary
        else'ecf7116d434d4b1eb65593a35afe7236_books_skills.json')
    raw=source.read_bytes();data=json.loads(raw);ids=set()
    for row in data['conditions']['skills']['rows']:
        for fn in row['functions'].values():
            for frame in fn['frames']:
                for op in frame['conditions']+frame['operations']:
                    values=[a['value']for a in op['arguments']]
                    if op['operation_name']=='AddBuff':ids.add(int(values[2]))
                    elif op['operation_name']=='IsHaveBuff'and values[1]=='ID':ids.add(int(values[2]))
    definition_source=HERE/'static/mall/fashion_resources'/(args.session+'_temporary_buffs.json'if args.temporary
        else'ecf7116d434d4b1eb65593a35afe7236_book_buffs.json')
    request=dict(exact_buff_ids=sorted(ids),source=dict(path=str(source.relative_to(HERE)),sha256=hashlib.sha256(raw).hexdigest()),
                 definitions_source=str(definition_source.relative_to(HERE)))
    paths=[Path(__file__),source,*([definition_source]if args.extra else[])]
    sources=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    bounds=dict(original.BoundedRead.__call__.__globals__,MAX_BYTES=96*1024*1024,MAX_SECONDS=60)
    init=types.FunctionType(original.BoundedRead.__init__.__code__,bounds);init.__kwdefaults__=original.BoundedRead.__init__.__kwdefaults__
    bounded=type('FashionBuffRead',(),{'__init__':init,'__call__':types.FunctionType(original.BoundedRead.__call__.__code__,bounds)})
    runner=types.FunctionType(original.run.__code__,dict(original.run.__globals__,load_request=lambda:request,
        source_hashes=sources,capture=capture_categories if args.extra else capture,BoundedRead=bounded,MAX_BYTES=96*1024*1024,MAX_SECONDS=60))
    result=runner(args.session)
    suffix=('_temporary_buff_categories.json'if args.extra else'_temporary_buffs.json')if args.temporary else('_book_buff_categories.json'if args.extra else'_book_buffs.json')
    destination=HERE/'static/mall/fashion_resources'/(args.session+suffix)
    with destination.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(destination)


if __name__=='__main__':main()
