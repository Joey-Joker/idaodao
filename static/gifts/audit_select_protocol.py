"""Read-only saved-resource/native-code audit; no live process access."""
from pathlib import Path
import collections, contextlib, hashlib, json, sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
source=ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl'
events=[json.loads(s).get('payload',{}) for s in source.read_text(encoding='utf8').splitlines()]
rows=[r for e in events if e.get('kind')=='gift_item_rows' for r in e['rows']
      if r['other_effect'].strip()=='ItemUseSelectMultiReward()']
ids=sorted({x for r in rows for x in r['use_rewards']})
doc={'schema':'audited-original-select-reward-requests','version':1,
     'source':str(source),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
     'item_count':len(rows),'reward_count':len(ids),'ids':ids,
     'items':{str(r['id']):{k:r[k] for k in ('id','name','min_level','max_level','condition','use_num',
        'other_effect','multi_select','choose_num','use_rewards','cost_item','cost_item_id','cost_item_counts')}
        for r in rows},
     'read_options':{'all':False,'ids':ids},
     'boundary':'IDs reference CommonRewardPtt; they are not item-template IDs. No original award content inferred.'}
(HERE/'select_reward_ids.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
print('items',len(rows),'unique rewards',len(ids),'choose',collections.Counter(r['choose_num'] for r in rows))
sys.path.insert(0,str(ROOT/'static'))
import current_listen_static as native
with (HERE/'select_protocol_native.txt').open('w',encoding='utf8') as f, contextlib.redirect_stdout(f):
    print('Historical captured code source:',native.DUMP_PATH)
    print('SHA256:',hashlib.sha256(native.DUMP).hexdigest())
    for va,size in [(0x2342500,0x1300),(0x2343b70,0x1100),(0x2345000,0x700),
                    (0x1def250,0x900),(0x196d430,0x350)]:
        native.dis(va,size)
print(HERE/'select_reward_ids.json')
print(HERE/'select_protocol_native.txt')
