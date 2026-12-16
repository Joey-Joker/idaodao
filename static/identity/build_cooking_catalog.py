import json,re,xml.etree.ElementTree as ET,hashlib,collections
from pathlib import Path
H=Path(__file__).resolve().parent;D=json.loads((H/'resource_inventory.json').read_text(encoding='utf8'))
def read(name):
 r=next(x for x in D['objects'] if x['object_name']==name)
 b=(H/r['file']).read_bytes();s=b.decode('utf8');s=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',s);return ET.fromstring(s),{k:r[k] for k in ('object_name','offset','sha256','file','bytes')}
sections={};sources={}
for section,name,tag,key in [
 ('recipes','Data.Table.Cook.CookBookTable','m_Items','iRecipeId'),
 ('materials','Data.Table.Cook.CookMaterialTable','m_Items','iMaterialID'),
 ('practice_decos','Data.Table.Cook.CookPracticeDecoCfgTable','m_vInfo','iId'),
 ('boxes','Data.Table.Cook.CookMingYuBoxTable','m_Items','iBoxId'),
 ('practice_levels','Data.Table.Practice.PracticeLevelTable','mPracticeLevelRes','nID'),
 ('practice_actions','Data.Table.Practice.PracticePlayTable','mPracticePlayRes','enumPlayType'),
 ('practice_common','Data.Table.Practice.PracticeCommTable','mPracticeCommRes','fHuoliToLilianRatio'),
 ('identity_talents','Anonymous.IdentityTalentTable','m_Items','iID')]:
 root,src=read(name);a=[dict(e.attrib) for e in root.iter(tag) if key in e.attrib]
 if section.startswith('practice_') and section not in ('practice_common','practice_decos'):a=[e for e in a if e.get('enumPlayType')=='RES_PRACTICE_PLAY_TYPE_COOK']
 if section=='identity_talents':a=[e for e in a if e.get('enIdentityType')=='IDENTITY_TYPE_CHU_SHI']
 assert len({e[key] for e in a})==len(a),(section,'duplicate key')
 sections[section]={e[key]:e for e in a};sources[section]=src
out={'schema':'original-cooking-resource-catalog-v1','version':1,'sources':sources,**sections,
 'semantics':{'raw_attributes':'All values are original XML strings. Absent attributes remain absent, no numerical defaults or formulas synthesized.',
 'material_level_gate':'native 1929629 calls practice getter with enum9, 1929636 compares material+30 unlock level to result+4; not player actor level',
 'recipe_unlock':'native 2A4EF18..33 and 30F7D06..51 compare stored per-recipe prof against CookBook+38; if lower UI submits recipe_id0',
 'prof_sync':'native 30F57A4..AD assigns received prof to map value; it is an absolute value, not increment',
 'missing':'Server recipe discovery/prof-award formula; server free-mode full category/priority matcher; bonfire/cook talent critical probability composition; MingYu drop-table draw policy not proven.'}}
(H/'cooking_catalog.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
print({k:len(v) for k,v in sections.items()})
