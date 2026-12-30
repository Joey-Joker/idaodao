from pathlib import Path
import json,re,xml.etree.ElementTree as ET,hashlib,collections
H=Path(__file__).resolve().parent;ROOT=H.parents[3]
ENUM={k:i+1 for i,k in enumerate(('CRAFT_ATLAS','CRAFT_MAIN_WEAPON','CRAFT_ASSIST_WEAPON','CRAFT_SECRET_WEAPON','CRAFT_HEAD','CRAFT_BODY','CRAFT_WAIST','CRAFT_HAND','CRAFT_PRIMER_SHIRT','CRAFT_FOOT','CRAFT_NECK','CRAFT_FINGER','CRAFT_WRIST_ACCESSORY','CRAFT_HORSE_EQUIP','CRAFT_YI_RONG','CRAFT_MEDICINE','CRAFT_FURNITURE','CRAFT_COOKING','CRAFT_NPC','CRAFT_DONGJIAN'))}
def parse(p):return ET.fromstring(re.sub(r'\s+\[[^\]]+\]="[^"]*"','',p.read_text(encoding='utf8')))
def src(p):return {'file':str(p.relative_to(H)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
sources={};recipes={}
a=json.loads((H/'craft_resource_audit.json').read_text(encoding='utf8'))
for s in a['sources']:
 p=H/'resource_tables'/s['file'];assert src(p)['sha256']==s['sha256'];sources[str(p.relative_to(H))]=src(p)
 for e in parse(p).iter('m_vInfo'):
  if 'nRecipeID'not in e.attrib:continue
  raw=dict(e.attrib);rid=raw['nRecipeID'];assert rid not in recipes
  recipes[rid]={'raw':raw,'source':str(p.relative_to(H))}
sections={}
for name,p,tag,key in [
 ('skills',H/'craft_extra/Data.Table.Craft.CraftSkillTable_443652425.xml','m_vInfo','iID'),
 ('levels',H/'craft_extra/Data.Table.Manufacture.ManufactureLevelTable_1071658255.xml','m_Items','iID'),
 ('groups',H/'craft_extra/Data.Table.Craft.CraftRecipeNameTable_1418388376.xml','m_vInfo','iID'),
 ('config',H/'craft_extra/ManufactureCfgTable_1479378552.xml','m_Items','iCreatePointMax')]:
 sources[str(p.relative_to(H))]=src(p);rows=[dict(e.attrib)for e in parse(p).iter(tag)if key in e.attrib];assert len({r[key]for r in rows})==len(rows);sections[name]={r[key]:r for r in rows}
itemp=ROOT/'analysis/codex_takeover/static/mall/item_catalog.json';items=json.loads(itemp.read_text(encoding='utf8'))['items'];refs=set()
for r in recipes.values():
 for field in ('nItemID','nProductId','nCatalystId'):
  refs.update(int(v)for v in r['raw'].get(field,'').split(';')if v.isdecimal()and int(v)>0)
itemrefs={str(t):{'known':str(t)in items,'kind':items.get(str(t),{}).get('kind'),'name':items.get(str(t),{}).get('name'),'stack_limit':items.get(str(t),{}).get('stack_limit')}for t in sorted(refs)}
source_items={'file':str(itemp.relative_to(ROOT)),'sha256':hashlib.sha256(itemp.read_bytes()).hexdigest()}
out={'schema':'original-craft-resource-catalog-v1','version':1,'sources':sources,'item_source':source_items,'skill_enums':ENUM,
 'enum_evidence':{'file':'craft_enum_native.txt','sha256':hashlib.sha256((H/'craft_enum_native.txt').read_bytes()).hexdigest(),'range':'49C8178..49C8473'},
 'recipes':recipes,**sections,'item_refs':itemrefs,
 'material_builder_evidence':{'file':'craft_material_builder_native.txt','lookup':'world+8F8, recipe row stride188; ID+0, normalID+20/count+38, catalystID+A0/count+B8','bag_type':'237441F writes wire bag_type1 (not equipment container1)'}}
(H/'craft_catalog.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
print({'recipes':len(recipes),**{k:len(v)for k,v in sections.items()},'itemrefs':len(itemrefs),'missing_items':sum(not v['known']for v in itemrefs.values())})
