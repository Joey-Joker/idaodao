"""Reproducible career catalog from exact shipped table rows, never ID arithmetic.

Optional --runtime consumes readAllCareerSkillSnapshot JSON and adds exact
rank-one definitions and recursively linked child behavior candidates. Candidates
are evidence for routing, not permission to select a conditional branch blindly.
"""
import argparse
import json
import re
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent
ENUM = ['WUDANG','HUASHAN','BADAO','GAIBANG','TANGMEN','WUDU','SHAOLIN',
        'BAIHUA','SHENDAO','YIHUA','CONGLONG','XUEYI','CHANGSHENG','WANXIANG']
NAMES = ['真武','太白','神威','丐帮','唐门','五毒','少林','天香','神刀','移花','从龙','雪衣','长生','万象']

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def build(runtime=None):
    skins = [r for r in read(STATIC/'feature_resources/SkillSkinSkillTable_0_rows.json') if 'career_id' in r]
    explanations = [r for r in read(STATIC/'feature_resources/SkillExplainCfgClientTable_0_rows.json') if 'SkillGroupID' in r]
    attrs = read(STATIC/'attr_level_rows.json')
    by_id = {int(r['SkillGroupID']): r for r in explanations}
    tags = {}
    names = {int(r['skill_id']):r['skill_name'] for r in skins}
    for row in skins:
        symbol = by_id[int(row['skill_id'])]['SkillGroupStringID']
        tag = symbol.split('_')[1]
        career = int(row['career_id'])
        if tag in tags and tags[tag] != career:
            raise ValueError('contradictory explicit career binding')
        tags[tag] = career
    assert sorted(tags.values()) == list(range(14))
    resources = {r['id']:r for r in (runtime or {}).get('rows',[])}
    for row in (runtime or {}).get('ui',[]):
        if 'words' not in row: continue
        # SkillClientTable uses a fixed UTF-8 name at +8. The following
        # offset +24 is already numeric data; only accept complete strings.
        if row['words'][5]&0x80000000:
            candidate=next((s for s in row.get('string_candidates',[]) if s['offset']==8),None)
            if not candidate:continue
            raw=bytes(candidate['bytes'])
        else:
            raw = struct.pack('<64I',*row['words'])[8:24].split(b'\0')[0]
        try:
            name = raw.decode('utf-8')
            if name and all(ord(c)>=32 for c in name): names[row['id']]=name
        except UnicodeDecodeError:
            pass
    careers = []
    for career, enum in enumerate(ENUM):
        level1 = [r for r in attrs if r.get('career') == 'AC_'+enum and r.get('level') == '1']
        assert len(level1) == 1
        tag = next(t for t,c in tags.items() if c==career)
        principal, supplementary = [], []
        for row in explanations:
            symbol = row['SkillGroupStringID']
            if symbol.split('_')[1] != tag:
                continue
            sid = int(row['SkillGroupID'])
            content = row.get('ContentStr','')
            text = re.sub('<[^>]*>', '', content)
            match = re.search(r'角色达到\s*(\d+)级', text)
            passive = 'BeiDong' in symbol
            item = dict(skill_id=sid,symbol=symbol,name=names.get(sid),
                        acquisition_level=int(match[1]) if match else None,
                        acquisition_text=content,mainquest_auto_learn='主线任务' in content,
                        passive_symbol=passive,rank=1,
                        rank1_definition_verified=False,cast_support='unverified')
            if sid in resources:
                definition = resources[sid]
                item['rank1_definition_verified'] = definition.get('group_at8') == sid and definition.get('byte_at28') == 1
                item['definition'] = definition
                reachable, visited = [], set()
                def walk(skill, path):
                    if skill in visited or len(path)>8: return
                    visited.add(skill)
                    node = resources.get(skill)
                    if not node: return
                    path = path+[skill]
                    if node.get('behaviorID'):
                        reachable.append({'path':path,'behavior_id':node['behaviorID']})
                    for child in node.get('subSkills',{}).get('values',[]): walk(child,path)
                walk(sid,[])
                item['behavior_candidates'] = reachable
                item['cast_support'] = 'passive_not_active' if passive else 'direct_behavior_candidate' if definition.get('behaviorID') else 'conditional_children_review_required'
            supplemental = 'SIDLE' in symbol or 'RongHe' in symbol or '_RH' in symbol or '文心交融' in content
            (supplementary if supplemental else principal).append(item)
        a = level1[0]
        careers.append(dict(career_id=career,enum='AC_'+enum,display_name=NAMES[career],skill_tag=tag,
                            source_skin_skills=[int(r['skill_id']) for r in skins if int(r['career_id'])==career],
                            level1_attributes=a,resource_maxima={k:int(v) for k,v in a.items() if k in ('attr_max_hp','attr_max_mp') or re.fullmatch('attr_custom_[0-3]_max',k)},
                            principal_skills=principal,supplementary_skills=supplementary))
    return dict(schema_version=1,source='Original shipped SkillExplainCfgClientTable + explicit SkillSkinSkillTable career bindings + AttrLevel rows',
                enum_evidence='native reflection 0x4c27dc4..0x4c27fd0',
                policy=['SkillLearnTable has legacy names and is not used.',
                        'Acquisition level describes learning requirements; rank=1 is not character level=1.',
                        'Missing acquisition level is unknown, never automatically level 1.',
                        'Resource maxima are authoritative table values; initial current values remain an offline policy.',
                        'Branch candidates do not establish correct targeting, effects, buffs or authoritative damage.',
                        'All careers are present in client tables; catalog presence is not an end-to-end playability claim.'],careers=careers)

