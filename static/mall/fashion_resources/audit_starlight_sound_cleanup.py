from pathlib import Path
import hashlib,json,re,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import current_listen_static as s

def strings(terms):
    raw=s.EXE_PATH.read_bytes();result=[]
    for term in terms:
        pos=0
        while(pos:=raw.find(term.encode(),pos))>=0:
            a=raw.rfind(b'\0',max(0,pos-240),pos)
            a=a+1 if a>=0 else max(0,pos-60)
            z=raw.find(b'\0',pos,min(len(raw),pos+300))
            if z<0:z=min(len(raw),pos+100)
            result.append(dict(term=term,va=hex(s.IB+s.PE.get_rva_from_offset(a)),text=raw[a:z].decode('ascii','replace')))
            pos+=len(term)
    return result

def vtables(string_va):
    raw=s.EXE_PATH.read_bytes();td=string_va-16-s.IB;needle=struct.pack('<I',td);off=0;result=[]
    while(off:=raw.find(needle,off))>=0:
        at=off-12;off+=1
        if at<0:continue
        col=raw[at:at+24]
        if len(col)!=24:continue
        sig,objoff,ctor,typ,ch,self_rva=struct.unpack('<6I',col)
        try:va=s.IB+s.PE.get_rva_from_offset(at)
        except Exception:continue
        if sig!=1 or typ!=td or self_rva+s.IB!=va:continue
        p=0
        while(p:=raw.find(struct.pack('<Q',va),p))>=0:
            ptr=s.IB+s.PE.get_rva_from_offset(p);p+=1;functions=[]
            for ix in range(40):
                b=s.rd(ptr+8+ix*8,8)
                if len(b)!=8:break
                fn=struct.unpack('<Q',b)[0]
                if not 0x401000<=fn<0x4eb0000:break
                functions.append(hex(fn))
            if functions:result.append(dict(col_va=hex(va),col_hex=col.hex(),vtable_va=hex(ptr+8),functions=functions))
    return result

def xrefs(targets):
    result=[]
    for reg in s.MAP['regions']:
        code=s.DUMP[reg['off']:reg['off']+reg['size']]
        for m in re.finditer(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
            at=m.start()
            if at+7>len(code):continue
            va=reg['va']+at;target=va+7+struct.unpack_from('<i',code,at+3)[0]
            if target in targets:result.append(dict(va=hex(va),target=hex(target),hex=code[at:at+7].hex()))
    return result

def callers(target):
    result=[]
    for reg in s.MAP['regions']:
        code=s.DUMP[reg['off']:reg['off']+reg['size']];off=0
        while(off:=code.find(b'\xe8',off))>=0:
            at=off;off+=1
            if at+5<=len(code)and reg['va']+at+5+struct.unpack_from('<i',code,at+1)[0]==target:result.append(hex(reg['va']+at))
    return result

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='vt':
        print(json.dumps({hex(va):vtables(va)for va in(0x64e9320,0x64e93b0,0x6534848,0x6534970)},indent=2))
    elif len(sys.argv)>1 and sys.argv[1]=='refs':print(json.dumps(xrefs({0x53fa2b0,0x5593c00,0x5593c60,0x56d0020}),indent=2))
    elif len(sys.argv)>2 and sys.argv[1]=='calls':print(json.dumps(callers(int(sys.argv[2],0))))
    else:print(json.dumps(strings(('SoundMood','SoundBehavior','StopSound')),indent=2))
