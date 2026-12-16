from pathlib import Path
import sys, re, json, struct
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as s

def strings():
    raw=s.EXE_PATH.read_bytes()
    found={}
    for m in re.finditer(rb'[\x20-\x7e]{5,160}\x00',raw):
        text=m.group()[:-1].decode()
        if re.search(r'can.?move|move.?forward|disable.?move|enable.?move|move.?speed|lock.?move|move.?lock|can.?walk|input.*move|move.*input',text,re.I):
            try: va=s.IB+s.PE.get_rva_from_offset(m.start())
            except: continue
            found[va]=text
    print(json.dumps(found,indent=2))
    pattern=re.compile(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    for region in s.MAP['regions']:
        code=s.DUMP[region['off']:region['off']+region['size']]
        for m in pattern.finditer(code):
            at=m.start()
            if at+7>len(code): continue
            va=region['va']+at
            target=va+7+struct.unpack_from('<i',code,at+3)[0]
            if target in found: print(hex(va),hex(target),found[target])

def callers(target):
    for region in s.MAP['regions']:
        code=s.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(rb'[\xe8\xe9]',code):
            at=m.start()
            if at+5>len(code): continue
            va=region['va']+at
            if va+5+struct.unpack_from('<i',code,at+1)[0]==target: print(hex(va))

def xrefs(target):
    for region in s.MAP['regions']:
        code=s.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
            at=m.start()
            if at+7>len(code): continue
            va=region['va']+at
            if va+7+struct.unpack_from('<i',code,at+3)[0]==target: print(hex(va),code[at:at+20].hex())

def vcalls(offset):
    pattern=rb'\xff[\x90-\x97]'+re.escape(struct.pack('<I',offset))
    for region in s.MAP['regions']:
        code=s.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(pattern,code): print(hex(region['va']+m.start()))

def fieldwrites(offset):
    pattern=rb'[\x88\x89\xc6\xc7][\x80-\xbf]'+re.escape(struct.pack('<I',offset))
    for region in s.MAP['regions']:
        code=s.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(pattern,code): print(hex(region['va']+m.start()),code[m.start():m.start()+12].hex())

def pointers(target):
    raw=s.EXE_PATH.read_bytes()
    for m in re.finditer(re.escape(struct.pack('<Q',target)),raw):
        try: va=s.IB+s.PE.get_rva_from_offset(m.start())
        except: continue
        print(hex(va))

def matchstrings(pattern):
    raw=s.EXE_PATH.read_bytes()
    for m in re.finditer(rb'[\x20-\x7e]{5,160}\x00',raw):
        text=m.group()[:-1].decode()
        if re.search(pattern,text,re.I):
            try: va=s.IB+s.PE.get_rva_from_offset(m.start())
            except: continue
            print(hex(va),text)

def vtables(type_name_va):
    raw=s.EXE_PATH.read_bytes()
    rva=type_name_va-16-s.IB
    for m in re.finditer(re.escape(struct.pack('<I',rva)),raw):
        off=m.start()-12
        if off<0: continue
        vals=struct.unpack_from('<6I',raw,off)
        try: va=s.IB+s.PE.get_rva_from_offset(off)
        except: continue
        if vals[0]!=1 or vals[5]!=va-s.IB: continue
        print('COL',hex(va),'objectoffset',hex(vals[1]))
        for p in re.finditer(re.escape(struct.pack('<Q',va)),raw):
            try: table=s.IB+s.PE.get_rva_from_offset(p.start())+8
            except: continue
            print('VTABLE',hex(table),'560',hex(struct.unpack('<Q',s.rd(table+0x560,8))[0]))

def func(target):
    directory=s.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    data=s.PE.get_data(directory.VirtualAddress,directory.Size)
    for begin,end,unwind in struct.iter_unpack('<III',data):
        if begin+s.IB<=target<end+s.IB:
            print(hex(begin+s.IB),hex(end+s.IB))
            s.dis(begin+s.IB,end-begin)
            return

if __name__=='__main__':
    if len(sys.argv)==1: strings()
    elif sys.argv[1]=='callers': callers(int(sys.argv[2],0))
    elif sys.argv[1]=='xrefs': xrefs(int(sys.argv[2],0))
    elif sys.argv[1]=='vcalls': vcalls(int(sys.argv[2],0))
    elif sys.argv[1]=='fieldwrites': fieldwrites(int(sys.argv[2],0))
    elif sys.argv[1]=='pointers': pointers(int(sys.argv[2],0))
    elif sys.argv[1]=='func': func(int(sys.argv[2],0))
    elif sys.argv[1]=='strings': matchstrings(sys.argv[2])
    elif sys.argv[1]=='vtables': vtables(int(sys.argv[2],0))
    elif sys.argv[1]=='type':
        table=int(sys.argv[2],0); col=struct.unpack('<Q',s.rd(table-8,8))[0]; vals=struct.unpack('<6I',s.rd(col,24)); print(hex(col),vals,'type',s.string(s.IB+vals[3]+16))
    elif sys.argv[1]=='qwords':
        va=int(sys.argv[2],0)
        for o in range(0,int(sys.argv[3],0),8): print(hex(va+o),hex(struct.unpack('<Q',s.rd(va+o,8))[0]))
    elif sys.argv[1]=='floats':
        va=int(sys.argv[2],0)
        for o in range(0,int(sys.argv[3],0),4): print(hex(va+o),hex(struct.unpack('<I',s.rd(va+o,4))[0]),struct.unpack('<f',s.rd(va+o,4))[0])
    elif sys.argv[1]=='disp':
        va=int(sys.argv[2],0); size=int(sys.argv[3],0); pattern=struct.pack('<I',int(sys.argv[4],0))
        for m in re.finditer(re.escape(pattern),s.rd(va,size)):
            print(hex(va+m.start()),s.rd(va+m.start()-4,16).hex())
    else: s.dis(int(sys.argv[1],0),int(sys.argv[2],0))
