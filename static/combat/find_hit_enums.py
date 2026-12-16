from pathlib import Path
import json,re,struct,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

def main():
    raw=n.EXE_PATH.read_bytes();targets={};out=[]
    for term in (b'HT_DODGE\0',b'HT_IMMUE\0',b'HT_ABSORB\0',b'HT_OK\0',b'HIT_SURE\0',b'HIT_PCT\0',
                 b'EHitType\0',b'HitTypeTemplate\0',b'm_eHitType\0'):
        for match in re.finditer(re.escape(term),raw):
            offset=match.start();start=offset
            while start>0 and 32<=raw[start-1]<127:start-=1
            token=raw[start:offset+len(term)-1].decode('ascii')
            try:va=n.IB+n.PE.get_rva_from_offset(start)
            except Exception:continue
            targets[va]=token
            out.append(dict(token=token,va=hex(va),context=repr(raw[max(0,start-100):offset+len(term)+100])))
    refs=[]
    pattern=re.compile(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    for region in n.MAP['regions']:
        code=n.DUMP[region['off']:region['off']+region['size']]
        for match in pattern.finditer(code):
            at=match.start()
            if at+7>len(code):continue
            va=region['va']+at;target=va+7+struct.unpack_from('<i',code,at+3)[0]
            if target in targets:refs.append(dict(address=hex(va),string=targets[target],string_va=hex(target)))
    (HERE/'hit_enum_candidates.json').write_text(json.dumps(dict(strings=out,refs=refs),indent=2),encoding='utf-8')
    print(json.dumps(dict(strings=out,refs=refs),indent=2))
if __name__=='__main__':main()
