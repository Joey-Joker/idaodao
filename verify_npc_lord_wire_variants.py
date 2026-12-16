"""Eight requested fixed-fixture name/HP cases in offline retained-code interpretation."""
from pathlib import Path
import hashlib,json,struct
from interpret_npc_spawn_codec import Machine
from npc_protocol import NpcSpawn,build_npc_spawn
HERE=Path(__file__).resolve().parent;OUT=HERE/'static/mall/fashion_resources'
def main():
    fixture=(HERE/'static/npc/spawn_native_fixture.bin').read_bytes();sentinel=0x200000000012345;cases=[];instructions={}
    for name in('','panda','熊猫','夺笋熊猫'):
        for hp in(None,(1000,1000)):
            image=bytearray(fixture);encoded_name=name.encode('utf8')+b'\0';image[0x13a:0x15a]=encoded_name.ljust(32,b'\0')
            if hp:struct.pack_into('<IBii',image,0x5039,1,1,*hp)
            original=Machine(image);wire=original.run();instructions.update(original.instructions)
            expected=build_npc_spawn(NpcSpawn(actor=0x2000000001234,template_id=7788,x=-112,y=345,z=678,layer=2,name=name,direction=1.25,level=15,state=0,instance_id=71,hp=hp))[12:]
            if wire!=expected:raise ValueError('Original interpreted case differs from existing Python builder '+repr((name,hp)))
            delta=len(encoded_name)-7+(8 if hp else 0);cursor=0xd5+delta;owner_cursor=0xb7+delta
            if wire[cursor:cursor+8]!=bytes(8)or wire[owner_cursor:owner_cursor+16]!=bytes(16)or image[0x50e4:0x50f4]!=bytes(16):raise ValueError('Original optional owner/lord zero contract differs')
            struct.pack_into('<Q',image,0x53d6,sentinel);variant=Machine(image);changed=variant.run();instructions.update(variant.instructions)
            lord=[x for x in variant.trace if x['call']=='0x3aee785']
            patched=bytearray(wire);struct.pack_into('>Q',patched,cursor,sentinel)
            if len(lord)!=1 or lord[0]['cursor']!=cursor or changed!=patched:raise ValueError('Exact single lord delta/shift contract differs')
            cases.append(dict(name=name,name_bytes_with_nul=len(encoded_name),hp=hp,delta=delta,length=len(wire),fixture_builder_exact=True,lord_wire_offset=cursor,lord_native_offset=0x53d6,owner_wire_offset=owner_cursor,owner_zero_unchanged=True,lord_value=hex(sentinel),changed_offsets=[i for i,(a,b)in enumerate(zip(wire,changed))if a!=b],base_sha256=hashlib.sha256(wire).hexdigest(),variant_sha256=hashlib.sha256(changed).hexdigest(),encoder_steps=original.steps))
    record=dict(schema='offline-original-lord-wire-variants-v1',native_execution=False,process_access=False,scope='Original1349B fixture ordinary union0 and default-empty optional fields, changing only name,optional single HP pair,lord u64',cases=cases,lord_wire_formula='0xD5 + (UTF8NameBytesIncludingNUL - 7) + (singleHPpair ? 8 : 0)',owner_wire_formula='0xB7 + same delta;16B originally zero',sources={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in(Path(__file__),HERE/'interpret_npc_spawn_codec.py',HERE/'npc_protocol.py',HERE/'static/npc/spawn_native_fixture.bin',HERE/'static/npc/spawn_encoded_fixture.bin',OUT/'npc_lord_wire_interpreted_20261112.json')},executed_code=[dict(va=hex(va),raw_hex=i.bytes.hex())for va,i in instructions.items()])
    path=OUT/'npc_lord_wire_variants_20261112.json'
    with path.open('x',encoding='utf8')as f:json.dump(record,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(path),cases=len(cases),all_exact=True,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),offsets=[c['lord_wire_offset']for c in cases])))
if __name__=='__main__':main()
