from pathlib import Path
import contextlib,io,json,re,struct,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as s
def main():
    data=s.EXE_PATH.read_bytes();targets={}
    for name in ('m_enMapType','m_bIsOpen','m_enMapPlayType','m_dwMapId','m_strRootDir','m_strConfigSubDir','m_dwPrmtId','E_MAP_WILD','E_MAP_PLANE','E_MAP_HIDE'):
        term=name.encode()+b'\0';pos=0
        while (hit:=data.find(term,pos))>=0:
            targets[s.IB+s.PE.get_rva_from_offset(hit)]=name;pos=hit+len(term)
    refs=[]
    for region in s.MAP['regions']:
        chunk=s.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',chunk):
            p=m.start();target=region['va']+p+7+struct.unpack_from('<i',chunk,p+3)[0]
            if target not in targets:continue
            va=region['va']+p;o=io.StringIO()
            with contextlib.redirect_stdout(o):s.dis(va,0xd0)
            refs.append({'address':hex(va),'field':targets[target],'disassembly':o.getvalue()})
    for name,va,size in [('MapConfigTypeOffset68',0x4b3e26c,0x50),('MapConfigOpenOffset64',0x4b3dfa6,0x38),('MapConfigPlayTypeOffset58',0x4b3dcc6,0x40)]:
        o=io.StringIO()
        with contextlib.redirect_stdout(o):s.dis(va,size)
        refs.append({'address':hex(va),'field':name,'disassembly':o.getvalue()})
    (HERE/'mapconfig_field_evidence.json').write_text(json.dumps(refs,indent=2),encoding='utf-8')
    print('\n'.join(r['address']+' '+r['field'] for r in refs))
if __name__=='__main__':main()
