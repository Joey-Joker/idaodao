"""Read-only dye protocol/cost evidence from the retained client capture."""
from pathlib import Path
import contextlib,hashlib,json,re,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import current_listen_static as m

def main():
    ranges=[(0x3af7660,0x290),(0x392d660,0x4a7),(0x392dc50,0x310),
            (0x392ec20,0x480),(0x2a2c850,0x2d0),(0x26f1310,0x4f0)]
    with (HERE/'native_protocol.asm.txt').open('w',encoding='utf8')as f:
        with contextlib.redirect_stdout(f):
            for a,n in ranges:m.dis(a,n)
    terms=(b'm_pFashionDyeCfgTable',b'FashionDyeCfgTable',b'iHueConsumeCount',b'iSatConsumeCount',b'DyeingFreelyAreaTable',b'DyeingFreelyPrefabTable')
    targets={};raw=m.EXE_PATH.read_bytes()
    for term in terms:
        for match in re.finditer(re.escape(term)+b'\0',raw):
            try:targets[m.IB+m.PE.get_rva_from_offset(match.start())]=term.decode()
            except Exception:continue
    refs=[]
    for region in m.MAP['regions']:
        code=m.DUMP[region['off']:region['off']+region['size']]
        for h in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d](....)',code,re.S):
            va=region['va']+h.start();target=va+7+struct.unpack('<i',h[1])[0]
            if target in targets:refs.append((va,targets[target]))
    with (HERE/'resource_refs.asm.txt').open('w',encoding='utf8')as f:
        with contextlib.redirect_stdout(f):
            for va,term in refs:print(term);m.dis(va-60,140)
    print(json.dumps(dict(exe_sha256=hashlib.sha256(raw).hexdigest(),capture_sha256=hashlib.sha256(m.DUMP).hexdigest(),refs=[(hex(a),s)for a,s in refs])))

if __name__=='__main__':main()
