from pathlib import Path
import mmap,re,json,hashlib,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
SRC=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
CONFIG=ROOT/'analysis/codex_takeover/static/knack/support_data_org_dyn_2363687.bin'
OUT=HERE/'resource_tables'; OUT.mkdir(exist_ok=True)
WORDS=('Identity','JHCareer','CraftSkill','CraftRecipe','Manufacture','Cook','Fish','DartDelivery','DartCarPath','Arrest','Hunting','AnimalTable','AnimalTrap','PveAssassination','Treasure','MusicTable','CMusic','Vitality','EnergyToSkill','Bounty','Collect','Poem','Visit','Dig','Ranger','Hunt','Practice','AtlasCfg')
EXCLUDE=('Sumeru','BattleRoyale','CollectorBox','Lingshi','HouseFs','AirCraft','Aircraft','ManorTreasure','PlaneMusic','Child','Tianji')
def relevant(name): return any(x.lower() in name.lower() for x in WORDS) and not any(x in name for x in EXCLUDE)
def parse(data):
 txt=data.decode('utf8','replace').replace('<[NewObj]','<NewObj').replace('</[NewObj]>','</NewObj>');txt=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',txt)
 try: return ET.fromstring(txt)
 except ET.ParseError: return None
rows=[]
with SRC.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
 for mat in re.finditer(rb'<\[?NewObj\]?\s+ObjName="([^"]+)"[^>]*>',mm):
  name=mat[1].decode('utf8','replace')
  child=re.match(rb'\s*<([A-Za-z_][A-Za-z_0-9]*)',mm[mat.end():mat.end()+200])
  table=child[1].decode() if child else ''
  if not relevant(name) and not (name=='None' and relevant(table)):continue
  if name=='None':name='Anonymous.'+table
  end=mm.find(b'</NewObj>',mat.end(),min(len(mm),mat.end()+30000000))
  special_end=mm.find(b'</[NewObj]>',mat.end(),min(len(mm),mat.end()+30000000)) if b'[NewObj]' in mat[0] else -1
  close_size=9
  if special_end>=0 and (end<0 or special_end<end):end=special_end;close_size=11
  if end<0:continue
  data=mm[mat.start():end+close_size]; p=OUT/(re.sub(r'[^\w.-]','_',name)+'_'+str(mat.start())+'.xml');p.write_bytes(data)
  el=parse(data); cnt={}; fields={}; samples={}
  if el is not None:
   for e in el.iter():
    if not e.attrib:continue
    a={k:v for k,v in e.attrib.items() if k not in ('IsStaticArray','ArrayCount','ObjName','Version')}
    if a:
     cnt[e.tag]=cnt.get(e.tag,0)+1
     fields.setdefault(e.tag,set()).update(a)
     if len(samples.setdefault(e.tag,[]))<3:samples[e.tag].append(a)
  rows.append(dict(object_name=name,offset=mat.start(),bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),file=str(p.relative_to(HERE)),parsed=el is not None,record_counts=cnt,fields={k:sorted(v) for k,v in fields.items()},samples=samples))
(HERE/'resource_inventory.json').write_text(json.dumps({'schema':'native-identity-resource-audit-v1','source':str(SRC.relative_to(ROOT)),'source_bytes':SRC.stat().st_size,'objects':rows},ensure_ascii=False,indent=2),encoding='utf8')
# Original compiler labels, independent from data values. Keep bounded blocks verbatim.
b=CONFIG.read_bytes(); blocks=[]
for m in re.finditer(rb'<mDataFileSetting\b[^>]*>',b):
 e=b.find(b'</mDataFileSetting>',m.end())
 if e<0:continue
 raw=b[m.start():e+19]; head=m[0].decode('utf8','replace')
 if not relevant(head):continue
 path=OUT/('compiler_'+str(m.start())+'.xml');path.write_bytes(raw)
 blocks.append(dict(offset=m.start(),header=head,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=str(path.relative_to(HERE))))
(HERE/'compiler_inventory.json').write_text(json.dumps(blocks,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'objects':len(rows),'bytes':sum(r['bytes'] for r in rows),'compiler_blocks':len(blocks),'parse_fail':[r['object_name'] for r in rows if not r['parsed']]},ensure_ascii=False))
