from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import current_listen_static as s

FUNCTIONS={'skill':(0x49f3280,0x49f47c0),'element':(0x49f4ce0,0x49f560e),'strike':(0x49f5620,0x49f6305),'case':(0x49f6310,0x49f6a22),'atom':(0x49f6a30,0x49ff2c2),'animation':(0x4a62aa0,0x4a64649),'effect':(0x4a55970,0x4a5c825),'sound':(0x4a544d0,0x4a55966)}

def schema(a,b):
    result=[];last_call=None;last_name=None
    for i in s.MD.disasm(s.rd(a,b-a),a):
        if i.mnemonic=='lea'and i.op_str.startswith('rdx,'):
            for o in i.operands:
                if o.type==s.X86_OP_MEM and o.mem.base==s.X86_REG_RIP:
                    va=i.address+i.size+o.mem.disp
                    raw=s.rd(va,180).split(b'\0',1)[0]
                    if raw and all(32<=x<127 for x in raw):last_name=(hex(i.address),raw.decode('ascii'))
        if i.mnemonic=='call':
            if i.op_str.startswith('0x')and i.op_str not in('0x714ea0','0x745510'):last_call=(hex(i.address),i.op_str)
            if i.op_str=='qword ptr [rax + 0x1b8]':
                result.append(dict(field=last_name[1],field_va=last_name[0],constructor=last_call[1],constructor_va=last_call[0],registration_va=hex(i.address)))
    return result

def main():
    rows={k:dict(va=hex(a),end=hex(b),sha256=hashlib.sha256(s.rd(a,b-a)).hexdigest(),fields=schema(a,b))for k,(a,b)in FUNCTIONS.items()}
    out=HERE/'cylinder_binary_reflection_schemas_20261112.json'
    with out.open('x',encoding='utf8')as f:json.dump(rows,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:[(x['field'],x['constructor'])for x in v['fields']]for k,v in rows.items()},ensure_ascii=False))

if __name__=='__main__':main()
