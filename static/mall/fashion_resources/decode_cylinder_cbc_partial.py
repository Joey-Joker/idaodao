from pathlib import Path
from Crypto.Cipher import AES
import hashlib,json,struct
HERE=Path(__file__).resolve().parent

def main():
    source=json.loads((HERE/'cylinder_behavior_original_carriers_20261112.json').read_text())
    # Original6DE001..6DE019: four mov dword ptr stack, immediate instructions.
    key=struct.pack('<4I',0xf12512ff,0x3692f177,0x72af66f2,0xbf55f3ab)
    records=[]
    for item in source['records']:
        if not item['file'].endswith('.bin'):continue
        raw=(HERE/item['file']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=item['sha256']:raise ValueError('Original serialized bytes changed')
        skip=raw[0]+1;body=raw[skip:]
        if len(body)%16:raise ValueError('Original ciphertext block length')
        partial=AES.new(key,AES.MODE_CBC,iv=bytes(16)).decrypt(body)
        out=HERE/(item['file'].replace('.original.bin','.cbc_partial.bin'))
        with out.open('xb')as f:f.write(partial)
        wanted=(20200709,20200714,20200717,20200718,20162021,20182871,20200861,20200915)if'SkillBehavior'in item['object']else(400624,)
        hits=[]
        for bid in wanted:
            offset=0;marker=struct.pack('<I',bid)
            while(offset:=partial.find(marker,offset))>=0:
                hits.append(dict(id=bid,offset=offset,context_hex=partial[max(0,offset-24):offset+40].hex()))
                offset+=4
        records.append(dict(source=item['file'],class_prefix_bytes=skip,file=out.name,bytes=len(partial),sha256=hashlib.sha256(partial).hexdigest(),head_400_hex=partial[:400].hex(),fixed_id_occurrences=hits,boundary='Mathematical CBC partial recovery with zero IV: first block is not recovered. If original input prefixes signature blocks, signature and first actual cipher plaintext block are not recovered. No row boundaries or authenticity inferred here.'))
    out=HERE/'cylinder_cbc_partial_probe_20261112.json'
    with out.open('x',encoding='utf8')as f:json.dump(dict(key_source='Original6DE001..6DE019 immediate constants',key_hex=key.hex(),records=records),f,ensure_ascii=False,indent=2)
    print(json.dumps([dict(file=r['file'],ids=[(x['id'],x['offset'])for x in r['fixed_id_occurrences']],tail_hex=(HERE/r['file']).read_bytes()[-32:].hex())for r in records],ensure_ascii=False,indent=2))

if __name__=='__main__':main()
