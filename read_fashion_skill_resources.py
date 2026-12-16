"""Read original wardrobe skill closures from one owned offline client."""
from pathlib import Path
import argparse,hashlib,json,re,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/mall/fashion_resources/fashion_catalog.json'


def read_additional_categories(rd,row):
    vector=bytes.fromhex(row['raw_hex'])[0x10:0x28]
    b,e,c=struct.unpack('<QQQ',vector)
    if e<b or c<e or(e-b)%4 or e-b>4096:raise ValueError('Original skill additional-category vector bounds')
    raw=rd(b,e-b)if e>b else b''
    if rd(int(row['definition'],16)+0x10,24)!=vector:raise ValueError('Original skill additional categories changed')
    if e>b and rd(b,e-b)!=raw:raise ValueError('Original skill additional-category contents changed')
    return list(struct.unpack('<'+'i'*((e-b)//4),raw))


def capture(rd,base,proof,exe_hash,request):
    q=lambda p:struct.unpack('<Q',rd(p,8))[0]
    world=q(base+0x6ae5058);table=q(world+0x798)
    header=rd(table+0x78,24);begin,end,capacity=struct.unpack('<QQQ',header)
    if not begin or end<begin or capacity<end or(end-begin)%0x1d8 or end-begin>8192*0x1d8:
        raise ValueError('Original FashionSetTable vector bounds')
    sets=[]
    for pointer in range(begin,end,0x1d8):
        raw=rd(pointer,0x1d8)
        b,e,c=struct.unpack_from('<QQQ',raw,0x18)
        if e<b or c<e or(e-b)%4 or e-b>35*4:raise ValueError('Fashion set equipment vector bounds')
        equips=list(struct.unpack('<'+'i'*((e-b)//4),rd(b,e-b)))if e>b else[]
        name=raw[8:24];flag=name[15];length=struct.unpack_from('<I',name,8)[0]if flag&128 else 15-flag
        if not 0<=length<=4096:raise ValueError('Fashion set name bounds')
        name=(rd(struct.unpack_from('<Q',name)[0],length)if flag&128 else name[:length]).decode('utf8')
        sets.append(dict(id=struct.unpack_from('<i',raw)[0],name=name,fashions=equips,
                         spell_id=struct.unpack_from('<i',raw,0x118)[0],buff_id=struct.unpack_from('<i',raw,0x11c)[0],
                         raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest()))
    if rd(table+0x78,24)!=header:raise ValueError('FashionSetTable changed')
    request=dict(request,skill_ids=sorted(set(request['skill_ids'])|{s['spell_id']for s in sets if s['spell_id']}))
    from static.shenbing import active_resource_reader as skills
    namespace=dict(skills.read_active_resources.__globals__,load_request=lambda:request,
                   MAX_BYTES=32*1024*1024,MAX_ROWS=2048)
    reader=types.FunctionType(skills.read_active_resources.__code__,namespace)
    reader.__kwdefaults__=dict(skills.read_active_resources.__kwdefaults__,max_seconds=20.)
    data=reader(rd,base)
    for row in data['rows']:
        row['additional_categories']=read_additional_categories(rd,row)
    from static.combat.skill_cd_binding_reader import read_skill_cd_bindings
    cooldowns=read_skill_cd_bindings(rd,base,request['skill_ids'])
    return dict(conditions=dict(sets=sets,skills=data,cooldowns=cooldowns,capture_complete=data['capture_complete']))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True)
    mode=parser.add_mutually_exclusive_group();mode.add_argument('--books',action='store_true');mode.add_argument('--buff-skills',action='store_true')
    parser.add_argument('--buff-source',action='append',default=[])
    args=parser.parse_args()
    if args.buff_source and not args.buff_skills:parser.error('--buff-source requires --buff-skills')
    source=(HERE/'static/mall/fashion_resources/ecf7116d434d4b1eb65593a35afe7236_book_buffs.json'if args.buff_skills
            else HERE/'static/gifts/item_gift_rows.json'if args.books else SOURCE)
    raw=source.read_bytes();catalog=json.loads(raw)
    if args.buff_skills:
        ids=set()
        for document in[catalog,*[json.loads((HERE/p).read_bytes())for p in args.buff_source]]:
            if not document['capture_complete']:raise ValueError('Incomplete original Buff skill references')
            ids.update(int(op['arguments'][0 if op['operation_name']=='LearnSkill'else 2]['value'])
                for part in document['conditions']['parts']for row in part['rows']for fn in row['functions'].values()
                for frame in fn['frames']for op in frame['operations']if op['operation_name']in('LearnSkill','CastSkill'))
    elif args.books:
        books={k:r for k,r in catalog['items'].items()if re.fullmatch(r'\s*LearnSpell\(\d+\)(?:[\s;]+LearnSpell\(\d+\))*[\s;]*',r['other_effect'])}
        ids={int(v)for r in books.values()for v in re.findall(r'LearnSpell\((\d+)\)',r['other_effect'])}
    else:ids={r['spell_id']for r in catalog['fashions'].values()if r['spell_id']}
    request=dict(skill_ids=sorted(ids),source=dict(path=str(source.relative_to(HERE)),sha256=hashlib.sha256(raw).hexdigest()))
    paths=[Path(__file__),source,HERE/'static/shenbing/active_resource_reader.py',*[HERE/p for p in args.buff_source]]
    sources=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    bounds=dict(original.BoundedRead.__call__.__globals__,MAX_BYTES=64*1024*1024,MAX_SECONDS=60)
    init=types.FunctionType(original.BoundedRead.__init__.__code__,bounds);init.__kwdefaults__=original.BoundedRead.__init__.__kwdefaults__
    bounded=type('FashionSkillRead',(),{'__init__':init,'__call__':types.FunctionType(original.BoundedRead.__call__.__code__,bounds)})
    namespace=dict(original.run.__globals__,load_request=lambda:request,source_hashes=sources,
                   capture=capture,BoundedRead=bounded,MAX_BYTES=64*1024*1024,MAX_SECONDS=60)
    runner=types.FunctionType(original.run.__code__,namespace)
    destination=HERE/'static/mall/fashion_resources'/(args.session+('_buff_skills.json'if args.buff_skills else'_books_skills.json'if args.books else'_sets_skills.json'))
    result=runner(args.session)
    with destination.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(destination)


if __name__=='__main__':main()
