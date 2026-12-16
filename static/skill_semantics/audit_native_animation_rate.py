"""Saved artifacts only. Never opens a process, writes memory or sends packets.

Capstone/PE shell fallback observations are NOT REA Evidence. The installed
REA doctor reports missing Codex registration/provider mismatch;no config or
engine changes are necessary for this bounded offline proof.
"""
from pathlib import Path
import hashlib,json,sys,struct

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'static'))
import current_listen_static as original

GUARDS={
 'curve_vector_offset':(0x4a63c58,'4883c050'),
 'curve_element_name':(0x4a63d0f,'488d1572677c00'),
 'curve_scale_offset':(0x4a63ea3,'4883c104'),
 'report_state_byte_offset':(0x4a64198,'4883c16c'),
 'report_state_type_size':(0x4a641e6,'41b801000000'),
 'global_scale_boolean_offset':(0x4a642a8,'4883c16d'),
 'global_scale_boolean_type_size':(0x4a642f6,'41b801000000'),
 'graph_key_interner':(0x577fac,'488d1555f8f004'),
 'graph_key_global':(0x577fb8,'488905198a3006'),
 'receiver_cached_scale_store':(0x1a8f177,'f30f11b1c8050000'),
 'receiver_apply_control_parameter':(0x1a8f182,'ff90e8010000'),
 'curve_float_pair_read':(0x29fd804,'f3440f1044c104'),
 'curve_times_base_rate':(0x29fd897,'f3410f59c0'),
 'curve_apply_graph':(0x29fd8ac,'ff93e8010000'),
 'behavior_scale_slot_store':(0x29fdd21,'f30f11548130'),
 'behavior_product_first':(0x29fdd2e,'f30f104130'),
 'behavior_product_second':(0x29fdd38,'f30f594134'),
 'behavior_product_store':(0x29fdd3d,'f30f114138'),
 'common_product_getter_candidate':(0x18de920,'f30f104138c3'),
 'lua_global_sync_table':(0x5328fc0,'f80f5905000000000059190200000000'),
 'lua_global_sync_integer_store':(0x219599e,'895004'),
}

def validate(reader=original.rd):
 for name,(va,hexdata)in GUARDS.items():
  expected=bytes.fromhex(hexdata)
  if reader(va,len(expected))!=expected:raise ValueError('Saved animation-rate byte guard changed: '+name)
 key=b'ControlParameters|ActionSpeedScale\0';element=b'stAnimationSpeedScale\0'
 if reader(0x5487808,len(key))!=key:raise ValueError('Actual full graph control key required,not ActionSpeedScale suffix')
 if reader(0x522a488,len(element))!=element:raise ValueError('Original curve element type name changed')
 return True

def evidence():
 validate()
 paths=(original.EXE_PATH,original.DUMP_PATH,original.MAP_PATH)
 return dict(schema='saved-native-animation-rate-source-audit-v1',read_only=True,method='saved plaintext disassembly+PE metadata;NOT REA Evidence',
  sources={str(p):dict(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in paths},
  guard_bytes={n:dict(va=hex(va),bytes=b)for n,(va,b)in GUARDS.items()},
  definitions=dict(animation_behavior=dict(speed_curve_vector_offset='0x50',element_size=8,time_f32_offset=0,scale_f32_offset=4,
   report_state=dict(offset='0x6c',type='boolean byte'),global_speed_scale=dict(offset='0x6d',type='boolean byte;NOT float multiplier')),
   graph=dict(full_parameter='ControlParameters|ActionSpeedScale',file_offset='0x5086008',string_va='0x5487808',interned_key_global='0x68809d8',
    interner='0x577fa0',receiver_cache_setter='0x1a8f150',receiver_cached_f32_offset='0x5c8',actor_graph_setter_virtual='0x1e8',
    receiver_correction='29fd760 resolves complete Actor through265d780; old renderView label was unproven. Separate identity audit proves exact own Actor by RID, not a separate rendering view.'),
   runtime_curve=dict(consumer='0x29fd760',array_offset='0xa0',scale_read='0x29fd804',base_rate='actual behavior virtual+0xb0 result',
    graph_factor='virtual base result multiplied by selected positive curve scale;invalid/nonpositive curve scale falls back1',
    slot_setter='0x29fdd10',slot_offsets=['0x30','0x34'],product_offset='0x38',
    product_getter='0x18de920 returns+0x38; saved CSkillAnimBehavior RTTI/vtable5656a00+B0 now confirms this exact class link; see native_animation_instance_identity_audit.json'),
   lua_sync=dict(binding_table='0x5328fc0',function='0x2195900',input='one numeric Lua argument converted to integer',
    destination='global object [0x67f0c90]+4 subject to original global-mode guards',
    permission='No actor/skill/flow argument. Not a source-qualified single-phase animation codec. Not reused.')),
  original_resource_boundary=dict(tablebin_terms=dict(ActionSpeedScale=0,AnimationSpeedScale=0,mGlobalSpeedScale=0,mSpeedScales=0),
   tablebin_path=str(ROOT.parent/'server_build/out/tablebin_decomp.bin'),
   meaning='Exact ASCII names absent from saved2.5GB mixed XML/binary;does not prove serialized numeric fields absent or original callback null'),
  current_description=dict(root=19170201,text='沧海：在沧海状态下，施展速度加快',
   wuqu_group=19108100,wuqu_text='鹰击长空使用后，可更快接续断中流',
   policy='Current original text supplies no native playback scale. Existing LOCAL server hold.7/.5 is not evidence of client native speed.'),
  unresolved=['Actual original19170201/19120001 paid DEFAULT to a currently owned native runtime animation-behavior instance',
   'Skill/Buff/event/cmd or original sent packet field that owns runtime scale slot0/1 and restores it at phase end',
   'Runtime class/ctor and ownActor RID/context behavior-ID now statically proved separately; learned paid root/flow/generation linkage remains unproven',
   'Original native semantics for percentage/rate-vs-duration and stacking;no1.3/.5 float is inferred from a field name'],
  implementation=dict(production_added=False,native_rate_verified=False,native_writer_added=False,codec_invented=False,
   accepted_existing='Exact sealed server phase scheduling only. Preserve current LOCAL policy and originalGCD/CD;client visual-rate limit remains explicit.'),
  rea_status='No active REA tools;installed6.7.0 doctor Codex registration missing,selectedGhidra11.4 outside supported12.1 and Java nativeWin32 5;no config/engine/process changes')

if __name__=='__main__':
 result=evidence();out=Path(__file__).with_name('native_animation_rate_source_audit.json')
 out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps(dict(output=str(out),validated_guards=len(GUARDS),native_rate_verified=False),ensure_ascii=False))
