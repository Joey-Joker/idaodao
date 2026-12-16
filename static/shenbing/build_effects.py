"""Normalize original pure SkillData snapshots; never parse prose descriptions."""
from pathlib import Path
from decimal import Decimal,InvalidOperation
import hashlib,json,math,sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from native_skill_entries import entry_from_resource
FUNCTIONS={
 'ModifyPrimeProperty':('primary',True),
 'ModifyPrimePropertyNotAffectZhanli':('primary',False),
 'ModifyProperty':('fight',True),
 'ModifyPropertyNotAffectZhanli':('fight',False),
}
PRIMARY={'LiDao':0,'GenGu':1,'YuanQi':2,'ShenFa':3,'DongCha':4,'RenJin':5,'gongli':6,'Gongli':6,'JianXin':7,'Jianxin':7}


def normalize_row(row,fight_map=None):
    if fight_map is None:
        map_path=HERE/'fight_property_map.json'
        fight_map=json.loads(map_path.read_text(encoding='utf-8'))['properties'] if map_path.exists() else {}
    result={'skill_id':row['id'],'group_id':None,'rank':None,'ops':[],'conditions':[],'unsupported':[]}
    def bad(reason):
        if reason not in result['unsupported']:result['unsupported'].append(reason)
    try:
        identity=entry_from_resource(row)
        result.update(group_id=identity.group_id,rank=identity.level)
    except ValueError as error:bad('learning identity: '+str(error))
    if row.get('error'):bad('row read error: '+row['error'])
    fn=row.get('functions',{}).get('Add')
    if not fn:bad('Add definition missing');return result
    if fn.get('pointer')=='0x0':bad('No Add expression; other skill behavior requires separate audit');return result
    if fn.get('rtti')!='.?AVQSCompiledExpression@@':bad('Add expression type unsupported')
    for key,value in fn.items():
        if key.endswith('_error'):bad(key+': '+str(value))
    frames=fn.get('frames',[])
    if fn.get('frame_count')!=len(frames):bad('incomplete expression frames')
    for frame in frames:
        for key,value in frame.items():
            if key.endswith('_error'):bad('frame '+key+': '+str(value))
        conditions=frame.get('conditions',[])
        if frame.get('conditions_count')!=len(conditions):bad('incomplete conditions')
        if conditions:
            result['conditions'].append({'frame':frame['index'],'cells':conditions})
            bad('conditional expression requires evaluation; not treated as unconditional')
        operations=frame.get('operations',[])
        if frame.get('operations_count')!=len(operations):bad('incomplete operations')
        for node in operations:
            function=node.get('operation_name')
            args={a['offset']:a.get('value') for a in node.get('operand_strings',[])}
            prop=args.get(8);operator=args.get(0x18);raw_value=args.get(0x28)
            op={'frame':frame['index'],'index':node['index'],'function':function,
                'property':prop,'operator':operator,'raw_value':raw_value,'value':None,
                'conditions':bool(conditions),'unsupported':[]}
            for key,value in node.items():
                if key.endswith('_error'):op['unsupported'].append(key+': '+str(value))
            if any('error' in a for a in node.get('operand_strings',[])):op['unsupported'].append('operand read error')
            if function not in FUNCTIONS:op['unsupported'].append('unknown operation function')
            else:
                op['family'],op['affects_zhanli']=FUNCTIONS[function]
                if op['family']=='primary':
                    if prop not in PRIMARY:op['unsupported'].append('unknown primary property')
                    else:op['primary_index']=PRIMARY[prop]
                else:
                    mapped=fight_map.get(prop)
                    if mapped is None:op['unsupported'].append('fight property has no audited native enum mapping')
                    else:
                        native=mapped.get('native_enum_index');wire=mapped.get('wire_index')
                        if (type(native) is not int or not 0<=native<169 or
                            type(wire) is not int or not 0<=wire<169 or mapped.get('index')!=native):
                            op['unsupported'].append('fight property requires distinct audited native-enum and wire index domains')
                        else:
                            # Keep the old field only as an explicitly labelled
                            # compatibility alias. It is NOT the3FD/515 slot.
                            op['fight_index']=mapped['index']
                            op['fight_index_domain']='native_enum'
                            op['native_enum_index']=native;op['wire_index']=wire
                            op['definition_row_id']=mapped['definition_row_id']
                            op['fight_enum']=mapped['enum_name']
                            op['precision']=mapped['precision']
                            op['format']=mapped['format']
            if operator not in ('Add','MulRange','Mul'):op['unsupported'].append('unknown arithmetic operator')
            try:
                if not isinstance(raw_value,str) or not raw_value.strip():raise InvalidOperation
                number=Decimal(raw_value)
                if not number.is_finite() or not math.isfinite(float(number)):raise InvalidOperation
                op['value']=float(number)
                op['exact_value']=str(number)
            except (InvalidOperation,ValueError,OverflowError):op['unsupported'].append('value is not a finite numeric literal')
            result['ops'].append(op)
            if op['unsupported']:bad('one or more operations unsupported')
    return result


