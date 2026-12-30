"""Fixed joint source-bound roots; requests never imply learning/permission."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
FUSIONS=(17150001,17150011,14405009,11132001,11132005,11150405,11150411)
MOVEMENT=(13117001,20004001,11141034,11160301)
DEPENDENCIES=(11152001,)
SOURCES=('static/learning/learning_resources.json','static/learning/fusion_catalog.json',
         'static/learning/WenxinSpellMergeTable_rows.json','static/careers/career_runtime_profiles.json',
         'static/combat/entry_condition_manifest.json')


def build():
    blobs={p:(CORE/p).read_bytes()for p in SOURCES};docs={p:json.loads(b)for p,b in blobs.items()}
    learning=docs[SOURCES[0]];profiles=docs['static/careers/career_runtime_profiles.json']['profiles'];pool={r['id']:r for p in profiles.values()for r in p['resources']['rows']}
    pool.update({r['id']:r for r in learning['rows']});merge={int(r['target_spell_id'])for r in docs[SOURCES[2]]}
    if not set(FUSIONS)<=merge or len(learning['rows'])!=61 or learning['missing']or learning['stable']is not True:raise ValueError('Original fixed learning/fusion sources changed')
    for cid,sid in zip((3,9,11,13),MOVEMENT):
        if sid not in profiles[str(cid)]['skills']:raise ValueError('Exact source-listed movement root changed')
    def closure(roots):
        done=set();todo=list(roots)
        while todo:
            sid=todo.pop(0)
            if sid in done:continue
            if sid not in pool or len(done)>=256:raise ValueError('Fixed original joint closure unavailable/over256')
            done.add(sid);todo.extend(pool[sid]['subSkills']['values'])
        return sorted(done)
    batches=[dict(name='learning',roots=learning['requested'],skill_ids=sorted(r['id']for r in learning['rows'])),
             dict(name='fusion_motion',roots=sorted((*FUSIONS,*MOVEMENT,*DEPENDENCIES)),skill_ids=closure((*FUSIONS,*MOVEMENT,*DEPENDENCIES)))]
    definitions={str(sid):dict(group_at8=pool[sid]['group_at8'],rank_byte=pool[sid]['byte_at28'],behavior_id=pool[sid]['behaviorID'],declared_children=pool[sid]['subSkills']['values'])for sid in sorted({sid for b in batches for sid in b['skill_ids']})}
    return dict(schema='fixed-original-joint-learning-fusion-motion-v1',read_only=True,
        sources=[dict(path=p,bytes=len(b),sha256=hashlib.sha256(b).hexdigest())for p,b in blobs.items()],
        batches=batches,definitions=definitions,function_slots=8,read_client_tail=True,read_skillclient_ui=False,
        notes=['Fixed61 learning closure;exact7 zero-behavior fusion roots+declared children;Changsheng original source11152001;exact4 movement roots.',
               'Movement four already have eight QS captures;their original+21C clientLua stage/+220 string tail is the new required evidence.',
               'No condition evaluation,clientLua evaluation,resource loading or cast permission. Each of two fixed batches<=1MiB/10s.'])


if __name__=='__main__':
    d=build();raw=json.dumps(d,ensure_ascii=False,indent=2).encode('utf8');(HERE/'joint_condition_manifest.json').write_bytes(raw)
    print(json.dumps(dict(sha256=hashlib.sha256(raw).hexdigest(),batches=[dict(name=b['name'],ids=len(b['skill_ids']))for b in d['batches']],definitions=len(d['definitions'])),ensure_ascii=False))
