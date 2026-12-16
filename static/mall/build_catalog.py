"""Join original live CommodityTable fields with typed Item tables, no invented price."""
from pathlib import Path
import sys,json,struct,collections
HERE=Path(__file__).resolve().parent
def s32(v):return v-2**32 if v>=2**31 else v
def inline(raw,off):
    tag=raw[off+15]
    if tag&128:return None
    n=15-tag
    try:return raw[off:off+n].decode('utf-8') if 0<=n<=15 else None
    except UnicodeDecodeError:return None
def build(*paths):
    goods_by_id={};items={}
    for path in paths:
      seen_goods=set();seen_items=set()
      for line in Path(path).read_text(encoding='utf-8').splitlines():
        p=json.loads(line).get('payload',{})
        if p.get('kind')=='mall_commodity_batch':
            for r in p['rows']:
                if r['id'] in seen_goods:raise ValueError('duplicate commodity in snapshot')
                seen_goods.add(r['id']);goods_by_id[r['id']]=r
        if p.get('kind')=='mall_item_resource_batch':
            for r in p['rows']:
                if r['template_id'] in seen_items:raise ValueError('duplicate typed item in snapshot')
                seen_items.add(r['template_id']);items[str(r['template_id'])]=r
    goods=list(goods_by_id.values())
    if not goods or not items:raise ValueError('both original goods and item resources required')
    out=[]
    for r in goods:
        raw=struct.pack('<120I',*r['raw_words'])
        def i(off):return struct.unpack_from('<i',raw,off)[0]
        def b(off):return raw[off]
        if len(r['item_ids'])!=len(r['item_counts']):raise ValueError('mismatched native reward arrays')
        fields=dict(id=r['id'],items=[dict(template_id=tid,count=n) for tid,n in zip(r['item_ids'],r['item_counts'])],
            price=i(0x60),currency_id=i(0x64),is_free=b(0x68),use_discount=i(0x6c),discount=i(0x70),bound=b(0x78),
            sell_duration=i(0x90),sell_time_type=i(0x94),server_limit_period=i(0xf0),server_limit_count=i(0xf4),
            personal_limit_period=i(0xf8),personal_limit_count=i(0xfc),combine_limit=b(0x100),combine_limit_cfg=i(0x104),
            buy_condition=r.get('buy_condition',inline(raw,0x108)),buy_exec=r.get('buy_exec',inline(raw,0x128)),
            off_sell=b(0x139),step_price_id=i(0x158),show_in_store=b(0x17a),show_in_store_client=b(0x17b),
            max_accumulate_count=i(0x198),
            buy_from_daojucheng=b(0x17d),accumulate_limit=b(0x184),
            item_name=r.get('item_name',inline(raw,0xb8)))
        if not fields['item_name']:
            fields['display_name_fallback']='+'.join(items.get(str(t),{}).get('name') or str(t) for t in r['item_ids'])
        fields['all_items_in_typed_catalog']=all(str(t) in items for t in r['item_ids'])
        fields['effective_base_price']=fields['discount'] if fields['use_discount'] != 0 else fields['price']
        out.append(fields)
    if len({r['id'] for r in out})!=len(out):raise ValueError('duplicate commodity IDs')
    source=[str(Path(path).resolve()) for path in paths]
    doc={'schema':'tianya-original-mall-catalog','version':1,'source':source[0] if len(source)==1 else source,
         'evidence':'world+CA0 vector78 stride1E0; commodity_fields.json/native reflection4a69dde..4a6dc00',
         'currencies':{'0':'DianQuan','1':'DianQuanBinding','2':'Score'},
         'notes':['All price/bound/limit values copied from original native resource; eligibility and dynamic price evaluation are separate.',
                  'Long heap strings require the updated runtime reader; null is unknown, never an empty condition.',
                  'sell_cost in item_catalog is not mall price; item ext_param_type is not the NormalItem wire subtype.'],
         'effective_base_price_rule':'Native 2EF8588/2EFBD73/2EFF60E select row+70 iff row+6C nonzero, otherwise row+60. Step-price and first-buy rules are separate.',
         'products':out}
    (HERE/'catalog.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    (HERE/'item_catalog.json').write_text(json.dumps({'schema':'tianya-native-item-resources','version':1,'source':source[0] if len(source)==1 else source,'items':items},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'products':len(out),'items':len(items),'currency_counts':dict(collections.Counter(r['currency_id'] for r in out)),
                      'not_off_sell':sum(not r['off_sell'] for r in out),'visible_client':sum(bool(r['show_in_store_client']) for r in out)},ensure_ascii=False))
if __name__=='__main__':build(*sys.argv[1:])