def build(source,destination=None,*,allow_incomplete=False):
    source=Path(source);raw=source.read_bytes();snapshots=[]
    for line in raw.splitlines():
        event=json.loads(line);event=event.get('payload',event)
        if event.get('kind')=='shenbing_effect_resources':
            if event.get('error'):raise ValueError('original snapshot error: '+event['error'])
            snapshots.append(event['snapshot'])
    if len(snapshots)!=1:raise ValueError('one complete effect snapshot required')
    snapshot=snapshots[0];rows=snapshot['rows'];ids=[r['id'] for r in rows]
    if len(ids)!=len(set(ids)):raise ValueError('duplicate source skill IDs')
    if snapshot.get('missing'):raise ValueError('original skill definitions missing')
    read_errors=[r['id'] for r in rows if r.get('error')]
    if read_errors and not allow_incomplete:raise ValueError('incomplete source rows: '+str(len(read_errors)))
    map_path=HERE/'fight_property_map.json'
    fight_map=json.loads(map_path.read_text(encoding='utf-8'))['properties'] if map_path.exists() else {}
    skills={str(row['id']):normalize_row(row,fight_map) for row in rows}
    result={'schema':'original-shenbing-skill-expressions','version':1,
      'source':{'path':str(source.resolve()),'sha256':hashlib.sha256(raw).hexdigest(),
                'rows':len(rows),'remaining_byte_budget':snapshot.get('remaining_byte_budget')},
      'semantics':{'origin':'SkillData.Add.QSCompiledExpression operands; never prose descriptions',
        'primary_indices':PRIMARY,'primary_evidence':'original PRIME_ATTR enum registration4CC1C54..4CC1D81',
        'fight_evidence':'fight_property_map.json, original169-member native E_RES_ATTR enum registration4C44BCF..4C46568; XML definition row ID is not its enum index',
        'fight_index_domains':{
          'fight_index':'Legacy compatibility alias of native_enum_index, explicitly fight_index_domain=native_enum. Never use as a wire attribute slot.',
          'native_enum_index':'Original E_RES_ATTR native enum registration value.',
          'wire_index':'Independent current3FD/515 attribute-array slot, original attribute definition row Id-1. Not the native enum value.'},
        'arithmetic':'Operators and raw literals are retained exactly. MulRange rounding/base/order and Mul composition are not proved by this extraction.',
        'learning_identity':'Original SkillData group at+8 and rank at+28, checked against captured raw bytes. These identify187 entries; they do not authorize unimplemented No-Add effects.',
        'stat_effects':'affects_zhanli comes from original function names; False does not mean no actual stat effect.'},
      'skills':skills,'unsupported_skill_ids':[int(k) for k,r in skills.items() if r['unsupported']],
      'read_error_skill_ids':read_errors}
    if destination is None:destination=HERE/'catalog_effects.json'
    Path(destination).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result


if __name__=='__main__':
    result=build(sys.argv[1],sys.argv[2] if len(sys.argv)>2 else None)
    print(json.dumps({'skills':len(result['skills']),'unsupported':len(result['unsupported_skill_ids']),
                      'read_errors':len(result['read_error_skill_ids'])}))
