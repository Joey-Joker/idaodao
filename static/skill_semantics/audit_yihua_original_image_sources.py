"""Bounded original Yihua image constructor/material audit;no game/process IO."""
from pathlib import Path
import hashlib,json,mmap,re,sys,xml.etree.ElementTree as ET
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
CORE=Path(__file__).resolve().parents[2];GAME=CORE.parents[1]
sys.path.insert(0,str(CORE))
from native_knack_semantics import Reader
OUT=CORE/'static/skill_semantics/yihua_original_image_sources'
IDS=(2280,2281,2282,2290,2291,2292,2293)
def sha(b):return hashlib.sha256(b).hexdigest()
def parse(b):return ET.fromstring(re.sub(rb'\[XlsProp\]',b'XlsProp',b))
def quote(mm,term,tag,filename):
 i=mm.find(term)
 if i<0:raise ValueError('Missing original '+repr(term))
 start=mm.rfind(b'<'+tag+b' ',max(0,i-256),i+1)
 if start<0:raise ValueError('Original row opener not found')
 end=mm.find(b'>',i)
 if end<0 or end-start>20000:raise ValueError('Original opening tag bound')
 if mm[end-1:end]==b'/':end+=1
 else:
  closing=b'</'+tag+b'>';end=mm.find(closing,end,min(len(mm),start+40000))
  if end<0:raise ValueError('Original closing tag bound')
  end+=len(closing)
 raw=bytes(mm[start:end]);node=parse(raw)
 if node.tag!=tag.decode():raise ValueError('Original row tag')
 path=OUT/filename;path.write_bytes(raw)
 return dict(path=path.relative_to(CORE).as_posix(),offset=start,length=len(raw),sha256=sha(raw)),node

