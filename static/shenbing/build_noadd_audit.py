"""Trace each No-Add skill to native source and exact ShenBing level links."""
from pathlib import Path
import hashlib,json,struct

HERE=Path(__file__).resolve().parent


def build():
    effects=json.loads((HERE/'catalog_effects.json').read_text(encoding='utf-8'))
    source=Path(effects['source']['path']);raw=source.read_bytes()
    snapshots=[event.get('payload',event) for event in map(json.loads,raw.splitlines())]
    snapshots=[event['snapshot'] for event in snapshots if event.get('kind')=='shenbing_effect_resources']
    if len(snapshots)!=1 or snapshots[0].get('missing'):raise ValueError('incomplete_skill_source')
    rows={r['id']:r for r in snapshots[0]['rows']}
    resources=json.loads((HERE/'catalog.json').read_text(encoding='utf-8'))
    links={sid:[] for sid in effects['unsupported_skill_ids']}
    for table,rs in resources['tables'].items():
        if 'LevelPttTable' not in table:continue
        for key,row in rs.items():
            for index,sid in enumerate(row['m_nSkillIdArray']):
                if sid not in links:continue
                links[sid].append(dict(table=table,row_id=int(key),skill_index=index,
                    shenbing_id=row.get('m_nShenbingId'),zhiliao_id=row.get('m_nZhiliaoId'),
                    level=row.get('m_nShenbingLevel',row.get('m_nZhiliaoLevel')),
                    skill_deco_ids=row['m_nSkillDecoIdArray']))
    records={}
    for sid in sorted(links):
        row=rows[sid]
        if row.get('error'):raise ValueError('NoAdd source read error')
        header=bytes.fromhex(row['raw']);functions=row['functions']
        empty=all(functions[name].get('pointer')=='0x0' for name in ('Add','PreCast','Logic'))
        scripts={}
        for name,fn in functions.items():
            if fn.get('pointer')=='0x0':scripts[name]=dict(pointer='0x0');continue
            frames=[]
            for frame in fn.get('frames',[]):
                current=dict(index=frame['index'])
                for key in ('conditions','operations'):
                    current[key]=[dict(name=cell.get('operation_name'),
                        captured_arguments=[value.get('value') for value in cell.get('operand_strings',[])],
                        operand_vector_bytes=(int.from_bytes(bytes.fromhex(cell['raw'])[24:32],'little')-
                                              int.from_bytes(bytes.fromhex(cell['raw'])[16:24],'little')),
                        arguments_complete=(int.from_bytes(bytes.fromhex(cell['raw'])[24:32],'little')-
                                            int.from_bytes(bytes.fromhex(cell['raw'])[16:24],'little'))<=48)
                        for cell in frame.get(key,[])]
                frames.append(current)
            scripts[name]=dict(pointer=fn['pointer'],rtti=fn.get('rtti'),frames=frames)
        records[str(sid)]=dict(skill_id=sid,group_id=row['group_at8'],rank_word=struct.unpack_from('<I',header,0x28)[0],
            behavior_id=row['behavior_id'],level_links=links[sid],functions=scripts,
            classification='empty_client_definition_combat_passive' if empty else 'conditional_logic_router',
            current_offline_support=False,
            reason='No client Add/PreCast/Logic or behavior; authoritative conditional combat hook/resources not restored.' if empty
                   else 'ClearBuff/CastSkill, target/height branching and child scripts require authoritative evaluator/combat support; source captures only first3 arguments.')
    return dict(schema='original-shenbing-noadd-audit',version=1,
        source=dict(path=str(source),sha256=hashlib.sha256(raw).hexdigest()),records=records,
        categories={'empty_client_definition_combat_passive':sum(r['classification']=='empty_client_definition_combat_passive' for r in records.values()),
                    'conditional_logic_router':sum(r['classification']=='conditional_logic_router' for r in records.values())},
        scope='Source classification, not invented numeric bonuses or a claim of server combat support.')


if __name__=='__main__':
    result=build();destination=HERE/'noadd_audit.json'
    destination.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(path=str(destination),skills=len(result['records']),categories=result['categories'])))
