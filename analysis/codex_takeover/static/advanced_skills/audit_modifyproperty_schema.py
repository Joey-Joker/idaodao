"""Read-only original native evidence for QS atoms versus attribute domains."""
from pathlib import Path
import contextlib,hashlib,json,sys,xml.etree.ElementTree as ET,re
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'static'))
import current_listen_static as native

def main():
    enums=json.loads((ROOT/'static/shenbing/original_fight_enum.json').read_text(encoding='utf-8'))
    entry=enums['enums']['E_RES_ATTR_CUSTOM_0_RESTORE']
    assert entry['index']==77 and entry['name_address']=='0x4c45784' and entry['value_address']=='0x4c4578b'
    # Require the actual saved native instruction, rather than trusting the JSON.
    assert native.rd(0x4c4578b,5)==bytes.fromhex('ba4d000000')
    xml=(ROOT/'static/attr_definition_original.xml').read_bytes().replace(b'[XlsProp]',b'XlsProp')
    definition=next(r.attrib for r in ET.fromstring(xml).iter() if r.get('m_eAttrName')=='E_RES_ATTR_CUSTOM_0_RESTORE')
    assert definition['Id']=='76' and definition['m_fPrecision']=='1'
    with (HERE/'modifyproperty_schema_native.txt').open('w',encoding='utf-8') as stream,contextlib.redirect_stdout(stream):
        for va,size in ((0x4c45784,0x27),(0x2c90ac4,0x20),(0x2c90ee0,0x34),(0x2ad5994,0x28)):
            native.dis(va,size)
    result=dict(schema='original-qs-property-domain-audit',version=1,
        source=dict(saved_text=str(native.DUMP_PATH),saved_text_sha256=hashlib.sha256(native.DUMP).hexdigest()),
        known=dict(enum_name='E_RES_ATTR_CUSTOM_0_RESTORE',native_enum_value=77,definition_row_id=76,wire_index=75,
            precision='1',native_register_name='0x4c45784',native_register_value='0x4c4578b',native_register_call='0x4c45795',
            definition=definition),
        qs_schema=dict(expression='QSCompiledExpression',frame_stride=48,term_stride=40,literal_cell_stride=16,
            term_name_offset=0,term_arguments_begin_offset=16,term_arguments_end_offset=24,
            literal_cell_flag_u64_offset=0,literal_cell_source_pointer_offset=8,
            modifyproperty_source_atoms=['property','arithmetic_operator','value'],
            original_consumer_offsets=[8,24,40],original_consumer='0x2c90ac4..0x2c90adc',
            limitation='16-byte flag is not established as the property enum itself; source numeric atoms are not cache indices'),
        separate_namespace=dict(example='LiDao',ui_whole_property_value=5,primary_value=0,native_registration='0x2ad5994..0x2ad59b0'),
        unresolved_aliases=['BaqiRestore','Custom0Restore'],
        bounded_search=dict(pe_exact_zero_terminated_aliases='Neither BaqiRestore nor Custom0Restore found',
            tablebin_exact_aliases='Neither BaqiRestore nor Custom0Restore found in the2.5GB decompressed TableBin source',
            limitation='Other VFS/Lua/runtime namespaces not exhaustively searched; absence here is not absence of an original mapping'),
        rule='Join explicit E_RES_ATTR identity to XML definition name, then derive wireId. Do not treat arbitrary QS source numbers/flags as native enums or cache slots.')
    (HERE/'modifyproperty_schema_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result['known'],ensure_ascii=False))

if __name__=='__main__':main()
