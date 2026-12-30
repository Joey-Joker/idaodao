"""Retain observed text/definition evidence without asserting server branches."""
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
desc=ROOT/'static/skills/description_lua_audit.json'
tips=json.loads(desc.read_text(encoding='utf-8'))
profiles=json.loads((ROOT/'static/careers/career_runtime_profiles.json').read_text(encoding='utf-8'))['profiles']['5']
wanted={17110001,17110101,17110201,17110301,17104001,17104101,17104201,17104301,17131101}
definitions=[row for row in profiles['resources']['rows'] if row['id'] in wanted]
new=json.loads((HERE/'runtime_skills.json').read_text(encoding='utf-8'))
seen={row['id'] for row in definitions}
definitions.extend(row for row in new['rows'] if row['id'] in wanted and row['id'] not in seen)
native_lua=ROOT/'static/dungeons/event_chain/common_logic/Common_22743684.lua'
lines=native_lua.read_text(encoding='utf-8-sig').splitlines()
output={'scope':'Original source evidence only, before targeted Buff/provider read',
    'tooltip_source':tips['summary']['source'],
    'tooltips':[row for row in tips['rows'] if row['id'] in (17104001,17110001,17131101)],
    'definitions':definitions,
    'native_buff_name_evidence':{'source':str(native_lua),'lines_90_to101':[{'line':i+1,'text':line} for i,line in enumerate(lines) if 89<=i<101]},
    'known':{'parasite_entry':17110001,'declared_parasite_children':[17110101,17110201],
        'parasite_child_behaviors':{'17110101':171101,'17110201':171103},
        'poison_buff_by_original_lua_comment':171405,'parasite_sevenkill_buff_by_comment':171101,
        'deepening_buff_by_comment':171102,'tracking_base_radius_meters_from_tooltip':30,
        'longzhu_extra_radius_meters_from_tooltip':8,'poison_marker_lifetime_seconds_from_tooltip':10,
        'declared_poison_implant_sources_from_tooltip':['狂蜂追命','爆魂诀','凤凰决杀']},
    'unknown':['Whether poison damage Buff171405 itself or a separate hidden marker is checked for tracking.',
        'Exact Buff owner/source filter in original tracking selection.',
        'Whether this build parasite branches directly add poison or trigger a passive implant chain.',
        'Exact source of target Buff lifetimes and refresh/expiry semantics.',
        'Official choice among multiple marked hostile targets, and target-to-landing dispatch.'],
    'prohibited_inference':'Arbitrary selected target is not tracking eligibility; distinct named Buffs are not merged.'}
(HERE/'tracking_source_audit.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Original tracking text and distinct poison/parasite/deepening IDs retained; ownership/marker dispatch unresolved')
