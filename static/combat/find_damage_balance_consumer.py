"""Only original DamageBalance-related identifier references, read-only."""
from pathlib import Path
import re,struct,json,contextlib,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
raw=n.EXE_PATH.read_bytes();targets={}
for m in re.finditer(rb'[ -~]{4,180}',raw):
    token=m.group().decode()
    if not any(k in token.lower() for k in ('damagebalance','fdmgmultiratio')):continue
    try:targets[n.IB+n.PE.get_rva_from_offset(m.start())]=token
    except Exception:pass
refs=[]
for r in n.MAP['regions']:
    code=n.DUMP[r['off']:r['off']+r['size']]
    for m in re.finditer(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
        i=m.start()
        if i+7>len(code):continue
        va=r['va']+i;target=va+7+struct.unpack_from('<i',code,i+3)[0]
        if target in targets:refs.append({'address':hex(va),'name':targets[target],'string':hex(target)})
counts={term:{'PE_ascii':raw.count(term.encode()),'PE_utf16':raw.count(term.encode('utf-16le')),'retained_text_ascii':n.DUMP.count(term.encode()),'retained_text_utf16':n.DUMP.count(term.encode('utf-16le'))} for term in ('DamageBalance','fDmgMultiRatio')}
(HERE/'damage_balance_refs.json').write_text(json.dumps({'exact_byte_counts':counts,'strings':{hex(k):v for k,v in targets.items()},'refs':refs},indent=2),encoding='utf-8')
with (HERE/'damage_balance_native.txt').open('w',encoding='utf-8') as fp,contextlib.redirect_stdout(fp):
    for r in refs:print(r);n.dis(int(r['address'],16)-0x10,0x95)
print(json.dumps(refs,indent=2))
