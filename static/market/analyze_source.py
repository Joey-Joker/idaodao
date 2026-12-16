from pathlib import Path
import json,collections
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
SOURCE=ROOT/'static/feature_resources/runtime_20261030_162425/items.jsonl'
events=[json.loads(l).get('payload',{}) for l in SOURCE.read_text(encoding='utf-8').splitlines()]
rows=[r for e in events if e.get('kind')=='npc_shop_batch' for r in e['rows']]
meta=json.loads((HERE/'market_shop_metadata.json').read_text(encoding='utf-8'))['shops']
for key,m in meta.items():
    own=[r for r in rows if int(key) in r['shop_ids']]
    simple=[r for r in own if not any(r[k] for k in ('show_condition','buy_condition','time_limit_condition','confirm_condition','limited','personal_limit','combine_limit','reference_price','suit_subitems'))]
    print(key,m['szName'],'total',len(own),'simple',len(simple),'currencies',collections.Counter(tuple(c['money_type'] for c in r['costs']) for r in own).most_common(3))
print('conditions',collections.Counter(r['buy_condition'] for r in rows).most_common(12))
print('stock',collections.Counter((r['limited'],r['personal_limit'],r['personal_inventory_max'],r['refresh_mode'],r['refresh_parameter'],r['refresh_min'],r['refresh_max'],r['init_num']) for r in rows).most_common(10))
print('pvp examples',json.dumps([r for r in rows if 4057 in r['shop_ids']][:1],ensure_ascii=False,indent=2))
