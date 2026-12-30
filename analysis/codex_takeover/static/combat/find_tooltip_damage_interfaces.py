"""Bounded read-only native UI/Lua name lookup for skill tooltip damage."""
from pathlib import Path
import json,re,struct,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

def main():
    raw=n.EXE_PATH.read_bytes();rows=[];targets={}
    for m in re.finditer(rb'[ -~]{4,200}',raw):
        term=m.group().decode()
        if not re.search(r'(damage|hurt|skilldesc|skilltip|skilldamage|skilldmg|skill.*(?:value|description)|calc.*skill)',term,re.I):continue
        if not re.fullmatch(r'[A-Za-z_$][A-Za-z0-9_$:.<> *&-]{3,199}',term):continue
        try:va=n.IB+n.PE.get_rva_from_offset(m.start())
        except Exception:continue
        pointers=[];p=0;needle=struct.pack('<Q',va)
        while (p:=raw.find(needle,p))>=0:
            if p+16<len(raw):
                try:ref=n.IB+n.PE.get_rva_from_offset(p)
                except Exception:p+=1;continue
                pointers.append({'table_va':hex(ref),'next_qword':hex(struct.unpack_from('<Q',raw,p+8)[0]),'previous_qword':hex(struct.unpack_from('<Q',raw,p-8)[0])})
            p+=1
        rows.append({'name':term,'va':hex(va),'pointers':pointers});targets[va]=term
    refs=[];pat=re.compile(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    for region in n.MAP['regions']:
        code=n.DUMP[region['off']:region['off']+region['size']]
        for m in pat.finditer(code):
            off=m.start()
            if off+7>len(code):continue
            va=region['va']+off;target=va+7+struct.unpack_from('<i',code,off+3)[0]
            if target in targets:refs.append({'at':hex(va),'name':targets[target]})
    (HERE/'tooltip_damage_interfaces.json').write_text(json.dumps({'strings':rows,'rip_refs':refs},indent=2),encoding='utf-8')
    print('strings',len(rows),'refs',len(refs))
    print('\n'.join(f"{r['va']} {r['name']} {r['pointers']}" for r in rows if re.search(r'^(?:Get|Calc|Show|Format|Set|Add|Apply|Query|Compute|Refresh|Update)|Skill(?:Desc|Tip|Damage|Dmg)',r['name'],re.I)))

if __name__=='__main__':main()
