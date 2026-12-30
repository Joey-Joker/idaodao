"""Validate the complete passive snapshot and export original Longzhu rows."""
import hashlib,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SOURCE=ROOT/'static/cultivation/runtime_20261031_205835/events.jsonl'
COUNTS={'EquipPosTeJiLevelTable':112,'TeJiItemTable':4,'EquipTeJiTable':1439,'EquipTeJiBehaviorDecoTable':125}
def main():
    events=[json.loads(line).get('payload',{})for line in SOURCE.read_text(encoding='utf-8').splitlines()]
    tables={}
    for name,count in COUNTS.items():
        done=[e for e in events if e.get('kind')=='longzhu_table_done'and e['table']==name]
        begin=[e for e in events if e.get('kind')=='longzhu_table_begin'and e['table']==name]
        rows=[r for e in events if e.get('kind')=='longzhu_table_batch'and e['table']==name for r in e['rows']]
        if len(done)!=1 or len(begin)!=1 or done[0]['errors'] or done[0]['count']!=count or len(rows)!=count:raise ValueError('Incomplete snapshot '+name)
        if [r['index']for r in rows]!=list(range(count)):raise ValueError('Missing row index '+name)
        tables[name]=[{k:v for k,v in row.items()if k not in ('index','address')}for row in rows]
    plain=json.loads((HERE/'plain_tables.json').read_text(encoding='utf-8'))
    for table in plain:
        if table['table']not in tables:continue
        original=[{k:v for k,v in row.items()if k!='source_offset'}for row in table['rows']]
        if tables[table['table']]!=original:raise ValueError('Passive table differs from plain source '+table['table'])
    teji={r['iId']:r for r in tables['EquipTeJiTable']};decos={r['mID']:r for r in tables['EquipTeJiBehaviorDecoTable']}
    if len(teji)!=1439 or len(decos)!=125:raise ValueError('Duplicate original IDs')
    for row in tables['EquipPosTeJiLevelTable']:
        initial=teji[row['iInitialTeJiID']]
        if not initial['bNewTeJi'] or initial['iLevel']!=0 or initial['nCareer']!=row['eCareer']or initial['nEquipPos']!=row['nPosition']:raise ValueError('Initial heart link mismatch')
    for row in teji.values():
        if any(i not in decos for i in row['iBehaviorDecoIDArray']):raise ValueError('Missing original decorator')
    for row in decos.values():
        if len(row['mBehaviorsArray'])!=len(row['mBehaviorDecoratorsArray'])or len(row['mBuffsArray'])!=len(row['mBuffDecoBehaviorsArray']):raise ValueError('Mismatched decorator arrays')
    catalog=dict(schema='original-longzhu-resources',version=1,source=str(SOURCE),
       source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),counts=COUNTS,tables=tables,
       checks=['four complete 0-error passive tables','all indices consecutive','112 slot and4 material rows equal original binary source',
          '112 defaults join exact career/position/new/level0','all behavior decorators resolve','behavior/buff paired arrays same length'],
       limits=['Original upgrade currency priority and material eligibility still require native consumer evidence.',
          'Legacy and bNewTeJi rows must not share a guessed level threshold or next-row cost policy.',
          'mSkillID/decorateSkillGroupId are preserved; do not automatically learn a skill because a decorator references it.'])
    (HERE/'catalog.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
    print(COUNTS);print('new_heart_rows',sum(bool(r['bNewTeJi'])for r in teji.values()))
if __name__=='__main__':main()