def integration_profiles(catalog, runtime):
    """Integration shape; only explicit audited base-branch mappings enabled.

    First-step basic combos are an offline visual policy. No automatic first
    child routing for counters, XP, charges, finishers or conditional branches.
    """
    equipment=read(HERE/'equipment_profiles.json')['profiles']
    # Existing Shenwei's two script-selected branches have an empty subSkills
    # vector. They were separately proved against original perk tables and
    # actual native behavior traces in CHILD_VISUAL_AUDIT, not inferred here.
    if not {15303101,15306101}.issubset({r['id'] for r in runtime['rows']}):
        old=read(STATIC/'feature_resources/runtime_20261029_103807/skills.json')
        present={r['id'] for r in runtime['rows']}
        runtime['rows'].extend(r for r in old['rows'] if r['id'] in {15303101,15306101} and r['id'] not in present)
    resources={r['id']:r for r in runtime['rows']}
    explicit_branches={0:{18101001:18101101},5:{17100001:17100101},3:{13118001:13118101},
                       2:{15303001:15303101,15306001:15306101}}
    profiles={}
    for c in catalog['careers']:
        cid=c['career_id']; branches=explicit_branches.get(cid,{})
        for parent,child in branches.items():
            assert not resources[parent]['behaviorID'] and resources[child]['behaviorID']
            if cid!=2: assert child in resources[parent]['subSkills']['values']
        skills=[s['skill_id'] for s in c['principal_skills'] if s['rank1_definition_verified']]
        principal={s['skill_id']:s for s in c['principal_skills']}
        def castable(sid):
            s=principal.get(sid)
            return s and not s['passive_symbol'] and bool(resources[sid]['behaviorID'] or sid in branches)
        ordered=equipment[str(cid)]['newbie_skills']+c['source_skin_skills']+skills
        main=[]
        for sid in ordered:
            if castable(sid) and sid not in main:main.append(sid)
            if len(main)==4:break
        if cid==2:main=[15301001,15303001,15304001,15306001]
        assert main
        profiles[str(cid)]={
            'id':cid,'name':c['display_name'],'skills':skills,'main_slots':main,
            'branches':branches,'resources':{'rows':runtime['rows']},
            'level1_attributes':c['level1_attributes'],
            'skill_names':{str(s['skill_id']):s['name'] for s in c['principal_skills']},
            'support':{str(s['skill_id']):s['cast_support'] for s in c['principal_skills']},
            'policy':'Principal rank-one skills are display grants. Direct behaviors and explicit base branches provide visuals only; effects/conditional chains are not reconstructed.'}
    return {'schema_version':1,'profiles':profiles}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--runtime',type=Path)
    args=parser.parse_args()
    result=build(read(args.runtime) if args.runtime else None)
    (HERE/'career_skill_profiles.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    ids=[s['skill_id'] for c in result['careers'] for s in c['principal_skills']+c['supplementary_skills']]+[15303101,15306101]
    (HERE/'career_skill_ids.json').write_text(json.dumps(ids)+'\n',encoding='utf-8')
    if args.runtime:
        integrated=integration_profiles(result,read(args.runtime))
        (HERE/'career_runtime_profiles.json').write_text(json.dumps(integrated,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print([(c['career_id'],c['display_name'],len(c['principal_skills'])) for c in result['careers']])
