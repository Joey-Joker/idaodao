"""Build a read-only local God16 provenance report and nonexecuted reader plan."""
from pathlib import Path
import hashlib,json,re,struct,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
GROUPS=(2500600,2500700,2500800)
def source(path):
    raw=path.read_bytes()
    return dict(path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def xml(path):
    # Original engine emits bracketed attribute names,not standards XML.
    return ET.fromstring(re.sub(r'\[([A-Za-z_][A-Za-z0-9_]*)\]',r'\1',path.read_text(encoding='utf8')))
def main():
    old_path=ROOT/'static/feature_resources/runtime_20261029_082307/skills.json'
    current_path=HERE/'a54e965d470840f1848b279d865fed46_combat_resources_elevated.json'
    catalog_path=HERE/'catalog.json';effect_path=HERE/'catalog_effects.json'
    ability_path=ROOT/'static/jingmai/Data.Table.Qiaoxue.QiaoxueShenBingAbilityTable_2275169339.xml'
    const_path=ROOT/'static/jingmai/Data.Table.Qiaoxue.QiaoxueConstTable_73831210.xml'
    old=json.loads(old_path.read_bytes());current=json.loads(current_path.read_bytes())
    catalog=json.loads(catalog_path.read_bytes());effects=json.loads(effect_path.read_bytes())
    members=[r for r in old['rows']if r['group_at8']in GROUPS]
    live={r['id']:r for r in current['active']['rows']if r['group_at8']in GROUPS}
    for row in members:
        if row['id']in live and row['words'][:4]+row['words'][10:]!=live[row['id']]['words'][:4]+live[row['id']]['words'][10:]:
            raise ValueError('original_group_member_scalar_crosscheck')
    levels=[r for r in catalog['tables']['ShenbingLevelPttTable'].values()if r['m_nShenbingId']==16]
    levels.sort(key=lambda r:r['m_nShenbingLevel'])
    grants=[dict(level=r['m_nShenbingLevel'],skill_ids=r['m_nSkillIdArray'],deco_ids=r['m_nSkillDecoIdArray'])for r in levels]
    current_ids=sorted({sid for r in grants for sid in r['skill_ids']})
    abil=[]
    for row in xml(ability_path).iter('m_vecShenbingAbilityPtts'):
        if row.get('m_nShenbingId')!='16':continue
        abil.append(dict(level=int(row.get('m_nShenbingLevel')),default_skill=int(row.get('nDefalutSkillId')),
            candidates=[int(v.get('v'))for v in row.iter('m_nSkillIdArray')if v.get('v')]))
    old_ids=sorted({sid for r in abil for sid in r['candidates']})
    qiaoxue_removed=next(row for row in xml(const_path).iter('m_items')if row.get('id')=='1').get('mail_content')
    report=dict(schema='local-god16-payload-provenance-v1',read_only=True,no_process_access=True,
        sources=[source(p)for p in(old_path,current_path,catalog_path,effect_path,ability_path,const_path,
            HERE/'advanced_effect_spell_runtime_cfg.txt',HERE/'advanced_effect_weather_script_tokens.json')],
        spell_runtime_cfg_origin=dict(path=str(ROOT.parent/'server_build/out/tablebin_decomp.bin'),offset=1551141980,length=6304,
            interpretation='Original config values are evidence;missing native consumer still prevents probability/formula claims'),
        group_members=[dict(id=r['id'],group=r['group_at8'],rank=r['byte_at28'],words=r['words'],
            typed_full_callbacks_captured=r['id']in live,
            factor=struct.unpack('<f',struct.pack('<I',r['words'][26]))[0],
            param=struct.unpack('<f',struct.pack('<I',r['words'][27]))[0])for r in members],
        current_god16_grants=grants,
        current_grant_effects={str(sid):effects['skills'].get(str(sid))for sid in current_ids},
        old_qiaoxue_abilities=abil,qiaoxue_removal_notice=qiaoxue_removed,
        exact_source_interpretation=[
            '2500600 is a Skill group with original members2500600(rank1,.4)and2500601(rank2,.8).',
            'Current complete156-row capture includes2500600/2500700/2500800 with null8callbacks and no subSkills.',
            'Full historical Skill index contains all8 original group members;do not guess groupID*100+1.',
            'Current God16 grants77140333..348;captured Add callbacks only add gongli20 per rank.',
            'Old QiaoxueAbility rows map God16 to77200333/349/365 groups;this is not the current grant table.',
            'Original same-build QiaoxueConst explicitly says Qiaoxue was removed and compensates spent resources.',
            'Original spell_runtime_cfg names2500601 as weather_thunder_spell_id;2500701 sunshine;2500801 snow_buff.',
            'Serialized ScriptSkillLogic has CastSkill2500601 with IsPlayer/sourceBuff302011/302014 and Or tokens;its native calling member/timing/probability are not recovered.',
            'A present payload or working scalar decorator is not proof this payload is learned or triggered in current gameplay.'],
        not_proven=['God16 grants payload2500600 or2500601 as a player hotbar skill.',
            'The old QiaoxueAbility selection is enabled in current code.',
            'The weather proc trigger probability or invocation timing.',
            'A current paid God16 progression causes the2500600 modifier to execute against a real enemy.'])
    dest=HERE/'advanced_effect_gongxin_audit.json';dest.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    plan=dict(schema='original-god16-typed-read-plan-v1',execution_status='PLAN_ONLY_NOT_RUN',
        process_access=False,observer_must_own_session=True,
        scalar_sources=report['sources'],
        SkillData=dict(required_current_grant_ids=current_ids,old_ability_ids=old_ids,
            exact_payload_member_ids=sorted(r['id']for r in members),
            callbacks=['CostExtraFunc','NeedsCostExtraFunc','NeedsStatusFunc','SelectPositionFunc','OnLearnFunc','PreCastFunc','LogicFunc','ShowInDynamicFunc'],
            recursive_callbacks=['CastSkill','AddBuff'],maximum_rows=256,maximum_depth=8,
            raw_size='Full original0x238 or fail;header/hash/re-read guard mandatory'),
        BuffData=dict(exact_candidates=[2500700,2500701,2500800,2500801,302009,302010,302011,302012,302013,302014],
            requirement='Verify actual source membership,full callbacks,AddBuff dependency identities;never infer live ownership'),
        ScriptSkillLogic=dict(original_type='DATA.TABLE.SkillLogical.Script.SkillScriptLogic',
            requirement='Recover table native member names/offsets and consumers before typed callback read;do not guess expression order as execution order'),
        bounds=dict(max_bytes=8*1024*1024,max_seconds=15),
        forbidden=['No source mutation','No config toggle','No window/skill execution','No same-process evaluation','No learned skill or Buff grants'])
    target=HERE/'advanced_effect_gongxin_read_plan.json';target.write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(audit=str(dest),reader_plan=str(target),payload_members=len(members),current_grants=len(current_ids),old_abilities=len(old_ids))))
if __name__=='__main__':main()
