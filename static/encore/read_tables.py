from pathlib import Path
import sys,types,struct,json,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import read_entry_buff_conditions as original
OUT=Path(__file__).parent

def capture(read,base,proof,exe_hash,request):
 def u64(p):return struct.unpack('<Q',read(p,8))[0]
 for va,expected in ((0x1cad5d3,'488983d01f0000'),(0x1cad5ff,'488983c81f0000'),(0x1cad62b,'488983c01f0000')):
  if read(base+va-0x400000,7).hex()!=expected:raise ValueError('Original Encore table slot code changed')
 world_slot=base+0x6ee5058-0x400000
 world=u64(world_slot);tables={};snapshots=[]
 for off,name in ((0x1fc0,'main'),(0x1fd0,'activity'),(0x1fc8,'wish')):
  ptr=u64(world+off)
  if ptr==0:
   tables[name]=dict(loaded=False,slot=hex(off));snapshots.append((off,ptr,None));continue
  raw=read(ptr,0x38);begin,end,cap=struct.unpack_from('<QQQ',raw,0x20)
  if end<begin or cap<end or end-begin>1024*1024:raise ValueError(dict(table=name,slot=hex(off),pointer=hex(ptr),head=raw.hex(),vector=[hex(begin),hex(end),hex(cap)]))
  tables[name]=dict(loaded=True,slot=hex(off),pointer=hex(ptr),head=raw.hex(),vector=[hex(begin),hex(end),hex(cap)],raw=read(begin,end-begin).hex() if end>begin else '')
  snapshots.append((off,ptr,raw[0x20:0x38]))
 if u64(world_slot)!=world:raise ValueError('World resource object changed')
 for off,ptr,head in snapshots:
  if u64(world+off)!=ptr or (ptr and read(ptr+0x20,24)!=head):raise ValueError('Encore table changed during read')
 metadata={name:read(base+va-0x400000,0x140).hex() for name,va in (('main',0x6813e60),('activity',0x68140e0),('wish',0x6813fa0))}
 members={}
 for name,h in metadata.items():
  start,end,cap=struct.unpack_from('<QQQ',bytes.fromhex(h),0x58)
  if end<start or cap<end or (end-start)%8 or end-start>64*8:raise ValueError('Metadata field vector boundary')
  members[name]=[dict(pointer=hex(u64(p)),raw=read(u64(p),0x120).hex()) for p in range(start,end,8)]
 member_types={}
 for name,fields in members.items():
  field=bytes.fromhex(fields[0]['raw']);pointer=struct.unpack_from('<Q',field,0x58)[0]
  member_types[name]=dict(pointer=hex(pointer),raw=read(pointer,0x140).hex())
 row_fields={}
 for name,t in member_types.items():
  start,end,cap=struct.unpack_from('<QQQ',bytes.fromhex(t['raw']),0x50)
  if end<start or cap<end or (end-start)%8 or end-start>128*8:raise ValueError('Row metadata field vector boundary')
  fields=[]
  for p in range(start,end,8):
   pointer=u64(p);raw=read(pointer,0x80);symbol=struct.unpack_from('<Q',raw,0x20)[0]
   fields.append(dict(pointer=hex(pointer),raw=raw.hex(),symbol=read(symbol,64).hex()))
  row_fields[name]=fields
 decoded={}
 for name,fields in row_fields.items():
  layout=[]
  for field in fields:
   label=bytes.fromhex(field['symbol']).split(b'\0')[0].decode('ascii')
   offset,size=struct.unpack_from('<HH',bytes.fromhex(field['raw']),0x28)
   layout.append((label,offset,size))
  stride=(max(offset+size for label,offset,size in layout)+7)//8*8
  raw=bytes.fromhex(tables[name]['raw'])
  if len(raw)%stride:raise ValueError('Original Encore row stride')
  rows=[]
  for start in range(0,len(raw),stride):
   row={};data=raw[start:start+stride]
   for label,offset,size in layout:
    if size==4:value=struct.unpack_from('<i',data,offset)[0]
    elif size==1:value=bool(data[offset])
    elif size==16:
     text=data[offset:offset+16];length=struct.unpack_from('<I',text,8)[0] if text[15]&128 else 15-text[15]
     if not 0<=length<=8192:raise ValueError('Original Encore QString boundary')
     value=(read(struct.unpack_from('<Q',text)[0],length) if text[15]&128 else text[:length]).decode('utf8')
    elif size==24:
     begin,end,cap=struct.unpack_from('<QQQ',data,offset)
     if end<begin or cap<end or (end-begin)%4 or end-begin>16384:raise ValueError('Original Encore array boundary')
     value=list(struct.unpack('<'+str((end-begin)//4)+'i',read(begin,end-begin))) if end>begin else []
    else:raise ValueError(('Original Encore unsupported field type',label,size))
    row[label]=value
   rows.append(row)
  decoded[name]=dict(stride=stride,fields=layout,rows=rows)
 return dict(conditions=dict(capture_complete=True),tables=tables,metadata=metadata,members=members,member_types=member_types,row_fields=row_fields,decoded_tables=decoded)
namespace=dict(original.run.__globals__);namespace.update(load_request=lambda:{},capture=capture,source_hashes=lambda r:{'reader':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
result=types.FunctionType(original.run.__code__,namespace)(sys.argv[1]);(OUT/'table_snapshot.json').write_text(json.dumps(result,indent=2));print([(k,len(v['raw'])//2 if v['loaded'] else 'not loaded')for k,v in result['tables'].items()])
