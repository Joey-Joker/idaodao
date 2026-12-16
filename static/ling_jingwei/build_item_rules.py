"""Whitelist only original LuaAddChess(id,GetItemBatchUseCount()) item effects.

No Lua is executed. A single literal notice is ignored as presentation; all
functional fields and the literal Chess ID are audited before producing rules.
"""
from pathlib import Path
import json,re,hashlib,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from native_jingwei_catalog import tables
EFFECT=re.compile(r'\s*LuaSendNotice\(\s*"[^"\\]*"\s*\.\.\s*GetItemBatchUseCount\(\s*\)\s*\.\.\s*"[^"\\]*"\s*\)\s*LuaAddChess\(\s*(\d+)\s*,\s*GetItemBatchUseCount\(\s*\)\s*\)\s*')
def audit(row):
    match=EFFECT.fullmatch(row.get('other_effect',''))
    if not match:raise ValueError('unknown Chess item effect')
    empty=('condition','other_batch_effect','client_effect','preprocess','skill','quest','extra_type','extra_param','multi_select','choose_num','use_rewards','jingwei_drop_ctrl','reward_id','cost_item','cost_item_id','cost_item_counts','cooldown','active_open')
    if any(row.get(k) for k in empty):raise ValueError('unsupported Chess item extra behavior')
    if row['ext_param_type']!=36 or row['type_param'] or row['binding'] or row['use_num']!=1 or row['careers']!=[-1] or row['sex']!=[1,2,3]:raise ValueError('Chess item use domain mismatch')
    tid=row['id'];pid=int(match[1]);matches=[r for r in tables()['ChessPieceCfgTable'] if int(r['iItemID'])==tid]
    if len(matches)!=1 or int(matches[0]['iID'])!=pid:raise ValueError('LuaAddChess does not match original item mapping')
    return {'piece_id':pid,'min_level':row['min_level'],'max_level':row['max_level'],'max_batch':row['batch_max'],'effect':'LuaAddChess','source_item_id':tid}
def run():
    source=HERE/'item_rows.json';items={};rejected=[]
    for row in json.loads(source.read_text(encoding='utf8')):
        try:items[str(row['id'])]=audit(row)
        except ValueError as error:rejected.append({'id':row['id'],'error':str(error)})
    path=HERE.parents[0]/'cultivation/runtime_20261031_000943/events.jsonl'
    result={'schema':'audited-original-chess-item-use','version':1,'source':{'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'rows_sha256':hashlib.sha256(source.read_bytes()).hexdigest()},'items':items,'rejected':rejected}
    (HERE/'item_use_rules.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print('Audited',len(items),'rejected',len(rejected));print('45000101:',items.get('45000101'))
if __name__=='__main__':run()
