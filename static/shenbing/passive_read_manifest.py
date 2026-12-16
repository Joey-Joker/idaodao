"""Fixed original-resource request; does not attach, read memory or execute QS."""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[2]

def build():
    paths=('static/shenbing/catalog.json','static/combat/shared_buff_resources.json','static/learning/common_conditions.json')
    raw={name:(ROOT/name).read_bytes()for name in paths};docs={name:json.loads(value)for name,value in raw.items()}
    levels=docs[paths[0]]['tables']['ShenbingLevelPttTable']
    skills=sorted({sid for row in levels.values()if row['m_nShenbingId']in(11,12)for sid in row['m_nSkillIdArray']}|{2110001})
    membership=docs[paths[1]]['membership_index'];groups=(1199068,1199051,1199267)
    members={str(group):[r['id']for r in membership if r['group']==group]for group in groups}
    if [len(members[str(group)])for group in groups]!=[32,32,32]:raise ValueError('Original bounded candidate membership changed')
    all_ids=sorted({sid for values in members.values()for sid in values});captured=docs[paths[1]]['definitions']
    return dict(schema='shenbing-passive-read-request-v1',read_only=True,skill_ids=skills,
        skill_scope='Original God11/12 level1..32 links plus original2110001 concentrate root; full eight skill callbacks',
        exact_buff_ids=all_ids,missing_buff_definitions=[sid for sid in all_ids if str(sid)not in captured],
        buff_groups=members,
        mapping_status={'1199068':'Known BlackKnife group: original2110001 cost literal20268204..16 and captured levels20..32.',
          '1199051':'Candidate only: adjacent original legacy sixteen plus advanced202663001..16 group; God11 association unproved.',
          '1199267':'Candidate only: native members20268221..36; God11 association unproved.'},
        required_buff_fields=['id','group','level','name_utf8','description_utf8','param','categories','all9callbacks'],
        sources=[dict(path=name,sha256=hashlib.sha256(value).hexdigest())for name,value in raw.items()])

if __name__=='__main__':
    d=build();p=Path(__file__).with_name('passive_read_request.json');p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(path=str(p),skills=len(d['skill_ids']),buffs=len(d['exact_buff_ids']),missing=len(d['missing_buff_definitions']))))
