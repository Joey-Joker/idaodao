"""只读指定 owned 离线会话内七期神池兑换货架，不访问角色或存档。"""
from pathlib import Path
import argparse,hashlib,json,struct,time,types,xml.etree.ElementTree as ET
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
OUT=HERE/'static/fitting_lottery'
SHOPS=(4403,4416,4419,4423,4427,4435,4444)
MAX_BYTES=32*1024*1024
MAX_SECONDS=20

class BoundedRead:
    def __init__(self,raw_read):
        self.raw_read=raw_read;self.started=time.monotonic();self.deadline=self.started+MAX_SECONDS
        self.bytes_read=0;self.calls=0;self.last_read_at=self.started
    def __call__(self,address,size):
        if (type(address)is not int or not 0x10000<=address<0x800000000000 or type(size)is not int or size<0 or
            address+size>0x800000000000 or self.bytes_read+size>MAX_BYTES or time.monotonic()>self.deadline):
            raise ValueError('Owned ShopItem read address/32MiB/20second boundary')
        result=[]
        for offset in range(0,size,4096):
            n=min(4096,size-offset);data=self.raw_read(address+offset,n)
            if type(data)is not bytes or len(data)!=n:raise ValueError('Partial owned shop resource read')
            self.bytes_read+=n;self.calls+=1;self.last_read_at=time.monotonic()
            if self.last_read_at>self.deadline:raise ValueError('Owned shop resource read deadline')
            result.append(data)
        return b''.join(result)

def capture(read,base,proof,exe_hash,request):
    def u64(p):return struct.unpack('<Q',read(p,8))[0]
    def vec(raw,offset,kind='i'):
        begin,end,capacity=struct.unpack_from('<QQQ',raw,offset)
        if end<begin or capacity<end or (end-begin)%4 or capacity-begin>16384:raise ValueError('Shop vector bounds')
        n=(end-begin)//4
        return list(struct.unpack('<'+str(n)+kind,read(begin,end-begin)))if n else []
    def cstring(pointer):
        if pointer==0:return ''
        data=b''
        for offset in range(0,8192,16):
            part=read(pointer+offset,16);data+=part
            if b'\0'in part:return data.split(b'\0',1)[0].decode('utf8')
        raise ValueError('Shop condition string boundary')
    def sso(raw,offset):
        data=raw[offset:offset+16];tag=data[15]
        n=struct.unpack_from('<I',data,8)[0]if tag&128 else 15-tag
        if not 0<=n<=8192:raise ValueError('Shop QString boundary')
        return (read(struct.unpack_from('<Q',data)[0],n)if tag&128 else data[:n]).decode('utf8')
    world_slot=base+0x6ee5058-0x400000;world=u64(world_slot);table=u64(world+0x558)
    head=read(table+0x78,24);begin,end,capacity=struct.unpack('<QQQ',head)
    if end<begin or capacity<end or (end-begin)%0x2a0 or (end-begin)//0x2a0>45000:raise ValueError('Original ShopItem table boundary')
    count=(end-begin)//0x2a0;rows=[]
    for start in range(0,count,64):
        batch=read(begin+start*0x2a0,min(64,count-start)*0x2a0)
        for j in range(len(batch)//0x2a0):
            raw=batch[j*0x2a0:(j+1)*0x2a0];shops=vec(raw,0x208)
            if not set(shops).intersection(SHOPS):continue
            row=dict(shelf_id=struct.unpack_from('<I',raw)[0],item_id=struct.unpack_from('<I',raw,4)[0],
                teji=list(struct.unpack_from('<ii',raw,8)),shop_ids=shops,raw_hex=raw.hex())
            row['costs']=[dict(money_type=struct.unpack_from('<i',raw,off)[0],cost_param1=struct.unpack_from('<i',raw,off+4)[0],
                price_param1=vec(raw,off+8),cost_range=struct.unpack_from('<i',raw,off+0x20)[0],cost_param2=vec(raw,off+0x28))for off in(0x10,0x50,0x90)]
            for name,off in (('add_stock_money_type',0xd0),('add_stock_cost_param1',0xd4),('time_limit_condition',0xe8),
                ('default_buy_num',0x124),('max_buy_num',0x128),('refresh_mode',0x150),('init_num',0x168),
                ('refresh_min',0x16c),('refresh_max',0x170),('inventory_max',0x174),('personal_limit',0x190),
                ('combine_limit_cfg',0x198),('personal_inventory_max',0x19c),('group_id',0x1b0),('pack_num',0x1bc),
                ('sort_order',0x23c),('filter_type',0x240)):
                row[name]=struct.unpack_from('<i',raw,off)[0]
            for name,off in (('bound',0x120),('limited',0x12c),('combine_limit',0x194),('reference_price',0x1b8)):
                row[name]=raw[off]
            for name,off in (('show_condition',0xd8),('buy_condition',0xe0),('buy_condition_tips',0xf8),('confirm_condition',0x108),('confirm_description',0x110)):
                row[name]=cstring(struct.unpack_from('<Q',raw,off)[0])
            for name,off in (('refresh_start',0x130),('refresh_end',0x140),('refresh_parameter',0x158),('inventory_start',0x1a0),
                ('name',0x250),('discount_tip',0x260),('levelup_tip',0x270),('sale_end',0x280)):
                row[name]=sso(raw,off)
            for name,off,kind in (('personal_limit_levels',0x178,'i'),('family_stock',0x1c0,'i'),('suit_subitems',0x1d8,'i'),
                ('bond_price',0x1f0,'f'),('labels',0x220,'i')):
                row[name]=vec(raw,off,kind)
            row['random_weight']=struct.unpack_from('<f',raw,0x1b4)[0]
            rows.append(row)
    if u64(world_slot)!=world or u64(world+0x558)!=table or read(table+0x78,24)!=head:raise ValueError('Original ShopItem source changed')
    if len({r['shelf_id']for r in rows})!=len(rows):raise ValueError('Duplicate original shop shelf')
    return dict(conditions=dict(capture_complete=True),shop_ids=list(SHOPS),total_native_shelves=count,rows=rows,stable=True)

def run(token):
    sources=(Path(__file__),OUT/'shop_row_reflection.txt',OUT/'shop_row_fields.json',HERE/'static/npc/read_npc_shop_catalog.js')
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:{},capture=capture,BoundedRead=BoundedRead,MAX_BYTES=MAX_BYTES,MAX_SECONDS=MAX_SECONDS,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in sources})
    result=types.FunctionType(original.run.__code__,namespace,'read_owned_fitting_shops',original.run.__defaults__)(token)
    result['schema']='owned-fitting-lottery-shop-resources-v1';return result

