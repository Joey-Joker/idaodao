"""Parse original GFx/SWF DoABC structures and retain exact AS3 method byte ranges."""
from pathlib import Path
import struct,json,sys
class Reader:
 def __init__(self,b):self.b=b;self.p=0
 def u8(self):v=self.b[self.p];self.p+=1;return v
 def u16(self):v=struct.unpack_from('<H',self.b,self.p)[0];self.p+=2;return v
 def u30(self):
  v=0
  for i in range(5):
   b=self.u8();v|=(b&127)<<(7*i)
   if not b&128:return v
  return v
 def raw(self,n):v=self.b[self.p:self.p+n];self.p+=n;return v
 def array(self):return [self.u30() for _ in range(self.u30())]
def abc(data):
 r=Reader(data);minor,major=r.u16(),r.u16()
 ints=[0]+[r.u30() for _ in range(max(0,r.u30()-1))]
 uints=[0]+[r.u30() for _ in range(max(0,r.u30()-1))]
 doubles=[0]+[struct.unpack('<d',r.raw(8))[0] for _ in range(max(0,r.u30()-1))]
 strings=['']+[r.raw(r.u30()).decode('utf8','replace') for _ in range(max(0,r.u30()-1))]
 ns=[None]+[(r.u8(),r.u30()) for _ in range(max(0,r.u30()-1))]
 nssets=[[]]+[r.array() for _ in range(max(0,r.u30()-1))]
 multi=[None]
 for _ in range(max(0,r.u30()-1)):
  k=r.u8()
  if k in (7,13):v=(r.u30(),r.u30())
  elif k in (15,16):v=(r.u30(),)
  elif k in (17,18):v=()
  elif k in (9,14):v=(r.u30(),r.u30())
  elif k in (27,28):v=(r.u30(),)
  elif k==29:v=(r.u30(),r.array())
  else:raise ValueError(('multiname',k,r.p))
  multi.append((k,v))
 def mn(i):
  if not i:return '*'
  k,v=multi[i]
  if k in (7,13):return (strings[ns[v[0]][1]]+'::' if v[0] else '')+strings[v[1]]
  if k in (9,14,15,16):return strings[v[0]]
  if k in (17,18,27,28):return '<runtime>'
  if k==29:return mn(v[0])+'<'+','.join(mn(x) for x in v[1])+'>'
 methods=[]
 for _ in range(r.u30()):
  n=r.u30();ret=r.u30();params=[r.u30() for _ in range(n)];name=r.u30();flags=r.u8()
  if flags&8:
   for _ in range(r.u30()):r.u30();r.u8()
  if flags&128:
   for _ in range(n):r.u30()
  methods.append({'name':strings[name],'return':mn(ret),'params':[mn(x) for x in params],'flags':flags,'traits':[]})
 for _ in range(r.u30()):
  r.u30();n=r.u30();r.raw(0)
  for _ in range(n*2):r.u30()
 def traits(owner):
  for _ in range(r.u30()):
   name=mn(r.u30());kind=r.u8();k=kind&15
   if k in (0,6):
    r.u30();r.u30();v=r.u30()
    if v:r.u8()
   elif k in (1,2,3):r.u30();mid=r.u30();methods[mid]['traits'].append(owner+'/'+name)
   elif k==4:r.u30();r.u30()
   elif k==5:r.u30();mid=r.u30();methods[mid]['traits'].append(owner+'/'+name)
   else:raise ValueError(('trait',kind,r.p))
   if kind&64:r.array()
 nclass=r.u30();classes=[]
 for _ in range(nclass):
  name=mn(r.u30());classes.append(name);r.u30();flags=r.u8()
  if flags&8:r.u30()
  r.array();mid=r.u30();methods[mid]['traits'].append(name+'/$init');traits(name)
 for name in classes:mid=r.u30();methods[mid]['traits'].append(name+'/$cinit');traits(name+' static')
 for i in range(r.u30()):mid=r.u30();methods[mid]['traits'].append('script'+str(i)+'/$init');traits('script'+str(i))
 bodies=[]
 for _ in range(r.u30()):
  mid=r.u30();maxstack=r.u30();locals_=r.u30();scope0=r.u30();scope1=r.u30();n=r.u30();off=r.p;code=r.raw(n)
  for _ in range(r.u30()):
   for _ in range(5):r.u30()
  traits('body'+str(mid));bodies.append({'method':mid,'offset':off,'length':n,'maxstack':maxstack,'locals':locals_,'code':code.hex()})
 assert r.p==len(data),(r.p,len(data))
 return {'minor':minor,'major':major,'strings':strings,'multinames':[mn(i) for i in range(len(multi))],'methods':methods,'bodies':bodies,'ints':ints,'uints':uints,'doubles':doubles}
def extract(path):
 b=Path(path).read_bytes();n=b[8]>>3;pos=8+(5+4*n+7)//8+4;out=[]
 while pos+2<=len(b):
  tag=struct.unpack_from('<H',b,pos)[0];pos+=2;code=tag>>6;size=tag&63
  if size==63:size=struct.unpack_from('<I',b,pos)[0];pos+=4
  start=pos;pos+=size
  if code==82:
   z=b.index(0,start+4);data=b[z+1:pos];out.append({'tag_offset':start,'abc_offset':z+1,'abc':abc(data)})
  elif code==72:out.append({'tag_offset':start,'abc_offset':start,'abc':abc(b[start:pos])})
  if code==0:break
 Path(path).with_suffix('.abc.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
 print(Path(path).name,'ABC blocks',len(out),'methods',sum(len(x['abc']['methods']) for x in out))
if __name__=='__main__':
 for p in sys.argv[1:]:extract(p)