def main():
 OUT.mkdir(exist_ok=True)
 stream=GAME/'analysis/server_build/out/tablebin_decomp.bin';catalog=GAME/'analysis/server_build/out/npc_table_full.json'
 data=json.loads(catalog.read_text(encoding='utf8'));rows={}
 for table in data:
  if table.get('table_class')!='NpcTable':continue
  for row in table.get('rows',[]):
   a=row.get('attr',{})
   if a.get('dwNpcID','').isdecimal()and int(a['dwNpcID'])in IDS:
    key=int(a['dwNpcID'])
    if key in rows:raise ValueError('Duplicate target NPC catalog row')
    rows[key]=a
 if set(rows)!=set(IDS):raise ValueError('Incomplete exact original NPC rows')
 refs=[];npcs={};avatars={};expressions=[]
 with stream.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
  for sid in IDS:
   ref,node=quote(mm,('dwNpcID="%d"'%sid).encode(),b'mNpcProperty','npc_%d.original.xml'%sid);refs.append(ref)
   if any(node.attrib.get(k)!=v for k,v in rows[sid].items()):raise ValueError('XML/catalog mismatch')
   npcs[str(sid)]=dict(attributes=dict(node.attrib),quote=ref['path'])
  for aid in(30009999,30000561,30000562):
   ref,node=quote(mm,('mNpcId="%d"'%aid).encode(),b'mNPCAvatarConfigs','avatar_%d.original.xml'%aid);refs.append(ref)
   avatars[str(aid)]=dict(attributes=dict(node.attrib),compose=[dict(x.attrib)for x in node.findall('./mAvatarItem_Compose/mAvatarItem_Compose')],quote=ref['path'])
  for pos in(397237853,2274138348):
   start=mm.rfind(b'\xcbEmbeddedObj',pos-8192,pos);raw=bytes(mm[start:start+8192]);r=Reader(raw);decoded=r.expression();raw=raw[:r.offset]
   if not any(o['operation_name']=='PuppetRetreat'for f in decoded['frames']for o in f['operations']):raise ValueError('Original PuppetRetreat source mismatch')
   path=OUT/('precast_%d.original.bin'%start);path.write_bytes(raw);refs.append(dict(path=path.relative_to(CORE).as_posix(),offset=start,length=len(raw),sha256=sha(raw)))
   expressions.append(dict(offset=start,decoded=decoded,physical_deco_row=20008031,selected_group=20008030,root=20003001,callback='PreCastFunc',binding_source='native_knack_semantics strict split-copy row'))
  logical=[];i=mm.find(b'stSkillLogicalTable')
  while i>=0:
   logical.append(dict(offset=i,prefix16=bytes(mm[i+19:i+35]).hex(),xml=mm[max(0,i-1):i]==b'<'));i=mm.find(b'stSkillLogicalTable',i+19)
 config=CORE/'static/careers/QSPuppetConfig_1.xml';root=parse(config.read_bytes());configs=[]
 for node in root.iter('m_vecQSPuppetConfig'):
  if node.attrib.get('m_eMasterCareer')=='AC_YIHUA':configs.append(dict(node.attrib))
 if len(configs)!=12:raise ValueError('Original Yihua config count')
 code=GAME/'analysis/protect/out/client_text_nr2.bin';mapping=GAME/'analysis/protect/out/client_text_nr2.map.json';regions=json.loads(mapping.read_text(encoding='utf8'))['regions'];spans=[];lines=[];md=Cs(CS_ARCH_X86,CS_MODE_64)
 for start,length,purpose in((0x1d05c1d,0x5a,'actual received record passes provided ownerRID/puppetRID/config/index and pose'),(0x257b686,0x51,'config lookup then original NPC template lookup'),(0x257b9be,0x4f,'ownerRID stored3910,index392c then original puppet initialization'),(0x1a8b1dc,0x29,'original per-owner index0..5 RID table write'),(0x3aebf50,0x30,'ordinary NPC optional uniontag1 delegates original PuppetInfo decoder396b4d0')):
  region=next(r for r in regions if r['va']<=start and start+length<=r['va']+r['size'])
  with code.open('rb')as f:f.seek(region['off']+start-region['va']);raw=f.read(length)
  spans.append(dict(va=start,length=length,sha256=sha(raw),purpose=purpose,hex=raw.hex()))
  lines.append('RANGE %x..%x %s'%(start,start+length,purpose))
  for ins in md.disasm(raw,start):lines.append('%08x %-24s %-8s %s'%(ins.address,ins.bytes.hex(),ins.mnemonic,ins.op_str))
 assembly=OUT/'original_constructor.txt';assembly.write_text('\n'.join(lines)+'\n',encoding='utf8')
 doc=dict(schema='yihua-original-image-source-constructor-audit-v1',no_live=True,ordinary_static_analysis_not_REA_engine=True,
  stream=dict(path=stream.relative_to(GAME).as_posix(),bytes=stream.stat().st_size,format='mixed original XML and serialized binary;not a fully decoded FullSkill table'),
  sources={catalog.relative_to(GAME).as_posix():sha(catalog.read_bytes()),config.relative_to(CORE).as_posix():sha(config.read_bytes()),mapping.relative_to(GAME).as_posix():sha(mapping.read_bytes()),assembly.relative_to(CORE).as_posix():sha(assembly.read_bytes())},
  immutable_quotes=refs,npc_rows=npcs,avatar_rows=avatars,puppet_configs=configs,known_compiled_expressions=expressions,original_code=dict(path=code.relative_to(GAME).as_posix(),mapping=mapping.relative_to(GAME).as_posix(),spans=spans),
  proved=['All seven original Yihua NPC templates exist in retained NpcTable;old contract_npc_all_template_catalog was incomplete,so its absence is not a resource absence.',
   '2280/2281/2282 are original male/female/loli Puppet NPC templates with respective avatar30009999/30000561/30000562;original skeletons and compose parts retained;no borrowed career model.',
   '2290/2292 BornEvent include original BUFF_YH_YHJY_Player;2291 is explicitly MONSTER_YH_HuanXiang_PVE;2293 explicitly RH2 and CastSkill SKILLL_YH_RH2_Ultra_AOE. These are original template semantics,not a root-specific creation caller.',
   'Original DA3/type9 received PuppetInfo carries distinct supplied actorRID,ownerRID,configID,figureIndex and pose;constructor257b660 resolves QSPuppetConfig then original NPC template. It does not derive puppetRID from ownerRID in this observed call path.',
   'Original puppet initialization stores ownerRID at3910/index392c,and registers index0..5 RID atowner+f58+index*8;multi-index representation is original,not proof of a server RID allocator.',
   'NpcSpawn optional uniontag1 does use original396b4d0 PuppetInfo decoder. Current npc_protocol encoder is ordinarytag0 only,so it cannot yet emit this extension.',
   'Strict parsed original Knack20008031/group20008030/Dayin20003001 PreCastFunc calls PuppetRetreat(0) and ChangeSkillBehavior(20003002,ST_DEFAULT). This is a retreat reference,not an image creation authorization.'],
  unresolved=['No exact current source ties Dayin20003001 to config49/50 index0/1 creation;no exact current source selects config51/52 index2/3 for Jieyu20013001.',
   '2291(PVE)and2293(RH2) have no corresponding rows in retained12 Yihua QSPuppetConfig rows. Do not pretend config-template IDs are interchangeable.',
   'Enemy-image appearance/combo copying and NpcSpawn optionalowner/subject payload materialization not recovered in current bounded sources. PAT_COPYOWNER onindices0/1 copies the owner,not proof of copying an enemy.',
   'Distinct actorRID allocation for multiple Yihua images has not been recovered;existing shadow_actor_id handlescareer0/4 only. Any future local allocator must be explicit server policy with collision/lifetime/scene proof,not named original native factory.',
   'stSkillLogicalTable occurs114 times in mixed stream;its single XML object is only split-table references. Other object bodies have opaque serialized/protected form,not the known FullSkill native memory layout. Exact little-endian id0group prefixes for20003001/20013001/20004001/20015001 absent. Current Reader decodes knownKnack expressions only;not justified as a wholeFullSkill parser.'],
  local_candidate_only=['Existing real DA3/type9 codec can technically carry proved Yihua config IDs and alloriginal models through genericconstructor,butthis audit emits no packet,allocates noactor and grants nohighlevelaction success.',
   'Before implementing imageowner,mainmustexplicitly choose source-qualified root/index and serverRID policy,orrecover creation caller;normal/pve/RH2 and enemy-subjectcopy cannot silentlycollapse.'],
  skill_logical_object_boundaries=logical)
 dest=CORE/'static/skill_semantics/yihua_original_image_constructor_audit.json';dest.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(json.dumps(dict(path=str(dest),sha256=sha(dest.read_bytes()),npc_rows=len(npcs),avatar_rows=len(avatars),configs=len(configs),quotes=len(refs),logical_objects=len(logical)),ensure_ascii=False))
if __name__=='__main__':main()
