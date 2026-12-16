from pathlib import Path
import sys,re,json,struct
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m
raw=m.EXE_PATH.read_bytes();strings={}
for hit in re.finditer(rb'[A-Za-z_][A-Za-z_0-9\\/.:-]{2,180}\x00',raw):
    s=hit[0][:-1].decode('ascii')
    if not re.search(r'(?:Store|STORE|store|Mall|MALL|mall)',s):continue
    if any(x in s.lower() for x in ('small','restore','tcmalloc','shipstore','storage','storestate')):continue
    try:va=m.IB+m.PE.get_rva_from_offset(hit.start())
    except Exception:continue
    strings[va]=s
out=Path(__file__).with_name('store_ui_strings.json');out.write_text(json.dumps({hex(k):v for k,v in strings.items()},indent=2),encoding='utf-8')
print('STRINGS',len(strings))
for va,s in strings.items():
    if any(k in s.lower() for k in ('open','show','wnd','store.xml','store.lua','storepanel','storecfg','storeconfig','storedata','loadstore','storemodule','storemanager','commodity')):print(hex(va),s)
targets={va:s for va,s in strings.items() if any(k in s.lower() for k in ('openstore','showstore','store.xml','store.lua','storepanel','storecfg','storeconfig','storedata','loadstore','storemodule','storemanager','quickopenmall','openshoppingmall','quick_open_mall','data.table.store.'))}
for region in m.MAP['regions']:
    data=m.DUMP[region['off']:region['off']+region['size']]
    for h in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d](....)',data,re.S):
        va=region['va']+h.start();target=va+7+struct.unpack('<i',h[1])[0]
        if target in targets:
            print('REF',hex(va),targets[target]);m.dis(va-30,90)
