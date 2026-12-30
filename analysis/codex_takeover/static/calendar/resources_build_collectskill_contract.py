"""封存900202相关原Entity/工具schema及原生字段身份；不补造缺失Skill行。"""
from pathlib import Path
import hashlib
import html
import json
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ATTR = re.compile(r'([A-Za-z0-9_]+)="([^"]*)"')
COL = re.compile(r'<mColumnDesc\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>')


def main():
    source = HERE / 'resources_collectskill_data_org_dyn_2363687.bin'
    text = source.read_text('utf-8')
    settings = []
    entity_fields = {'m_bCollectable', 'm_nSkillsn', 'm_nSkillsnName', 'm_szCollectText', 'm_nCollectTime',
                     'm_nMaxOpDistance', 'm_nMinOpDistance', 'm_szCondition', 'm_szPreAction', 'm_szPostAction',
                     'm_szVisibleCondition', 'm_bCanDisappear', 'm_bCanShare', 'm_iHideTime', 'm_szGatherSound',
                     'm_nDropId', 'm_nDropIdName', 'm_nOpenPanelType', 'm_nRefreshInterval', 'm_nRefreshTimes'}
    skill_fields = {'m_eCastType', 'm_eCastTypeTip', 'm_fCastLength', 'm_fCastInterval', 'm_bCastInterruptable',
                    'm_bLogicinterruptable', 'OnReading', 'OnInterrupt', 'OnFinish', 'OnCast', 'PreCast',
                    'm_eDoClientLuaStringStage', 'm_bCanCastWithoutSingleTarget', 'SelectMethod', 'SelectModelType'}
    selected = ET.Element('OriginalCompilerSchemaSelected')
    for match in re.finditer(r'(<mDataFileSetting\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>)(.*?)</mDataFileSetting>', text, re.S):
        attrs = {k: html.unescape(v) for k, v in ATTR.findall(match[1])}
        path = attrs.get('mDataFullPath', '')
        if not (path == 'Data/Table/SkillLogical/' or 'Entity' in attrs.get('mDataFileName', '')):
            continue
        rows = []
        for row_match in COL.finditer(match[2]):
            a = {k: html.unescape(v) for k, v in ATTR.findall(row_match[0])}
            name = a.get('mName', '')
            if name in entity_fields or name in skill_fields or (path == 'Data/Table/SkillLogical/' and any(s in name for s in ('Target', 'Select', 'Condition'))):
                rows.append(a)
        if not rows:
            continue
        settings.append(dict(raw_setting=attrs, columns=rows))
        out = ET.SubElement(selected, 'mDataFileSetting', attrs)
        for row in rows:
            ET.SubElement(out, 'mColumnDesc', row)
    entity = json.loads((HERE / 'resources_force_entity_2430014_catalog.json').read_text('utf-8'))
    assert entity['entity_raw']['m_nSkillsn'] == '900202' and entity['entity_raw']['m_nCollectTime'] == '3000'
    assert any(c.get('mName') == 'm_nCollectTime' and c.get('mRemark') == '单位为毫秒' for s in settings for c in s['columns'])
    ET.ElementTree(selected).write(HERE / 'tables_collectskill_schema_selected.xml', encoding='utf-8', xml_declaration=True)
    doc = dict(schema='original-entity2430014-collectskill900202-resource-contract-v1',
               entity_id=2430014, entity_raw=entity['entity_raw'],
               skill_reference=dict(id=900202, symbol=entity['entity_raw']['m_nSkillsnName'],
                                    original_column_label='采集技能ID', full_skill_row_recovered=False,
                                    cast_type_value=None, cast_tip_value=None, cast_length_value=None,
                                    movement_interruptable_value=None, target_selection_value=None,
                                    logical_expressions=None),
               original_entity_timer=dict(field='m_nCollectTime', offset='0xD0', value=3000, unit='milliseconds',
                                          text='翻找中', text_field='m_szCollectText',
                                          source_label='采集读条时间;单位为毫秒',
                                          original_server_timer_writer_recovered=False),
               compiler_schema=settings,
               skill_native_fields={'0x54': 'm_eCastType', '0x58': 'm_eCastTypeTip',
                                    '0x5C': 'm_fCastLength (float)', '0x3F': 'm_bCastInterruptable (bool)'},
               original_enums=dict(CT_INSTANT=0, CT_CHANT=1, CT_DELEGATE=6, CTT_CHANT=2),
               distinction='CT_DELEGATE6 is actual collection cast type; CTT_CHANT2 is a separate presentation type. These enum identities do not establish900202 actual row values.',
               entity_event_semantics=dict(m_szPreAction='采集前事件，和读条同时进行',
                   m_szPostAction='采集后事件，读条完后执行', m_szGatherSound='采集成功音效',
                   m_bCanDisappear='使用完后是否应该消失', m_bCanShare='采集是否可以组队或团队共享',
                   m_iHideTime='永久类型的物件，采集后的隐藏时间'),
               entity_native_fields={'0xA0': 'm_nSkillsn', '0xA4': 'm_bReplaceGatherIcon',
                                     '0xD0': 'm_nCollectTime', '0x1D8': 'm_bCanDisappear',
                                     '0x1E0': 'm_iHideTime', '0x204': 'm_nOpenPanelType'},
               boundary=dict(original_entity_preaction_explicit='m_szPreAction' in entity['entity_raw'],
                             original_entity_postaction_explicit='m_szPostAction' in entity['entity_raw'],
                             original_entity_drop_explicit='m_nDropId' in entity['entity_raw'],
                             required_quest_condition='IsQuestAccepted(45487)',
                             required_quest_fact='QRT_TRIG_ENTITY2430014 count1 on child45487; parent45485 grants original reward only after normal commit',
                             finish_cancel_rpc='not established by resource definitions; protocol task tracks actual wire',
                             offline_reconstruction='3000ms server timer can use proven Entity field, while completion/continuous eligibility/cancel policy is explicitly local and independently verified'),
               sources=dict(compiler=dict(archive='data_org_dyn.sfc', frame=2363687, file=source.name,
                                          sha256=hashlib.sha256(source.read_bytes()).hexdigest()),
                            entity='resources_force_entity_2430014_catalog.json',
                            reflection='resources_collectskill_reflection_code.txt',
                            entity_reflection='resources_force_entity_reflection_code.txt',
                            source_search='resources_collectskill_dynamic_sources.json;resources_collectskill_common_sources.json;resources_collectskill_exact_path_probe.json'))
    (HERE / 'resources_collectskill_900202_contract.json').write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(entity=2430014, skill_reference=900202, proven_entity_timer_ms=3000,
                          selected_schema_settings=len(settings), columns=sum(len(s['columns']) for s in settings),
                          skill_row_recovered=False), ensure_ascii=False))


if __name__ == '__main__':
    main()
