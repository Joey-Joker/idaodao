from pathlib import Path
import collections,json,re
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'static/feature_resources/runtime_20261030_145219/items.jsonl'
rows=[r for line in SOURCE.read_text(encoding='utf-8').splitlines() for r in json.loads(line).get('payload',{}).get('rows',[])]
calls=re.compile(r'\s*AddGoods\(\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*(true|false)\s*)?\)\s*;?\s*')
simple=[]
for r in rows:
    text=r['other_effect'];offset=0;grants=[]
    while offset<len(text):
        m=calls.match(text,offset)
        if not m:break
        offset=m.end();grants.append(m.groups())
    if text and offset==len(text) and grants:simple.append((r,grants))
print('total',len(rows),'pure AddGoods',len(simple))
print('gates',collections.Counter((r['use_num'],r['condition'],r['extra_type'],r['extra_param'],r['min_level'],r['multi_select'],r['cost_item']) for r,_ in simple).most_common(18))
print('effects',collections.Counter(re.split(r'[\s(]',r['other_effect'])[0] for r in rows if r['other_effect']).most_common(25))
print('targets sample',[(r['id'],r['name'],g) for r,g in simple[:12]])
(Path(__file__).parent/'item_gift_rows.json').write_text(json.dumps({'source':str(SOURCE),'items':{str(r['id']):r for r in rows}},ensure_ascii=False,indent=2),encoding='utf-8')
