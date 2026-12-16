"""Reduce the complete original Yanwu capture without assigning AI enum meanings."""
from pathlib import Path
import hashlib,json,struct,sys

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
CAPTURE=HERE/'mode_39b50831f00e4222a0cfe423adca1a49_native.json'
BEHAVIOR=HERE/'mode_39b50831f00e4222a0cfe423adca1a49_behaviors.json'
sys.path.insert(0,str(HERE.parent/'dungeons'))
from extract_single_longshoushan import xml


def source(path):
    raw=path.read_bytes()
    return dict(path=path.relative_to(CORE).as_posix(),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())


def operation(row):
    return dict(index=row['index'],operation_name=row['operation_name'],word8=row['word8'],word12=row['word12'],
        arguments=[dict(flag=a['flag'],value=a['value']) for a in row['arguments']])


def functions(rows):
    return {name:dict(null=f['pointer']=='0x0',frames=[dict(index=frame['index'],
        conditions=[operation(r) for r in frame['conditions']],
        operations=[operation(r) for r in frame['operations']]) for frame in f['frames']]) for name,f in rows.items()}


def ai_record(node):
    attrs={k:v for k,v in node.attrib.items() if k not in ('IsStaticArray','ArrayCount','XlsProp')}
    return dict(tag=node.tag,attributes=attrs,children=[ai_record(c) for c in node])


def main():
    capture=json.loads(CAPTURE.read_text(encoding='utf-8'))
    behavior=json.loads(BEHAVIOR.read_text(encoding='utf-8'))
    assert capture['capture_complete'] and capture['read_only'] and not capture['process_writes']
    native=capture['conditions']
    assert native['capture_complete'] and native['buffs']['capture_complete']
    assert {r['id'] for r in native['skills']}=={122504463,122504464}
    assert {r['id'] for r in native['buffs']['rows']}=={1002,1015,1016,1036,2122,1299140,1299141,1299144}
    assert behavior['capture_complete'] and behavior['read_only'] and not behavior['process_writes']
    result=dict(schema='original-kaifeng-yanwu-mode-effects-v1',source=source(CAPTURE),
        executable_sha256=capture['exe_sha256'],skills={},buffs={},behaviors={},ai={},
        client_callback=dict(logic_type=1,logic_id=410220,event_type=667497,parameters=[0,0,0,0],opcode=0x138D,
            builder='intro_protocol.build_generic_event',requires_full_data=True,
            source=source(HERE.parent/'dungeons/event_chain/common_logic/Common_126764020.lua'),
            codec_evidence=source(HERE.parent/'dungeons/intro_native/INTRO_PROTOCOL_AUDIT.txt')),
        limits=['AI numeric action, condition, comparison and timer enums are literal original values; their engine mapping remains unresolved.',
            'Behavior RTTI and proved motion/time fields are decoded; unknown event bodies and server scheduling remain unresolved.',
            'Buff definitions do not supply durations; original BornEvent and AI applications supply their own literal duration arguments.',
            'Buff 1015 has an original invulnerability name and no QS functions; its native engine special case is not recovered by this capture.',
            'Buff 1299141 is named protection effect and references Buff 1299136. It must not be treated as a recovered Yanwu roll status merely because AI references its ID.'])
    for row in behavior['conditions']['motion']['rows']:
        events=[]
        for element in row['elements']:
            for group in element['groups']:
                for strike in group['strikes']:
                    for case in strike['cases']:
                        for event in case['events']:
                            item={k:event[k] for k in ('type','raw_size','typed_layout') if k in event}
                            item['rtti']=event['rtti']['rtti_name']
                            item['context']=dict(element_usage=element['usage'],element_signature=element['signature'],
                                group=group['name'],strike_time=strike['time'],strike_type=strike['strike_type'],case_type=case['case_type'],is_default=case['is_default'])
                            for k in ('typed_buff_id','penetration','left_time','duration','signed_length','height','dash_type','target','distance','max_distance','rotate_angle','vertical_approach','vertical_to_target','reference_position_type','ignore_block'):
                                if k in event:item[k]=event[k]
                            if event['type']==2:
                                item['left_time'],item['duration']=struct.unpack_from('<ff',bytes.fromhex(event['raw_hex']),12)
                                item['timing_source']=source(HERE/'mode_buff_timing_layout.json')
                            events.append(item)
        result['behaviors'][str(row['skill'])]=dict(skill=row['skill'],behavior=row['behavior'],
            source=source(BEHAVIOR),strike_times=[s['time'] for e in row['elements'] for g in e['groups'] for s in g['strikes']],
            movement_groups=[mg for e in row['elements'] for g in e['groups'] for s in g['strikes'] for c in s['cases'] for mg in c['movement_groups']],
            events=events)
    for row in native['skills']:
        result['skills'][str(row['id'])]={k:row[k] for k in ('id','rank','raw_sha256','subSkills','behaviorID','costMP','cdCheckType','cdLength','noCDCount','selection')}
        result['skills'][str(row['id'])]['functions']=functions(row['functions'])
    for row in native['buffs']['rows']:
        result['buffs'][str(row['id'])]={k:row[k] for k in ('id','raw_sha256','behavior','group','level','maxStack','categories','param','flags','strings')}
        result['buffs'][str(row['id'])]['functions']=functions(row['functions'])
    evidence=json.loads((HERE/'mode_resources.json').read_text(encoding='utf-8'))
    for row in evidence['records']:
        if row['kind']=='fighting_ai':
            root=xml((HERE/row['file']).read_bytes())
            parents={child:parent for parent in root.iter() for child in parent}
            by_id={node.attrib['iId']:node for node in root.iter() if 'iId' in node.attrib}
            for group in row['groups']:
                node=by_id[group['attributes']['iId']]
                parent=parents[node]
                while parent is not root and 'iId' not in parent.attrib:parent=parents[parent]
                group['parent_id']=parent.attrib.get('iId')
                group['condition_groups']=[ai_record(c) for c in node.findall('stCondSet/vecGroups/vecGroups')]
            result['ai'][str(row['id'])]=dict(source=source(HERE/row['file']),groups=row['groups'],
                message_maps=[ai_record(n) for n in root.findall('astMsgMap/astMsgMap')])
        elif row['kind']=='chat_16891':
            result['return_chat']=dict(source=source(HERE/row['file']),**row['tree']['attributes'])
    target=HERE/'mode_effects.json'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(file=str(target),bytes=target.stat().st_size,skills=list(result['skills']),buffs=list(result['buffs']),ai=list(result['ai'])),ensure_ascii=False))


if __name__=='__main__':main()
