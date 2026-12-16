from inspect_native import m,HERE
import re
found=[]
for sec in m.PE.sections:
    data=sec.get_data()
    for hit in re.finditer(rb'[A-Za-z_][A-Za-z_0-9]{2,120}',data):
        s=hit.group().decode('ascii')
        if 'MSGID' in s and any(x in s.upper() for x in ('ATTR','UNIT_STATE','ACTOR_STATE','MOVE','INIT','LOAD')):
            found.append((hex(m.IB+sec.VirtualAddress+hit.start()),s))
(HERE/'speed_symbols.json').write_text(__import__('json').dumps(found,indent=2),encoding='utf-8')
print(found)
