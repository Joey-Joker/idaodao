"""774种商城词缀材料的原始适用部位、费用向量和名称；只读。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
LAYOUT=HERE/'static/affix/affix_item_cfg_layout_20261111.json'
SCALARS=HERE/'static/affix/affix_item_cfg_scalars_20261111.json'


def capture(read,base,proof,exe_hash,request):
    def u64(address):return struct.unpack('<Q',read(address,8))[0]
    def ints(raw,offset):
        begin,end,capacity=struct.unpack_from('<QQQ',raw,offset)
        if not begin<=end<=capacity or(end-begin)%4 or capacity-begin>4096:raise ValueError('Original affix int vector bounds')
        data=read(begin,end-begin)if end>begin else b''
        if end>begin and read(begin,end-begin)!=data:raise ValueError('Original affix vector changed')
        return list(struct.unpack('<'+str(len(data)//4)+'i',data))
    def text(raw,offset):
        data=raw[offset:offset+16];tag=data[15]
        length=struct.unpack_from('<I',data,8)[0]if tag&128 else 15-tag
        if not 0<=length<=8192:raise ValueError('Original affix string size')
        if not tag&128:return data[:length].decode('utf8')
        pointer=struct.unpack_from('<Q',data)[0];body=read(pointer,length)
        if read(pointer,length)!=body:raise ValueError('Original affix string changed')
        return body.decode('utf8')
    world_slot=base+0x6ee5058-0x400000;world=u64(world_slot);holder=u64(world+0x2688);table=u64(holder)
    header=read(table+0x20,24);begin,end,capacity=struct.unpack('<QQQ',header)
    if not 0x10000<=begin<=end<=capacity or(end-begin)%0xb8 or end-begin>1000000:raise ValueError('Original affix item table bounds')
    raw=read(begin,end-begin);layout=json.loads(LAYOUT.read_bytes());source=json.loads(SCALARS.read_bytes())
    wanted=set(request['item_ids']);items={}
    for offset in range(0,len(raw),0xb8):
        row=raw[offset:offset+0xb8];tid=str(struct.unpack_from('<i',row)[0])
        if tid not in wanted:continue
        values={name:struct.unpack_from('<i',row,field['offset'])[0]for name,field in layout['fields'].items()
            if name not in('AllowEquipPosArray','AllowPosArray','CostItemArray','CostItemNumArray','szAffixName','szUpgradeDesc','canReplace','isMaterialAffix')}
        values.update(canReplace=row[0x4c],isMaterialAffix=row[0x4d])
        if values!=source['items'][tid]or tid in items:raise ValueError('Original affix item scalar mismatch: '+tid)
        values.update({name:ints(row,layout['fields'][name]['offset'])for name in('AllowEquipPosArray','AllowPosArray','CostItemArray','CostItemNumArray')})
        values.update({name:text(row,layout['fields'][name]['offset'])for name in('szAffixName','szUpgradeDesc')})
        items[tid]=values
    if set(items)!=wanted:raise ValueError('Original affix item rows missing')
    if u64(world_slot)!=world or u64(world+0x2688)!=holder or u64(holder)!=table or read(table+0x20,24)!=header or read(begin,end-begin)!=raw:
        raise ValueError('Original affix item table changed')
    return dict(conditions=dict(capture_complete=True),stable=True,items=items,missing_items=[],
        boundary='Original configuration only; native requests, persistence and attribute application still require restoration.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True)
    parser.add_argument('--scope',choices=('mall','upgrades','refine','wash'),default='mall');args=parser.parse_args()
    suffix={'mall':'_item_rules.json','upgrades':'_upgrade_item_rules.json','refine':'_refine_item_rules.json','wash':'_wash_item_rules.json'}[args.scope]
    out=HERE/'static/affix'/(args.session+suffix)
    if out.exists():raise FileExistsError('Retained affix item rule capture already exists')
    closure=HERE/'static/affix/affix_upgrade_closure_20261112.json'
    scalars=json.loads(SCALARS.read_bytes())
    selected=(scalars['mall_wanted']if args.scope=='mall'else json.loads(closure.read_bytes())['closure_ids']if args.scope=='upgrades'
              else sorted((key for key,row in scalars['items'].items()if row['iType']==0),key=int))
    scope=HERE/'static/affix/affix_refine_scope_20261112.json'
    if args.scope=='wash':selected=json.loads(scope.read_bytes())['rule_ids']
    request=dict(item_ids=selected)
    paths=[Path(__file__),Path(original.__file__),LAYOUT,SCALARS]
    if args.scope=='upgrades':paths.append(closure)
    if args.scope=='wash':paths.append(scope)
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:request,capture=capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    result=types.FunctionType(original.run.__code__,namespace)(args.session);result['schema']='owned-affix-mall-item-rules-v1'
    result['scope']=args.scope
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print('read_only',result['read_only'],'items',len(result['items']),'bytes',result['bytes_read'])
