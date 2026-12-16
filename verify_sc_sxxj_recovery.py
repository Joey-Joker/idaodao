"""Reproduce the exact original layout extraction from retained native entry; no runtime use."""
from pathlib import Path
import hashlib,json,struct,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];OUT=HERE/'static/mall/fashion_resources'
def main():
    cap=json.loads((OUT/'73160853deca42f893023adfb675f924_pendant_sidecar_vfs.json').read_bytes())
    hits=[(mount,lookup)for iface in cap['conditions']['interfaces']for mount in iface['mounts']for lookup in mount['lookups']if lookup['entry']]
    if len(hits)!=1:raise ValueError('Exactly one proved layout entry required')
    mount,lookup=hits[0];entry=bytes.fromhex(lookup['entry']['raw_hex'])
    identifier,logical,compressed_size,flags=struct.unpack_from('<4I',entry);offset=struct.unpack_from('<Q',entry,16)[0]
    source=ROOT/'data_bas_0.vfs'
    with source.open('rb')as f:
        header=f.read(80)
        if header!=bytes.fromhex(mount['container_raw'])[0x58:0x58+80]:raise ValueError('Exact native container/file header differs')
        if not 0<offset<source.stat().st_size-16-compressed_size:raise ValueError('Exact native payload range outside VFS')
        f.seek(offset);block=f.read(16);magic,units,next_low,next_high=struct.unpack('<4I',block)
        unit_size=struct.unpack_from('<I',header,8)[0]
        if magic!=0x61746164 or next_low or next_high or units*unit_size-16<compressed_size:raise ValueError('Original single data allocation block mismatch')
        compressed=f.read(compressed_size)
    decoder=zlib.decompressobj();payload=decoder.decompress(compressed,logical+1)
    if len(payload)!=logical or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:raise ValueError('Complete exact zlib stream/length required')
    if compressed!=(OUT/'sc_sxxj_original_compressed_20261112.bin').read_bytes()or payload!=(OUT/'sc_sxxj_original_20261112.xml').read_bytes():raise ValueError('Retained original payload bytes differ')
    if not payload.startswith(b'<NewObj ObjName="data.layout.skill.sc_sxxj"'):raise ValueError('Original root object identity differs')
    print(json.dumps(dict(verified=True,entry_id=identifier,offset=hex(offset),flags=hex(flags),logical=logical,compressed=compressed_size,sha256=hashlib.sha256(payload).hexdigest())))
if __name__=='__main__':main()
