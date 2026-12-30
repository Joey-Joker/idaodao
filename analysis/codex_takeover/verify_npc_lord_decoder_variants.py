"""Original decoder in the same bounded offline interpreter; no native calls."""
from pathlib import Path
import hashlib,json,struct
from interpret_npc_spawn_codec import Machine
from npc_protocol import NpcSpawn,build_npc_spawn
HERE=Path(__file__).resolve().parent;OUT=HERE/'static/mall/fashion_resources'
def main():
    fixture=(HERE/'static/npc/spawn_native_fixture.bin').read_bytes();sentinel=0x200000000012345;cases=[];instructions={}
    sources=[Path(__file__),HERE/'interpret_npc_spawn_codec.py',HERE/'npc_protocol.py',HERE/'static/npc/spawn_native_fixture.bin',OUT/'npc_lord_wire_variants_20261112.json'];before={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in sources}
    for name in('','panda','熊猫','夺笋熊猫'):
        for hp in(None,(1000,1000)):
            raw_name=name.encode('utf8')+b'\0';expected=bytearray(fixture);expected[0x13a:0x15a]=raw_name.ljust(32,b'\0')
            if hp:struct.pack_into('<IBii',expected,0x5039,1,1,*hp)
            base=build_npc_spawn(NpcSpawn(actor=0x2000000001234,template_id=7788,x=-112,y=345,z=678,layer=2,name=name,direction=1.25,level=15,state=0,instance_id=71,hp=hp))[12:]
            offset=0xd5+len(raw_name)-7+(8 if hp else 0)
            for lord in(0,sentinel):
                wire=bytearray(base);struct.pack_into('>Q',wire,offset,lord);struct.pack_into('<Q',expected,0x53d6,lord)
                machine=Machine(bytes(len(expected)));machine.pc=0x3aee950;machine.regions[0x200000000][:len(wire)]=wire;machine.write(0x300000010,8,len(wire));machine.run();instructions.update(machine.instructions)
                decoded=machine.readbytes(0x100000000,len(expected))
                if decoded!=expected or machine.read(0x300000008,8)!=len(wire)or machine.getreg('eax')!=0:raise ValueError('Whole native image/cursor decode mismatch '+repr((name,hp,lord)))
                cases.append(dict(name=name,hp=hp,lord=hex(lord),wire_offset=offset,wire_length=len(wire),decoder_steps=machine.steps,full_native_image_exact=True,native_owner_16B_zero=decoded[0x50e4:0x50f4]==bytes(16),decoded_sha256=hashlib.sha256(decoded).hexdigest()))
    if before!={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in sources}:raise ValueError('Offline decoder audit sources changed')
    record=dict(schema='offline-original-lord-decoder-variants-v1',native_execution=False,process_access=False,scope='Same fixed default-empty58D fixture;8 name/HP cases times zero/nonzero lord',cases=cases,sources=before,executed_code=[dict(va=hex(va),raw_hex=i.bytes.hex())for va,i in instructions.items()])
    path=OUT/'npc_lord_decoder_variants_20261112.json'
    with path.open('x',encoding='utf8')as f:json.dump(record,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(path),cases=len(cases),all_whole_images_exact=True,sha256=hashlib.sha256(path.read_bytes()).hexdigest())))
if __name__=='__main__':main()
