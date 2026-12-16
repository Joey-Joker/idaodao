"""Read historical instruction bytes, emit guarded observer definition only."""
from pathlib import Path
import json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as m
SITES={
 0x1d154e0:'receive_bc_sync',0x265d780:'actor_lookup',0x2f4f560:'controller_bc_sync',
 0x2f4f591:'actor_v1a0_return',0x2f4f631:'controller_actor_gates',
 0x2f4fbf0:'local_actor_branch',0x2f4fc12:'cached_actor_kind',
 0x2f4fde6:'reason13_direct_xyz',0x2f4fe1a:'physical_setter_call',
 0x1a70070:'player_position_setter',0x1a1ab90:'final_position_setter'}
rows=[dict(va=va,name=name,bytes=m.rd(va,16).hex()) for va,name in SITES.items()]
source='// Generated guards; definition only, no automatic hook installation.\n'
source+='globalThis.POSITION_CORRECTION_GUARDS='+json.dumps(rows,separators=(',',':'))+';\n'
source+=(HERE/'trace_position_correction_body.js').read_text(encoding='utf-8')
(HERE/'trace_position_correction.js').write_text(source,encoding='utf-8')
print('Wrote guarded trace definition:',len(rows),'sites')
