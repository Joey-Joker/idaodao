from pathlib import Path
import json,re,struct,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
def main():
    raw=n.EXE_PATH.read_bytes();rows=[];targets={}
    for match in re.finditer(rb'(?:^|\x00)([A-Za-z_][A-Za-z0-9_]{3,100})\x00',raw):
        token=match[1].decode()
        if 'Damage' not in token or not any(part in token for part in ('Skill','Life','Calc','Get','Hurt','Apply','Add','Do')):continue
        va=n.IB+n.PE.get_rva_from_offset(match.start(1));rows.append(dict(token=token,va=hex(va)));targets[va]=token
    refs=[];pattern=re.compile(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    for region in n.MAP['regions']:
        code=n.DUMP[region['off']:region['off']+region['size']]
        for match in pattern.finditer(code):
            at=match.start()
            if at+7>len(code):continue
            va=region['va']+at;target=va+7+struct.unpack_from('<i',code,at+3)[0]
            if target in targets:refs.append(dict(va=hex(va),token=targets[target]))
    (HERE/'damage_function_candidates.json').write_text(json.dumps(dict(strings=rows,refs=refs),indent=2),encoding='utf-8')
    print('strings',len(rows),'refs',len(refs));print(json.dumps(refs,indent=2))
if __name__=='__main__':main()
