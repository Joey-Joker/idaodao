"""Bounded shipped-artifact string/XML evidence; no runtime or state changes."""
from pathlib import Path
import hashlib,json,mmap,re,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native

def main():
    data=native.EXE_PATH.read_bytes();names=[]
    for m in re.finditer(rb'[A-Za-z_][A-Za-z_0-9.:/]{3,}',data):
        text=m.group().decode('ascii')
        if any(t in text.lower() for t in ('vitality','huoli','huo_li')):
            names.append({'name':text,'offset':m.start(),'va':hex(native.IB+native.PE.get_rva_from_offset(m.start()))})
    source=Path('D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin');hits=[]
    with source.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        for term in (b'VitalityRestoreCfg',b'iVitalityMaxValue',b'vitality_max',b'iHuolizhiTop',b'iHuoliIncRel',b'iHuoliUplimitAddon',b'iHuoliRestoreSpeedAddon'):
            start=0;count=0
            while count<12:
                at=mm.find(term,start)
                if at<0:break
                lo=max(0,at-512);hi=min(len(mm),at+1024)
                hits.append({'term':term.decode(),'offset':at,'window_offset':lo,'window':mm[lo:hi].decode('utf-8','replace')})
                count+=1;start=at+len(term)
    report={'native_strings':names,'source':str(source),'bounded_xml_hits':hits}
    (HERE/'vitality_source_scan.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Native string matches:',len(names))
    print('\n'.join(x['va']+' '+x['name'] for x in names))
    print('Bounded XML windows:',len(hits))
    for h in hits:
        print(h['term'],h['offset'],h['window'][:300].replace('\n',' ').replace('\r',' '))

if __name__=='__main__':main()
