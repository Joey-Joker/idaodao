"""Bounded static candidate scan, not a CFG or proof of absent consumers."""
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import current_listen_static as m
from capstone.x86 import X86_OP_MEM


def scan():
    result = []
    for typ in range(42, 49):
        for form, disp in [('component', 0x948 + typ * 13 + 5), ('fight', typ * 13 + 5)]:
            needle = struct.pack('<I', disp)
            seen = set()
            for reg in m.MAP['regions']:
                raw = m.DUMP[reg['off']:reg['off'] + reg['size']]
                pos = -1
                while (pos := raw.find(needle, pos + 1)) >= 0:
                    for back in range(2, 12):
                        start = pos - back
                        if start < 0:
                            continue
                        ins = next(m.MD.disasm(raw[start:start+15], reg['va']+start, count=1), None)
                        if not ins or ins.address in seen or not (start <= pos and pos+4 <= start+ins.size):
                            continue
                        if any(op.type == X86_OP_MEM and op.mem.disp == disp for op in ins.operands):
                            seen.add(ins.address)
                            result.append(dict(type=typ, form=form, displacement=hex(disp),
                                               address=hex(ins.address), text=ins.mnemonic+' '+ins.op_str,
                                               bytes=ins.bytes.hex()))
    return result


if __name__ == '__main__':
    rows = scan()
    Path(__file__).with_name('rate_ref_candidates.json').write_text(json.dumps({
        'scope': 'Static displacement candidates, not validated consumers or a complete CFG',
        'component_rows': [r for r in rows if r['form']=='component'],
        'fight_counts': {typ: sum(r['type']==typ and r['form']=='fight' for r in rows) for typ in range(42,49)},
    }, indent=2), encoding='utf-8')
    print('candidate_count', len(rows))
    print('component_counts', {typ: sum(r['type']==typ and r['form']=='component' for r in rows) for typ in range(42,49)})
