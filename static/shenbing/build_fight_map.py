"""Keep original native-enum and attribute-wire index domains separate."""
from pathlib import Path
import hashlib,json,re,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as native
from capstone.x86 import X86_OP_MEM,X86_OP_IMM,X86_REG_RIP

HERE=Path(__file__).resolve().parent
START=0x4c44bcf
SIZE=0x1a00


def crosswalk(enums,definitions,properties):
    """Exact enum-name join; native registration and XML row IDs differ."""
    if set(enums)!=set(definitions) or len(definitions)!=169:
        raise ValueError('original definition/enum name coverage mismatch')
    if {int(row['Id'])for row in definitions.values()}!=set(range(1,170)):
        raise ValueError('original wire definition ID coverage mismatch')
    domains={}
    for name,definition in definitions.items():
        native_index=enums[name]['index'];row_id=int(definition['Id'])
        domains[name]={'enum_name':name,**enums[name],
          'native_enum_index':native_index,'wire_index':row_id-1,
          'definition_row_id':row_id,'precision':definition['m_fPrecision'],
          'format':definition['m_eAttrFormat'],
          'minimum':definition['m_nDownlimit'],'maximum':definition['m_nUplimit']}
    mapping={}
    for prop in sorted(properties):
        words=re.sub('([a-z0-9])([A-Z])',r'\1_\2',prop)
        words=re.sub('([A-Z])([A-Z][a-z])',r'\1_\2',words).upper()
        name='E_RES_ATTR_'+words
        if name not in domains:raise ValueError('unmatched property '+prop)
        mapping[prop]=dict(domains[name])
    return mapping,domains


def build():
    name=None;value=None;name_at=None;value_at=None;enums={}
    code=native.rd(START,SIZE)
    for ins in native.MD.disasm(code,START):
        if ins.mnemonic=='lea' and ins.op_str.startswith('r8,'):
            operand=ins.operands[1]
            if operand.type==X86_OP_MEM and operand.mem.base==X86_REG_RIP:
                text=native.string(ins.address+ins.size+operand.mem.disp)
                if text and text.startswith('E_RES_ATTR_'):
                    name=text;name_at=ins.address
        if ins.mnemonic=='mov' and ins.op_str.startswith('edx, ') and ins.operands[1].type==X86_OP_IMM:
            value=ins.operands[1].imm;value_at=ins.address
        if ins.mnemonic=='xor' and ins.op_str=='edx, edx':value=0;value_at=ins.address
        if ins.mnemonic=='call' and ins.op_str=='0x70f390' and name is not None:
            if not name.startswith('E_RES_ATTR_FORMAT_'):
                enums[name]={'index':value,'name_address':hex(name_at),'value_address':hex(value_at)}
            name=None
    if len(enums)!=169 or {row['index'] for row in enums.values()}!=set(range(169)):
        raise ValueError('original enum registration incomplete')
    source={'source':'Original169-member native E_RES_ATTR enum4C44BCF..4C46568',
            'registration_bytes_sha256':hashlib.sha256(code).hexdigest(),'enums':enums}
    (HERE/'original_fight_enum.json').write_text(json.dumps(source,indent=2),encoding='utf-8')
    effects=json.loads((HERE/'catalog_effects.json').read_text(encoding='utf-8'))
    props={op['property'] for row in effects['skills'].values() for op in row['ops'] if op.get('family')=='fight'}
    derivation=json.loads((HERE/'attribute_derivation_catalog.json').read_text(encoding='utf-8'))
    mapping,domains=crosswalk(enums,derivation['attribute_definitions'],props)
    definition_source=next(row for row in derivation['sources']if row['table']=='UNIT_ATTR_RES_DEFINITION_TABLE')
    result={'schema':'original-shenbing-fight-property-crosswalk','version':2,'properties':mapping,
      'attribute_domains':domains,
      'index_domains':{'index':'Deprecated explicit alias of native_enum_index, NEVER the packet index',
        'native_enum_index':'E_RES_ATTR registration code numeric value',
        'wire_index':'UNIT_ATTR_RES_DEFINITION_TABLE.Id-1, used by 3FD/515 arrays/records'},
      'sources':{'native_enum':{k:v for k,v in source.items()if k!='enums'},
        'wire_definitions':definition_source,
        'literal_properties_sha256':hashlib.sha256((HERE/'catalog_effects.json').read_bytes()).hexdigest(),
        'wire_domain_native_anchor':'ratings/protocol_audit.txt: 515 consumer2F91A70 copies component+948+type*13; QS_PROPERTY_GONGLI getter2BAE0D8 reads+DEC=wire91.merged; XML ZHANLI Id92, native enum93.'},
      'evidence':'Exact same enum-name joins all169 XML definitions to native registration. Native enum and packet index are separate domains. Always use explicit wire_index for fight updates, native_enum_index for native enum references; precision remains the original decimal XML value.'}
    (HERE/'fight_property_map.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'native_enum_members':len(enums),'actual_property_crosswalks':len(mapping)}))


if __name__=='__main__':build()
