from pathlib import Path
import json,re,struct,sys,contextlib,bisect
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
TERMS=[b'UpdatePlayerData',b'gongli',b'zhanli',b'GetHeroProperty',b'PlayerInformationPanel',b'UpdatePropertyData',b'PlayerInfoSetData']
raw=n.EXE_PATH.read_bytes();targets={}
for term in TERMS:
    start=0
    while (off:=raw.find(term+b'\0',start))>=0:
        start=off+1
        if off and raw[off-1]!=0:continue
        try:va=n.IB+n.PE.get_rva_from_offset(off)
        except Exception:continue
        targets[va]=term.decode()
n.PE.parse_data_directories(directories=[3])
funcs=sorted((n.IB+x.struct.BeginAddress,n.IB+x.struct.EndAddress) for x in n.PE.DIRECTORY_ENTRY_EXCEPTION)
starts=[a for a,b in funcs];rows=[]
for region in n.MAP['regions']:
    code=n.DUMP[region['off']:region['off']+region['size']]
    for m in re.finditer(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
        off=m.start()
        if off+7>len(code):continue
        va=region['va']+off;target=va+7+struct.unpack_from('<i',code,off+3)[0]
        if target not in targets:continue
        i=bisect.bisect_right(starts,va)-1
        rows.append({'address':hex(va),'name':targets[target],'function':[hex(x) for x in funcs[i]] if i>=0 and va<funcs[i][1] else None})
(HERE/'top_panel_native_refs.json').write_text(json.dumps({'strings':{hex(k):v for k,v in targets.items()},'refs':rows},indent=2),encoding='utf-8')
with (HERE/'top_panel_native_refs.txt').open('w',encoding='utf-8') as fp,contextlib.redirect_stdout(fp):
    seen=set()
    for r in rows:
        print(r)
        if r['function']:
            a,b=map(lambda x:int(x,16),r['function'])
            if a in seen:continue
            seen.add(a)
            if b-a<0x6000:n.dis(a,b-a)
            else:n.dis(int(r['address'],16)-0x40,0x120)
print(json.dumps(rows,indent=2))
