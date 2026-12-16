"""Original FC/SFC filename catalog, exactly two established keys; owned RPM only."""
from pathlib import Path
import ctypes as c,hashlib,json,struct,sys,types
import read_entry_buff_conditions as owned
import offline_prototype as runtime
HERE=Path(__file__).resolve().parent;OUT=HERE/'static/mall/fashion_resources'
def capture(rd,base,proof,exe_hash,request):
    sys.path.insert(0,str(HERE/'static'));import current_listen_static as s
    readset={}
    def read(p,n):
        raw=rd(p,n)
        if(p,n)in readset and readset[p,n]!=raw:raise ValueError('Exact FC catalog changed')
        readset[p,n]=raw;return raw
    def q(p):return struct.unpack('<Q',read(p,8))[0]
    def u(p):return struct.unpack('<I',read(p,4))[0]
    a=lambda va:base+va-0x400000
    guards=[]
    for va,n in((0x72d210,0x1bd),(0x6f5f50,0x65),(0x6f65b0,0x1fe)):
        raw=read(a(va),n)
        if raw!=s.rd(va,n):raise ValueError('FC native code changed')
        guards.append(dict(va=hex(va),size=n,raw_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest()))
    manager=q(a(0x67ed230));head=read(manager,0x98);count=u(manager+0x18);items=u(manager+0x1c);buckets=q(manager+0x10)
    if not 0<count<=10000000:raise ValueError('Original FC bucket count bound')
    sentinel=q(buckets+8*count);rows=[]
    for name,key in(('data\\layout\\skill\\sc_sxxj.xml',0x0386c1982394948d),('Cache\\data\\layout\\skill\\sc_sxxj.bin',0xd10ce303978d13ff)):
        node=q(buckets+8*(key%count));chain=[];hit=None
        while node and node!=sentinel:
            if len(chain)>=256 or any(r['node']==hex(node)for r in chain):raise ValueError('Original FC exact chain bound')
            raw=read(node,24);k,value,nxt=struct.unpack('<QQQ',raw);chain.append(dict(node=hex(node),key=hex(k),value_raw=hex(value),raw_hex=raw.hex()))
            if k==key:hit=dict(node=hex(node),value_raw=hex(value),raw_hex=raw.hex());break
            node=nxt
        rows.append(dict(name=name,key=hex(key),bucket=key%count,chain=chain,entry=hit))
    for(p,n),raw in tuple(readset.items()):
        if rd(p,n)!=raw:raise ValueError('Original FC catalog changed at final check')
    return dict(conditions=dict(capture_complete=True,stable=True,manager=hex(manager),header_hex=head.hex(),count=count,items=items,buckets=hex(buckets),sentinel=hex(sentinel),rows=rows,guards=guards))
def main():
    records=[]
    for path in runtime.RUNS.glob('*.json'):
        rec=json.loads(path.read_bytes())
        if rec.get('state')!='running':continue
        try:owned.validate_record(rec,rec['token'],runtime.EXE,runtime.EXPECTED_EXE)
        except ValueError:continue
        h=runtime.owned_handle(rec['game'])
        if h:records.append(rec);runtime.close(h)
    if len(records)!=1:raise ValueError('Exactly one real owned running session required')
    sources=[Path(__file__),HERE/'read_entry_buff_conditions.py',HERE/'read_tiger_tail_skill_conditions.py',HERE/'offline_prototype.py']
    runner=types.FunctionType(owned.run.__code__,dict(owned.run.__globals__,load_request=lambda:{},source_hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in sources},capture=capture))
    result=runner(records[0]['token']);path=OUT/(records[0]['token']+'_pendant_fc_catalog.json')
    with path.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(path),bytes=result['bytes_read'],conditions=result['conditions'])))
if __name__=='__main__':main()
