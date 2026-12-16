"""Build all28 original visible Wenxin replacement bindings, offline only."""
from pathlib import Path
import copy,hashlib,json,re,xml.etree.ElementTree as ET
CORE=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent

def build():
    sources={}
    def read(path):
        raw=(CORE/path).read_bytes();sources[path]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest());return raw
    def xml(path):return ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"',b'',read(path)))
    original=xml('static/learning/WenxinSpellMergeTable.xml')
    comm=next(e for e in xml('static/learning/WenxinCommTable.xml').iter()if e.get('open_actor_level'))
    level=int(comm.get('open_actor_level'));quest=int(comm.get('quest_id'))
    if level!=155 or quest!=1:raise ValueError('Original Wenxin prerequisites changed')
    careers=json.loads(read('static/careers/career_skill_profiles.json'))['careers']
    enum={r['enum']:r['career_id']for r in careers}
    runtime=json.loads(read('static/careers/career_runtime_profiles.json'))['profiles']
    supplementary=json.loads(read('static/learning/supplementary_catalog.json'))['rows']
    capture_path='static/learning/5aa04bf06ca9409c98864b9e1849ac20_joint_fusion_motion.json'
    capture=json.loads(read(capture_path))
    if capture.get('capture_complete')is not True or capture['conditions'].get('stable')is not True or capture['conditions'].get('missing')or capture['conditions'].get('expression_errors'):
        raise ValueError('Complete original22 fusion/motion QS required')
    captured={r['id']:r for r in capture['conditions']['rows']}
    if len(captured)!=22:raise ValueError('Exact22 original joint fusion/motion rows')
    names={r['skill_id']:r for r in supplementary if r['family']=='career_fusion'}
    rows=[];definitions={}
    for e in original.iter():
        if not e.get('serial_id'):continue
        a=e.attrib;career=enum[a['career']];sid=int(a['target_spell_id']);inputs=[int(x)for x in a['spell_ids'].split(';')]
        r={x['id']:x for x in runtime[str(career)]['resources']['rows']}
        if len(inputs)!=2 or len(set(inputs))!=2 or sid not in r or names[sid]['career_id']!=career:raise ValueError('Exact original fusion relation required')
        record=dict(serial=int(a['serial_id']),variant=int(a['id']),career=career,group=int(a['group_id']),
            target=sid,source_skills=inputs,name=names[sid]['name'],required_level=level,original_quest_id=quest,
            original_behavior=r[sid]['behaviorID'],functions_unknown=sid not in captured)
        queue=[sid];seen=set()
        while queue:
            x=queue.pop(0)
            if x in seen:continue
            seen.add(x)
            if x not in r or len(seen)>128:raise ValueError('Original fusion resource closure missing')
            definitions[str(x)]=copy.deepcopy(r[x]);queue.extend(r[x]['subSkills']['values'])
        if r[sid]['behaviorID']:
            plan=dict(mode='direct',stages=[sid],original_authored_behavior=True)
        elif sid in(11132001,11132005):
            stages=[11132002,11112100]if sid==11132001 else[11132006,11132007]
            for x in stages:definitions[str(x)]=copy.deepcopy(r[x])
            plan=dict(mode='proxy_sequence',stages=stages,original_declared_members=r[sid]['subSkills']['values'],
                original_group_type=r[sid]['words'][30],policy='offline-conglong-own-source-basic-chain-v2',
                proxy_source_skills=inputs,original_dispatch_proved=False,
                differences=['Opening is this fusion own original first visual member.',
                    'Qisha uses11112100,the first original combo member of exact MergeTable source11112000; its own fusion members have no primitive damage.',
                    'Pojun uses only its own11132007 base damage member;11132008 is not stacked.',
                    'Original children all share SN0; opening/basic scheduling is explicit offline policy,not proved original branch topology.'])
        elif r[sid]['subSkills']['values']:
            children=r[sid]['subSkills']['values'];channel=r[sid]['words'][30]==10
            plan=dict(mode='channel'if channel else'variant',stages=children if channel else children[:1],
                original_declared_members=children,original_group_type=r[sid]['words'][30],
                policy='offline-declared-channel-source-order-v1'if channel else'offline-first-declared-multi-base-variant-v1',
                original_dispatch_proved=False)
        else:
            stages=[14103001,14113001]if sid==14405009 else[11150402,11150403,11150404]
            if sid not in(14405009,11150405,11150411):raise ValueError('No explicit policy for unimplemented empty fusion')
            for x in stages:definitions[str(x)]=copy.deepcopy(r[x])
            plan=dict(mode='proxy_sequence',stages=stages,policy='offline-merge-source-skill-proxy-v1',
                proxy_source_skills=inputs,original_dispatch_proved=False,
                differences=['Proxy uses only exact MergeTable replaced roots or their original declared members.',
                    'Original fusion callback/variant effects and independent Changsheng clone AI are not recovered.'])
        record['cast_plan']=plan;rows.append(record)
    for sid,row in definitions.items():
        original=captured.get(int(sid))
        if original:
            row['functions']=copy.deepcopy(original['functions']);row['functions_unknown']=False
            row['function_source']=dict(path=capture_path,id=int(sid),raw_sha256=original['raw_sha256'])
    if len(rows)!=28 or len({r['serial']for r in rows})!=28:raise ValueError('Exact28 original fusion rows required')
    for career in range(14):
        rs=[r for r in rows if r['career']==career]
        if len(rs)!=2 or {r['variant']for r in rs}!={1,2}or rs[0]['source_skills']!=rs[1]['source_skills']or rs[0]['group']!=rs[1]['group']:raise ValueError('Two mutually exclusive variants for one original source pair required')
    return dict(schema='original-wenxin-fusion-bindings-v1',version=1,sources=sources,rows=rows,definitions=definitions,
        original_open_level=level,original_quest_id=quest,
        differences=['Explicit offline selection bypasses the unavailable original quest chain without recording it complete.',
            'No original item/currency cost is defined by the recovered MergeTable: local selection charges none.',
            'Only one explicit variant replaces its exact two original roots; unselected fusion roots stay unlearned.',
            'Seven zero-behavior roots use original captured conditions plus explicit original-member/source-proxy dispatch; learning alone is not cast support.',
            'Original PvP/PvE/Category9 conditions remain authoritative gates; offline fusion selection does not bypass target restrictions.'])

if __name__=='__main__':
    d=build();(HERE/'fusion_catalog.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(bindings=len(d['rows']),zero_behavior=[r['target']for r in d['rows']if not r['original_behavior']],resource_rows=len(d['definitions'])),ensure_ascii=False))
