"""Exact original module-buffer replacement at the original Lua compiler.

No attach,eval,native invocation or client access here. Main prepends the
source-only processor to the existing single compiler owner before loading.
No compile hit means no publication;this does not claim live UI validation.
"""
from pathlib import Path
import hashlib,json
from native_career_knack_text import lua_install
HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/knack/support_Common_169412251.bin'
SOURCE_SHA='51c0082791160711a95c46a7cc6e1ec0735f85db495a458baeb973a6cda21468'
COMPILER=0x37919a0
CALLS={0x21082b6:(0x21082b1,'e8ea966801'),0x2246b86:(0x2246b81,'e81aae5401')}
PROLOGUE='4c8bdc49895b0849897310574881ec90000000488bd94989'
POLICY='human-authorized-exact-original-AcupointTips-compile-source-v1'

def source():
 raw=SOURCE.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA or len(raw)!=48938:raise ValueError('Original AcupointTips full source changed')
 return raw

def replacement(raw,return_va):
 if type(raw)is not bytes or return_va not in CALLS or raw!=source():return None
 # Installer returns only to this private function. The original module
 # keeps its own chunk return (nil),L/chunkname/parser status and caller.
 suffix='\ndo\n local function __career_install_original_knack_text()\n'+lua_install()+'\n end\n __career_install_original_knack_text()\nend\n'
 return raw+suffix.encode('utf8')

def processor_configuration():
 old=source();new=replacement(old,next(iter(CALLS)))
 return dict(id='original-career21-knack-text-v1',policy=POLICY,
  calls=[dict(return_va=k,call_va=v[0],expected=v[1])for k,v in CALLS.items()],
  original=list(old),replacement=list(new),source_sha256=SOURCE_SHA,replacement_sha256=hashlib.sha256(new).hexdigest())

def processor_source():
 """Register data before shared identity owner binds;never attach twice."""
 registry=(HERE/'native_lua_source_processors.js').read_text('utf8')
 return registry+'\n;globalThis.__offlineLuaSourceProcessors.register('+json.dumps(processor_configuration(),separators=(',',':'))+');\n'

def hook_source():
 """Compatibility generator name;now source-only registry registration."""
 return processor_source()


def evidence():
 old=source();new=replacement(old,next(iter(CALLS)))
 return dict(policy=POLICY,original_source=dict(path=str(SOURCE.relative_to(HERE)),sha256=SOURCE_SHA,bytes=len(old)),
  replacement_sha256=hashlib.sha256(new).hexdigest(),replacement_bytes=len(new),compiler_va=hex(COMPILER),
  native_source='static/identity/identity_ui_compat_lua_compile_native.txt',
  synchronous_buffer_reader='37919BC/C3 stores RDX/R8;3791A22 calls original protected parser3797FB0;original EAX returned3791A54',
  allowed_return_addresses=[hex(v)for v in CALLS],original_return_preserved=True,
  no_arbitrary_eval=True,no_automatic_install=True,client_started=False,compile_hit_observed=False,render_verified=False,
  shared_owner='identity_ui_compat_hooks.js only;bind before its original compiler Interceptor and retain replacement buffer on that invocation through onLeave',
  no_second_compiler_attach=True,missing='Final owned startup must register processor before shared owner bind/module compile;exact bytes/caller hit and actual UI text require unified cold-to-client acceptance')
