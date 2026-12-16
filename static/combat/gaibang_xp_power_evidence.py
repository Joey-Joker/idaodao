"""Finite original-code proof of XP units/power index; no live operations."""
from pathlib import Path
import hashlib,json,re,struct,sys,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

PROBES=((0x1D0622F,0x42),(0x1D81620,0x28),(0x1D107A9,0x85),
    (0x5CA920,0x24),(0x1B1BA98,0x43),(0x1B1F17B,0x1A),
    (0x1B1F2B5,0x66),(0x5CAC20,0x24),(0x5CA4A0,0x24),(0x1B1DD32,0x85),
    (0x21B7870,0x88),(0x1ADE1F0,0xC7))

def build():
    xml=CORE/'static/attr_definition_original.xml';doc=ET.fromstring(re.sub(r'\s+\[XlsProp\]="[^"]*"','',xml.read_text(encoding='utf-8-sig')))
    attr=next(e.attrib for e in doc.iter() if e.get('m_eAttrName')=='E_RES_ATTR_XP_MAX')
    assert int(attr['Id'])-1==64 and attr['m_fPrecision']=='1'
    assert struct.unpack('<Q',n.rd(0x54EB400+0x10,8))[0]==0x1D81620
    assert n.rd(0x53594FC,3)==b'XP\0'
    operations=[]
    for ins in n.MD.disasm(n.rd(0x1B1CE60,0x300),0x1B1CE60):
        for op in ins.operands:
            if op.type==3 and ins.reg_name(op.mem.base)=='rip':
                s=n.string(ins.address+ins.size+op.mem.disp)
                if s:operations.append(s)
    assert 'cost'not in operations
    blocks=[]
    for address,size in PROBES:
        blocks.append('\n'+hex(address)+'\n'+'\n'.join(f'{i.address:08x} {i.bytes.hex()} {i.mnemonic} {i.op_str}'for i in n.MD.disasm(n.rd(address,size),address)))
    listing='\n'.join(blocks)+'\n';(HERE/'gaibang_xp_power_native.txt').write_text(listing,encoding='utf8')
    report=dict(schema='original-xp-power4-proof-v1',read_only=True,
        original_exe_sha256=hashlib.sha256(n.EXE_PATH.read_bytes()).hexdigest(),
        native_listing_sha256=hashlib.sha256(listing.encode()).hexdigest(),
        attr_source=dict(path='static/attr_definition_original.xml',sha256=hashlib.sha256(xml.read_bytes()).hexdigest(),definition=attr,index=64),
        xp_atom=dict(text_va='0x53594fc',initializer='0x5ca920',intern_store='0x5ca938',global_atom='0x6896b40'),
        power=dict(index=4,registry_assignment='0x1d0622f',vtable='0x54eb400',callback='0x1d81620',current_offset='0x120',maximum_offset='0x124',xor='0xa59cf5b6'),
        scene_enter=dict(power_array_offset='0x600',xp_current_offset='0x610',fight_array_offset='0x78e',xp_max_offset='0x88e',fight_index=64),
        match_res=dict(registration_name='0x1b1baab',registration_callback_assignment='0x1b1bad4',callback='0x1b1f090',xp_atom_comparison='0x1b1f17b',
            xp_current_read='0x1b1f184',xp_max_read='0x1b1f18a',percent_atom='0x6896bc0',percent_initializer='0x5cac20',
            number_mode='Only Percent takes max/100 scaling at1B1F2DE..2FE; captured Number bypasses it.',
            comparator='1B1DCE0 signed integer comparison;less-than atom6896A80(init5CA4A0) selects setl at1B1DD97/99'),
        current_client_context_operation_registry=dict(constructor='0x1b1ce60',bounded_end='0x1b1d160',names=operations,cost_registered=False),
        show_actor_xp=dict(lua_binding='0x532a6a0 nameShowActorXp/callback21B7870',consumer='0x1ade1f0',
            ui_calls=['0x1ade231','0x1ade26f','0x1ade2ad'],method='showXP',
            boundary='This finite native function dispatches UI methods,not a proved positive resource4 grant. The AS3 internals/server tutorial reward are not recovered here.'),
        cost_direction='UNRECOVERED. Captured cost(EventSource,Add,XP,500) is not authority to interpret Add as gain or loss; no cost callback in this bounded client operation registry.',
        policy='No production change, XP grant, inferred XP gain rate or child-stage scheduling. Number500 is a raw XP threshold, not percent or character-level experience.')
    (HERE/'gaibang_xp_power_evidence.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return report

if __name__=='__main__':
    p=build();print(json.dumps(dict(power=p['power']['index'],threshold_units='raw XP',client_operation_names=len(p['current_client_context_operation_registry']['names']),cost_direction=p['cost_direction']),ensure_ascii=False))
