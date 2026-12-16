from pathlib import Path
import json,sys,struct
from inspect_gfx_abc import Reader
OP={2:'nop',3:'throw',4:'getsuper',5:'setsuper',6:'dxns',7:'dxnslate',8:'kill',9:'label',0x1c:'pushwith',0x1d:'popscope',0x1e:'nextname',0x1f:'hasnext',0x20:'pushnull',0x21:'pushundefined',0x23:'nextvalue',0x24:'pushbyte',0x25:'pushshort',0x26:'pushtrue',0x27:'pushfalse',0x28:'pushnan',0x29:'pop',0x2a:'dup',0x2b:'swap',0x2c:'pushstring',0x2d:'pushint',0x2e:'pushuint',0x2f:'pushdouble',0x30:'pushscope',0x31:'pushnamespace',0x32:'hasnext2',0x40:'newfunction',0x41:'call',0x42:'construct',0x43:'callmethod',0x44:'callstatic',0x45:'callsuper',0x46:'callproperty',0x47:'returnvoid',0x48:'returnvalue',0x49:'constructsuper',0x4a:'constructprop',0x4c:'callproplex',0x4e:'callsupervoid',0x4f:'callpropvoid',0x53:'applytype',0x55:'newobject',0x56:'newarray',0x57:'newactivation',0x58:'newclass',0x59:'getdescendants',0x5a:'newcatch',0x5d:'findpropstrict',0x5e:'findproperty',0x5f:'finddef',0x60:'getlex',0x61:'setproperty',0x62:'getlocal',0x63:'setlocal',0x64:'getglobalscope',0x65:'getscopeobject',0x66:'getproperty',0x67:'getouterscope',0x68:'initproperty',0x6a:'deleteproperty',0x6c:'getslot',0x6d:'setslot',0x6e:'getglobalslot',0x6f:'setglobalslot',0x70:'convert_s',0x73:'convert_i',0x74:'convert_u',0x75:'convert_d',0x76:'convert_b',0x77:'convert_o',0x78:'checkfilter',0x80:'coerce',0x82:'coerce_a',0x85:'coerce_s',0x86:'astype',0x87:'astypelate',0x88:'coerce_u',0x89:'coerce_o',0x90:'negate',0x91:'increment',0x92:'inclocal',0x93:'decrement',0x94:'declocal',0x95:'typeof',0x96:'not',0x97:'bitnot',0xa0:'add',0xa1:'subtract',0xa2:'multiply',0xa3:'divide',0xa4:'modulo',0xa5:'lshift',0xa6:'rshift',0xa7:'urshift',0xa8:'bitand',0xa9:'bitor',0xaa:'bitxor',0xab:'equals',0xac:'strictequals',0xad:'lessthan',0xae:'lessequals',0xaf:'greaterthan',0xb0:'greaterequals',0xb1:'instanceof',0xb2:'istype',0xb3:'istypelate',0xb4:'in',0xc0:'increment_i',0xc1:'decrement_i',0xc2:'inclocal_i',0xc3:'declocal_i',0xc4:'negate_i',0xc5:'add_i',0xc6:'subtract_i',0xc7:'multiply_i',0xd0:'getlocal0',0xd1:'getlocal1',0xd2:'getlocal2',0xd3:'getlocal3',0xd4:'setlocal0',0xd5:'setlocal1',0xd6:'setlocal2',0xd7:'setlocal3',0xef:'debug',0xf0:'debugline',0xf1:'debugfile',0xf2:'bkptline'}
for i,name in enumerate(['ifnlt','ifnle','ifngt','ifnge','jump','iftrue','iffalse','ifeq','ifne','iflt','ifle','ifgt','ifge','ifstricteq','ifstrictne'],0xc):OP[i]=name
MN={4,5,0x45,0x46,0x4a,0x4c,0x4e,0x4f,0x59,0x5d,0x5e,0x5f,0x60,0x61,0x66,0x68,0x6a,0x80,0x86,0xb2}
TWO={0x32,0x43,0x44,0x45,0x46,0x4a,0x4c,0x4e,0x4f}
ONE=MN|{6,8,0x25,0x2c,0x2d,0x2e,0x2f,0x31,0x40,0x41,0x42,0x49,0x53,0x55,0x56,0x58,0x5a,0x62,0x63,0x67,0x6c,0x6d,0x6e,0x6f,0x92,0x94,0xc2,0xc3,0xf0,0xf1,0xf2}
def dis(d,mid):
 body=next(x for x in d['bodies'] if x['method']==mid);r=Reader(bytes.fromhex(body['code']));lines=[]
 while r.p<len(r.b):
  p=r.p;op=r.u8();args=[];note=''
  if op in (0x24,0x65):args=[r.u8()]
  elif 0xc<=op<=0x1a:args=[int.from_bytes(r.raw(3),'little',signed=True)+r.p]
  elif op==0x1b:
   start=p;v=int.from_bytes(r.raw(3),'little',signed=True);n=r.u30();args=[start+v]+[start+int.from_bytes(r.raw(3),'little',signed=True) for _ in range(n+1)]
  elif op==0xef:args=[r.u8(),r.u30(),r.u8(),r.u30()]
  elif op in TWO:args=[r.u30(),r.u30()]
  elif op in ONE:args=[r.u30()]
  elif op not in OP:raise ValueError(('unknown opcode',hex(op),p,mid))
  if op in MN:note=d['multinames'][args[0]]
  elif op in (0x2c,0xf1):note=repr(d['strings'][args[0]])
  elif op in (0x2d,0x2e,0x2f):note=str(d[{0x2d:'ints',0x2e:'uints',0x2f:'doubles'}[op]][args[0]])
  elif op==0x40:note=str(d['methods'][args[0]])
  lines.append(f'{p:04x} {r.b[p:r.p].hex():18s} {OP.get(op,"lookupswitch"):18s} {str(args):18s} {note}')
 return '\n'.join(lines)
if __name__=='__main__':
 d=json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))[0]['abc']
 for mid in map(int,sys.argv[2:]):print('METHOD',mid,d['methods'][mid]);print(dis(d,mid))
