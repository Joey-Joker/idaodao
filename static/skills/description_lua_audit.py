from pathlib import Path
import json,re,collections
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
p=ROOT/'analysis/codex_takeover/static/feature_resources/runtime_20261031_220941/items.jsonl'
rows=json.loads(p.read_text(encoding='utf-8').splitlines()[0])['payload']['rows']
out=[]
def text(row,key):return bytes.fromhex(row.get(key,{}).get('hex','')).decode('utf-8','replace')
for r in rows:
    raw=text(r,'tips');a=raw.find('###')
    # Lua string.find exact ### has same split meaning for UTF-8 bytes.
    detailed=raw if a<0 else raw[:a]
    simple=raw if a<0 else raw[a+3:]
    out.append({'id':r['id'],'name':text(r,'name'),'original_characters':len(raw),'delimiter_count':raw.count('###'),'detailed_characters':len(detailed),'simple_characters':len(simple),'castgroup':bool(re.search(r'\[CastGroup\]',raw)),'newskillvalue':'[NewSkillValue]' in raw,'skillvalue':'SkillValue(' in raw,'tips':raw,'detailed':detailed,'simple':simple})
summary={'rows':len(out),'nonempty':sum(bool(x['tips']) for x in out),'empty_detailed':[(x['id'],x['name']) for x in out if not x['detailed']],'empty_simple':[(x['id'],x['name']) for x in out if not x['simple']],'delimiters':dict(collections.Counter(x['delimiter_count'] for x in out)),'dynamic_rows':sum(x['castgroup'] or x['newskillvalue'] or x['skillvalue'] for x in out),'plain_rows':sum(not(x['castgroup'] or x['newskillvalue'] or x['skillvalue']) and bool(x['tips']) for x in out),'source':str(p)}
(HERE/'description_lua_audit.json').write_text(json.dumps({'summary':summary,'rows':out},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps([x for x in out if x['id'] in [18102001,16101001,15301001,17102001]],ensure_ascii=False,indent=2))