def build_catalog(result,source):
    shopfile=HERE/'static/mall/Data_Table_ShopTable_ShopTable.xml'
    root=ET.fromstring(shopfile.read_bytes().replace(b'[XlsProp]',b'XlsProp'))
    attrs={e.get('dwShopID'):dict(e.attrib)for e in root.iter('mShops')if e.get('dwShopID')and int(e.get('dwShopID'))in SHOPS}
    items=json.loads((HERE/'static/mall/item_catalog.json').read_text(encoding='utf8'))['items']
    shops={str(s):dict(shop_id=s,attributes=attrs[str(s)],shelf_ids=[])for s in SHOPS};shelves={}
    for row in result['rows']:
        item=items.get(str(row['item_id']))
        blockers=[name for name in('show_condition','buy_condition','time_limit_condition','confirm_condition')if row[name]not in('',0)]
        reasons=list(blockers)
        if item is None:reasons.append('item_definition_not_in_existing_catalog')
        if row['personal_limit']:reasons.append('personal_limit_requires_durable_quota')
        if row['limited']:reasons.append('global_stock_requires_original_stock_rule')
        if row['combine_limit']:reasons.append('combined_limit_requires_shared_quota')
        if sum(bool(c['money_type'])for c in row['costs'])!=1:reasons.append('multiple_cost_components')
        shelf=dict(shelf_id=row['shelf_id'],item_id=row['item_id'],item_name=item['name']if item else None,
            item_kind=item['kind']if item else None,quantity_per_unit=row['pack_num'],shop_ids=row['shop_ids'],costs=row['costs'],
            source=row,condition_blockers=blockers,implementation_requirements=reasons)
        shelves[str(row['shelf_id'])]=shelf
        for sid in row['shop_ids']:
            if str(sid)in shops:shops[str(sid)]['shelf_ids'].append(row['shelf_id'])
    for shop in shops.values():shop['shelf_ids'].sort(key=lambda sid:(shelves[str(sid)]['source']['sort_order'],sid))
    return dict(schema='tianya-original-fitting-lottery-shops-v1',version=1,
        source=dict(snapshot=source.name,snapshot_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
            shop_metadata_file=shopfile.name,shop_metadata_sha256=hashlib.sha256(shopfile.read_bytes()).hexdigest(),
            total_native_shelves=result['total_native_shelves'],filtered_shelves=len(shelves),stride=0x2a0),shops=shops,shelves=shelves)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    original.validate_session(args.session)
    result=run(args.session);dest=OUT/('shop_'+args.session+'_resources.json')
    with dest.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    catalog=build_catalog(result,dest)
    with (OUT/'shop_catalog.json').open('x',encoding='utf8')as stream:json.dump(catalog,stream,ensure_ascii=False,indent=2)
    print(dest)
    print('Shops/shelves',len(catalog['shops']),len(catalog['shelves']))
