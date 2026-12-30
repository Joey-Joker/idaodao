"""Saved native references to original regular-area filenames."""
from pathlib import Path
import contextlib,io,json,re,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native
def main():
    data=native.EXE_PATH.read_bytes();targets={}
    for term in (b'HDRegularArea.xml',b'RegularArea.xml'):
        start=0
        while (at:=data.find(term+b'\0',start))>=0:
            start=at+len(term);targets[native.IB+native.PE.get_rva_from_offset(at)]=term.decode()
    refs=[];text=io.StringIO()
    for region in native.MAP['regions']:
        code=native.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
            va=region['va']+m.start();target=va+7+struct.unpack_from('<i',code,m.start()+3)[0]
            if target in targets:
                refs.append({'at':hex(va),'name':targets[target],'string':hex(target)})
                with contextlib.redirect_stdout(text):native.dis(va,0x150)
    (HERE/'fishing_region_loader_refs.json').write_text(json.dumps(refs,indent=2),encoding='utf-8')
    (HERE/'fishing_region_loader_native.txt').write_text(text.getvalue(),encoding='utf-8')
    print(json.dumps(refs,indent=2))
if __name__=='__main__':main()
