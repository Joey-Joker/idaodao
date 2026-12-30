"""Build small evidence-only catalogs; never feed these directly to the client."""
from pathlib import Path
import json
import mmap
import re
import hashlib
import xml.etree.ElementTree as ET

OUT = Path(__file__).resolve().parent
SOURCE = OUT.parents[3] / 'analysis/server_build/out/tablebin_decomp.bin'
def rows(label):
    return json.loads((OUT/(label+'_rows.json')).read_text(encoding='utf8'))
def save(name, data):
    (OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')

skin = {int(r['skill_id']):r for r in rows('SkillSkinSkillTable_0') if r.get('career_id')=='2'}
skills = []
for r in rows('SkillExplainCfgClientTable_0'):
    if not r.get('SkillGroupStringID','').startswith('SKILLL_SW_'):
        continue
    sid = int(r['SkillGroupID'])
    content = r.get('ContentStr','')
    item = dict(reference_id=sid, id_field='SkillGroupID', symbolic_name=r['SkillGroupStringID'],
                acquisition_text=content or None, source='SkillExplainCfgClientTable_0',
                name=skin.get(sid,{}).get('skill_name'), runtime_lookup_verified=False,
                level_one_initial_grant_verified=False)
    if sid in skin:
        item['career_binding'] = dict(career_id=2,field='skill_id',source='SkillSkinSkillTable_0')
    match = re.search(r'(\d+)级',content)
    item['stated_acquisition_level'] = int(match.group(1)) if match else None
    item['main_quest_auto_learn_stated'] = '主线任务过程中自动学习' in content
    skills.append(item)

slots = [r for r in rows('SkillSlotPositionTable_0') if r.get('tag')=='m_vSkillSlotItems']
save('career2_skills.json',dict(
    career_id=2,internal_career='AC_BADAO',display_school='神威',
    status='Static reference evidence only; not an initial grant or usable-skill packet',
    skills=skills,slot_layout_source='SkillSlotPositionTable_0',slot_layout=slots,
    default_skill_to_slot_mapping=None,
    limitations=[
        'Core SkillLearnTable/SkillGroupTable entries remain high entropy in this decompressed stream.',
        'SkillGroupID and skin skill_id are reference identifiers; runtime SkillTable lookup must verify the protocol skillID and resulting groupID.',
        'Lv1 in symbolic names is a skill rank, not proof of character-level-one availability.',
        'Legacy tail SkillLearn.xml uses EQUIP_BD and 151xxxxx; excluded from current candidates.',
        'Skill slot table defines layout only, not default per-career contents.',
        'Nearby descriptions at offset177744668 belong to PartnerSkillTable, not player skill cost/effect definitions.'
    ]))

equipment = [dict(item_id=int(r['nShenweiId']),conversion_row=int(r['nIdx']),
                  source='ZhuanzhiEquipTable_0',source_field='nShenweiId',
                  name=None,equipment_slot=None,required_level=None,
                  initial_grant_verified=False,runtime_lookup_verified=False)
             for r in rows('ZhuanzhiEquipTable_0') if r.get('nIdx') in ['1','2','3','4']]
effects = []
sources = json.loads((OUT/'sources.json').read_text(encoding='utf8'))
with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
    for number in range(1,4):
        hit = mm.find(('BUFF_POTION_HPR_jinchuangyao'+str(number)).encode(),782_953_000,782_965_000)
        start = mm.rfind(b'<m_vecBuff ',hit-150,hit)
        end = mm.find(b'</m_vecBuff>',hit,hit+5000)+len(b'</m_vecBuff>')
        assert start>=0 and end>start
        raw=mm[start:end]
        label='LegacyPotionBuff_'+str(number)
        (OUT/(label+'.xml')).write_bytes(raw)
        attrs=ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]',rb'\1',raw)).attrib
        effects.append(dict(source=label,fields=attrs,item_id=None,
                            status='Legacy-looking buff data, not an item definition; runtime presence and associated item unknown'))
        sources=[s for s in sources if s['label']!=label]
        sources.append(dict(label=label,source=str(SOURCE),offset=start,length=len(raw),
                            sha256=hashlib.sha256(raw).hexdigest(),file=str(OUT/(label+'.xml'))))
save('sources.json',sources)
save('item_references.json',dict(
    status='Static references only; no validated initial inventory',
    career2_equipment_references=equipment,
    consumable_references=[dict(item_id=int(r['nItemId']),skill_id=int(r['nSkillId']),
                               source='SkillItemCDTable_0',purpose='文心研讨 consumed resource, not healing potion',
                               purpose_source='item_reference_contexts.json',name=None,
                               effect=None,runtime_lookup_verified=False)
                           for r in rows('SkillItemCDTable_0') if 'nItemId' in r],
    unbound_buff_effects=effects,
    verified_healing_item_ids=[],
    limitations=['Core ItemTable entries remain high entropy; no item-name/equipment-slot/level/effect join has been established.',
                 'Buff IDs, help-topic IDs, shop IDs and cosmetic reward IDs must not be mistaken for usable item IDs.',
                 'Conversion-table presence does not prove level-one equip eligibility.',
                 'Potion effect expressions are preserved literally; neither duration nor current runtime implementation has been verified.']))
print('skills',len(skills),'named career bindings',len(skin),'layout groups',len(slots),'equipment refs',len(equipment),'buff refs',len(effects))
