"""Read-only direct callsites for special wardrobe slots33/50."""
from pathlib import Path
import sys,struct,json,io,contextlib
HERE=Path(__file__).resolve().parent;STATIC=HERE.parent
sys.path.insert(0,str(STATIC));import current_listen_static as s
out=[];all_count=0
for region in s.MAP['regions']:
    code=s.DUMP[region['off']:region['off']+region['size']]
    pos=0
    while (p:=code.find(b'\xe8',pos))>=0:
        pos=p+1
        if p+5>len(code):break
        va=region['va']+p
        if va+5+struct.unpack_from('<i',code,p+1)[0]!=0x22afa20:continue
        all_count+=1;window=code[max(0,p-36):p]
        match=[v for v in (33,50) if b'\xba'+struct.pack('<I',v) in window]
        if match:
            capture=io.StringIO()
            with contextlib.redirect_stdout(capture):s.dis(va-36,100)
            out.append({'call':hex(va),'candidate_positions':match,'disassembly':capture.getvalue()})
dest=STATIC/'careers/role_fashion_special_xrefs.json'
dest.write_text(json.dumps({'all_direct_calls':all_count,'hits':out},indent=2),encoding='utf-8')
print(json.dumps({'all_direct_calls':all_count,'hits':out},indent=2))
