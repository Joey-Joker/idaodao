"""Source descriptors only; the missing whole-server damage formula is unknown."""
import json,math,struct
from pathlib import Path

FIELDS={'m_eLifeDamageType':(0x60,'i'),'m_nLifeDamageValue':(0x64,'i'),
  'm_fLifeDamageFactor':(0x68,'f'),'m_fLifeDamageParam':(0x6c,'f'),
  'm_fGongLiDamageFactor':(0x70,'f')}

def damage_source(row):
    words=row.get('words')
    if not isinstance(words,list) or len(words)<29 or words[0]!=row['id']:raise ValueError('Original SkillData words required')
    raw=struct.pack('<'+str(len(words))+'I',*words)
    fields={name:struct.unpack_from('<'+kind,raw,offset)[0] for name,(offset,kind) in FIELDS.items()}
    if any(type(v) is float and not math.isfinite(v) for v in fields.values()):raise ValueError('Nonfinite damage source')
    return dict(id=row['id'],behavior_id=row.get('behaviorID'),has_logic=bool(int(row.get('logicFunction','0'),16)),
      has_precast=bool(int(row.get('preCastFunction','0'),16)),fields=fields)

def main():
    here=Path(__file__).resolve().parent;root=here.parents[1]
    catalog=json.loads((root/'static/careers/career_runtime_profiles.json').read_text(encoding='utf-8'))
    source={}
    for key,profile in catalog['profiles'].items():
        wanted=set(profile['skills']);rows=profile['resources']['rows']
        source[key]=[damage_source(row) for row in rows if row['id'] in wanted]
    out=dict(scope='Original captured rank-one entrance/learned skill fields; no total formula inferred',
      metadata_evidence='static/protocol/skill_resource_reflection_full.txt:49EAEFB..49EB4C5',fields={k:hex(v[0]) for k,v in FIELDS.items()},careers=source)
    (here/'skill_damage_sources.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('careers',len(source),'skills',sum(map(len,source.values())))

if __name__=='__main__':main()
