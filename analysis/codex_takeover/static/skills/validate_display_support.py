"""Offline schema and recorded-resource validation; never launches the game."""
from pathlib import Path
import json,struct,sys
HERE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(HERE))
from skill_support import display_entries,restriction_reason,build_cast_failure
from skill_protocol import build_learn_all,decode_learn_all
from native_gameplay import Skills

snapshot=HERE/'static/feature_resources/runtime_20261029_104805/skills.json'
resources=json.loads(snapshot.read_text(encoding='utf-8'))
rows={r['id']:r for r in resources['rows']}
refs=json.loads((HERE/'static/feature_resources/career2_skills.json').read_text(encoding='utf-8'))['skills'][:13]
names={}
for row in resources['runtimeState']['skillClientTable']['rows']:
    names[row['id']]=struct.pack('<64I',*row['words'])[8:24].split(b'\0')[0].decode('utf-8')
catalog=[]
for ref in refs:
    sid=ref['reference_id'];row=rows[sid];method=row['selection']['method']
    restriction=restriction_reason(sid,resources)
    catalog.append(dict(id=sid,name=names.get(sid,ref.get('name')),symbolic_name=ref['symbolic_name'],
        original_acquisition_level=ref['stated_acquisition_level'],
        main_quest_learning=ref['main_quest_auto_learn_stated'],
        granted_skill_rank=1,behavior_id=row['behaviorID'],subskills=row['subSkills']['values'],
        targeting={0:'selected enemy',2:'area/orientation',5:'self'}.get(method,str(method)),
        native_visual_support=('restricted: '+restriction if restriction else
            'base child branch' if sid in (15303001,15306001) else 'nonzero behavior resource'),
        runtime_validation=('behavior object created; visual QA pending' if sid in (15303001,15306001) else
            'human saw action; weapon issue separately tracked' if sid==15304001 else
            'requires enemy; no request in empty scene' if sid==15301001 else 'not yet visually tested'),
        authoritative_effects_implemented=False))
payload={'snapshot':str(snapshot),'character_level':1,'display_grant':'explicit offline convenience; not original level-one acquisition rules',
         'limitation':'Original 13 definitions accepted by schema; runtime panel verification required. Native behavior replies do not implement damage, displacement, buffs, cooldown policy or complete combo/execution logic.',
         'skills':catalog}
(Path(__file__).with_name('DISPLAY_SUPPORT_MATRIX.json')).write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')

actor=281475032260657
entries=display_entries(resources)
packet=build_learn_all(actor,entries)
assert len(entries)==13 and decode_learn_all(packet)==(actor,entries)
handler=Skills(HERE/'skills_candidate.dat',lambda *a,**kw:None)
assert len(handler.entries)==13
assert decode_learn_all(handler.handle_request(0x1ca,b'')[0])[1]==entries
# Real request fields reconstructed from retained session. Orientation-target
# requests have no selected enemy; values here exercise dispatch, not gameplay.
def req(sid,flow):
    b=struct.pack('>IIHB',sid,sid,flow,3)+struct.pack('>ffQB',0,0,0,0)
    return struct.pack('>II',28+len(b),0x172)+bytes(16)+struct.pack('>I',0x172)+b
results=[]
for i,s in enumerate(entries):
    packets=handler.handle_request(0x172,req(s.skill_id,i+1))
    opcodes=[int.from_bytes(p[4:8],'big') for p in packets]
    expected=[0x17d] if restriction_reason(s.skill_id,resources) else [0x15f]*(2 if s.skill_id in (15303001,15306001) else 1)
    assert opcodes==expected,(s.skill_id,opcodes,expected)
    assert handler.handle_request(0x172,req(s.skill_id,i+1))==packets
    if opcodes==[0x17d]:
        assert len(packets[0])==22
        assert struct.unpack_from('>IHI',packets[0],12)==(s.skill_id,i+1,0xff897044)
    results.append({'skill':s.skill_id,'reply_opcodes':[hex(o) for o in opcodes]})
unknown=handler.handle_request(0x172,req(1234,99))[0]
assert struct.unpack_from('>IHI',unknown,12)==(1234,99,0xff897045)
decorated=handler.decorate_replies(0x320,[build_learn_all(actor,entries[:4])])
learned=[p for p in decorated if int.from_bytes(p[4:8],'big')==0x187]
assert len(learned)==1 and len(decode_learn_all(learned[0])[1])==13
print(json.dumps({'learned_count':len(entries),'existing_187_replaced':True,'schema_dispatch_results':results},ensure_ascii=False,indent=2))
