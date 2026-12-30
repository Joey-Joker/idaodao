"""Bounded static original atom->MatchRes cache->power callback proof."""
from pathlib import Path
import contextlib,hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path[:0]=[str(HERE.parent),str(CORE)]
import current_listen_static as n
from native_named_resources import ALIASES
ATOMS={'Custom0':(0x5ca9a0,0x6896b58,0x54c3078),'Jianyi':(0x5ca9d0,0x6896b60,0x54c33f4),
    'Rage':(0x5caa00,0x6896b68,0x54c33ec),'LI':(0x5caa40,0x6896b70,0x54c3404),
    'Place':(0x5caa60,0x6896b78,0x54c33fc),'Yin':(0x5caa90,0x6896b80,0x54a1dcc),
    'XiangQi':(0x5caac0,0x6896b88,0x54c33d8),'Custom1':(0x5caaf0,0x6896b90,0x54c33d0),
    'JI':(0x5cab20,0x6896b98,0x54c33e8),'Yang':(0x5cab50,0x6896ba0,0x54c33e0)}

def build():
    atoms={}
    for name,(init,atom,text)in ATOMS.items():
        if n.rd(text,len(name)+1)!=name.encode()+b'\0':raise ValueError('Exact native resource literal changed')
        stores=[];strings=[]
        for i in n.MD.disasm(n.rd(init,0x35),init):
            for op in i.operands:
                if op.type==3 and i.reg_name(op.mem.base)=='rip':
                    target=i.address+i.size+op.mem.disp
                    if i.mnemonic=='mov'and target==atom:stores.append(hex(i.address))
                    if i.mnemonic=='lea'and target==text:strings.append(hex(i.address))
        if len(stores)!=1 or len(strings)!=1:raise ValueError('Original atom initializer not exact')
        atoms[name]=dict(initializer=hex(init),atom=hex(atom),text=hex(text),initializer_string_instruction=strings[0],
            initializer_store_instruction=stores[0],power_index=ALIASES[name],
            match_res_branch='0x1b1f2a9'if ALIASES[name]==9 else'0x1b1f29b')
    spans=[(0x5ca9a0,0x1e0),(0x1b1f1af,0xa8),(0x1b1f29b,0x2a),
        (0x1d06410,0x35),(0x1d06494,0x35),(0x1d816c0,0x28),(0x1d816f0,0x28)]
    doc=dict(schema='original-named-resource-native-power-wire-v1',read_only=True,
        saved_text_sha256=hashlib.sha256(n.DUMP).hexdigest(),atoms=atoms,
        powers={'9':dict(registry='0x1d06410',vtable='0x54eb358',callback='0x1d816c0',current_offset='0x144',maximum_offset='0x154'),
                '10':dict(registry='0x1d06494',vtable='0x54eb320',callback='0x1d816f0',current_offset='0x148',maximum_offset='0x158')},
        xor='0xa59cf5b6',max_negative_semantics='Original callbacks preserve existing max when incoming max<0.',
        guards=[dict(va=hex(a),size=size,bytes=n.rd(a,size).hex(),sha256=hashlib.sha256(n.rd(a,size)).hexdigest())for a,size in spans],
        boundaries=['Aliases share one native slot; they are not independent virtual pools.',
            'Original maxima/current input come from owned native/committed role pair, not invented100 or0.',
            'Mapping proves neither original cost Add sign nor positive resource gain producer.'])
    for index,row in doc['powers'].items():
        if struct.unpack('<Q',n.rd(int(row['vtable'],16)+16,8))[0]!=int(row['callback'],16):raise ValueError('Original callback pointer mismatch')
    (HERE/'named_resource_wire_evidence.json').write_text(json.dumps(doc,indent=2),encoding='utf8')
    with(HERE/'named_resource_wire_native.txt').open('w',encoding='utf8')as out,contextlib.redirect_stdout(out):
        for a,size in spans:n.dis(a,size)
    return doc
if __name__=='__main__':build();print('Exact original10 aliases -> native9/10 proof saved; no live operations')
