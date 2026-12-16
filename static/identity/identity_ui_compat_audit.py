"""Saved static byte guards and minimal proposed UI scopes; never installs hooks."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

def main():
 guards=[]
 for name,va,length in [('lua_loadbuffer',0x37919a0,24),('execute_string',0x2108060,24),('atlas_requirements_string_builder',0x1e16050,32),('general_condition_evaluator',0x1f0bd50,24),('atlas_leaf_callsite',0x1e167d5,5),('atlas_ui_requirement_callsite',0x2f08483,5),('execute_string_compile_callsite',0x21080c8,5)]:
  raw=n.rd(va,length);guards.append(dict(name=name,va=hex(va),bytes=length,expected=raw.hex(),sha256=hashlib.sha256(raw).hexdigest()))
 files=['identity_ui_compat_lua_compile_native.txt','identity_ui_compat_execute_string_native.txt','performance_atlas_requirements_native.txt','performance_atlas_managers_native.txt','performance_condition_types_native.txt','performance_world_clock_native.txt','activity_resources_20261101_084232.json']
 doc=dict(schema='identity-ui-compatibility-static-scope-v1',applied=False,
  sources=[dict(file=f,sha256=hashlib.sha256((HERE/f).read_bytes()).hexdigest())for f in files],guards=guards,
  guard_policy='Resolve VAs from owned module base. Require every prologue and exact E8 callsite byte sequence before use. Existing detour, identity mismatch or unsupported layout means skip; never follow/replace an arbitrary detour.',
  medicine=dict(native_loadbuffer='int37919A0(lua_State*rcx,constchar*rdx,size_tR8,constchar*R9)',
   execute_string='bool2108060(context*rcx,QSSmallString*rdx); native creates userChunk buffer/length then37919A0 at21080C8(return21080CD)',
   source_lifetime='37919BC/C3 stores caller source pointer/length in a stack reader;3791A22 synchronous protected parser3797FB0. Do not mutate source object/SSO ownership. If approved, allocate one temporary replacement source and keep its reference through native return; replace only argumentRDX andR8 length. Preserve L/chunkname/status and original Lua execution/stack handling.',
   exact_scope='Known nine item IDs plus byte-exact old UseCondition string, compilerRA21080CD, owned item UseCondition scope. Bare source matches elsewhere, parser bytecode, other chunks or ActorAddVitality server effect are untouched.',
   missing_proof='The outer ItemUseCondition→ExecuteString invocation supplying exact current item ID is not yet statically proven. No hook is ready to enable without that evidence or an explicit owner-reviewed narrower observation. First observe whether actual use requests are blocked.'),
  atlas=dict(signature='1E16050(StringResult*outRCX,constAtlasCfg*RDX,bool*aggregateR8,ActorContext*R9) returns originalStringResult*RAX, not bool.',
   dangers=['Replacing RAX with1 breaks a C++ string return and may crash cleanup.','Forcing aggregate booltrue after all four conditions would also suppress time57 or other original requirements.'],
   proposed_scope='Only entering1E16050 from RA2F08488 establishes same-thread nested Atlas scope. Read/verify atlasID and four(id,param) pairs at68/6C,90/94,B8/BC,E0/E4 against original89row catalog. Inside scope only1F0BD50 direct callerRA1E167DA may have AL result overridden after original evaluation.',
   leaves='Only retained native type14(travel completion),54(weather exact),56(weather category); exact captured conditionID/type and Atlas pair must match. Weather map parameter must match current original Atlas map. Type57 game-hour and every other leaf keep native result.',
   preserved='2F084A5..BB retains skill/actorlevel/materials/conditions AND;2F084C7 calls original2F08210 map/region gate; C++ strings/destructors and return values unchanged.',
   risks=['Tooltip caller2F0739E remains native and may display weather/travel unmet while the explicitly scoped offline action gate allows it.','No per-thread scope leak across nested calls/exception paths; mismatch always falls back native.','Server must enforce the same explicitly chosen offline leaf exemptions and all nonexempt constraints. UI results are not authority.']),
  clock=dict(reader='identity_ui_compat_clock.read_world_clock(rd,base), suppliedRPM only, no execution',
   mirror='game_hour(snapshot,wall_epoch) mirrors25470B0→2548C30→1F0C9CC using float32. Explicit UTC epoch+native connectionF8 offset+28800. Current-day seconds modulo original periodMinutes*60; normalize by clock+94; map original100percent segment weights starting index12; native57 uses the resulting game-cycle hour.',
   limitation='No live snapshot executed by this task. Reject absent/unstable/non100percent resource layout. Never substitute wall-clockhour for game-cyclehour. Native condition57 comparisons stay in performance runtime helper.'))
 (HERE/'identity_ui_compat_audit.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
 print('static guards',len(guards),'no runtime changes')
if __name__=='__main__':main()
