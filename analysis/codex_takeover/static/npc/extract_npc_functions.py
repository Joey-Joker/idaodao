"""Decode the shipped binary NpcFuncListTable without executing the client.

The field order is established by reflection30783A2..30786B1. Strict row-field
counts, array sizes, UTF8, trailer and exact row re-encoding guard every record.
No NPC ownership association is synthesized from the function's decimal ID.
"""
from pathlib import Path
import hashlib,json,mmap,struct,re,html

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
SOURCE=ROOT/'analysis/server_build/out/tablebin_decomp.bin'

class Reader:
 def __init__(self,data):self.data=data;self.pos=0
 def take(self,n):
  if n<0 or self.pos+n>len(self.data):raise ValueError('truncated table')
  out=self.data[self.pos:self.pos+n];self.pos+=n;return out
 def number(self,fmt):return struct.unpack('<'+fmt,self.take(struct.calcsize('<'+fmt)))[0]
 def short_string(self):return self.take(self.number('B')).decode('utf8')
 def string(self):
  prefix=self.number('B')
  if prefix>=0xc0:n=prefix&0x3f
  elif prefix>=0x80:n=(prefix&0x3f)|(self.number('B')<<6)
  else:raise ValueError('unsupported source string prefix')
  if n>4096:raise ValueError('source string bound')
  return self.take(n).decode('utf8')
 def array4(self):
  if self.number('I')!=4:raise ValueError('source parameter array size')
  return [self.number('i') for _ in range(4)]
 def conditions(self,count):
  if self.number('I')!=count:raise ValueError('source condition count')
  out=[]
  for _ in range(count):
   if self.number('H')!=2:raise ValueError('source condition field count')
   out.append({'type':self.number('i'),'params':self.array4()})
  return out

def pack_string(value):
 data=value.encode('utf8');n=len(data)
 if n<64:return bytes([0xc0|n])+data
 if n<16384:return bytes([0x80|(n&63),n>>6])+data
 raise ValueError('source string bound')

def pack_row(row):
 data=struct.pack('<Hi',7,row['id'])+pack_string(row['text'])
 for name in ('conditions','async_conditions'):
  values=row[name];data+=struct.pack('<I',len(values))
  for value in values:data+=struct.pack('<HiI4i',2,value['type'],4,*value['params'])
 return data+struct.pack('<iI4ii',row['type'],4,*row['params'],row['event_group_id'])

def decode(data,offset):
 r=Reader(data)
 if r.short_string()!='NpcFuncListTable' or r.short_string()!='NpcFuncListTable':raise ValueError('source class')
 if r.number('H')!=1:raise ValueError('source table field count')
 count=r.number('I')
 if not 1<=count<=100000:raise ValueError('source row count')
 rows=[]
 for _ in range(count):
  start=r.pos
  if r.number('H')!=7:raise ValueError('source row field count')
  row={'id':r.number('i'),'text':r.string(),'conditions':r.conditions(5),'async_conditions':r.conditions(3),
       'type':r.number('i'),'params':r.array4(),'event_group_id':r.number('i')}
  if pack_row(row)!=data[start:r.pos]:raise ValueError('row re-encoding mismatch')
  row['source_offset']=offset+start;rows.append(row)
 end=r.pos
 if r.short_string()!='QSSplitTableBase' or r.number('H')!=1 or r.number('I')!=0:raise ValueError('source base trailer')
 if r.short_string()!='GameObj' or r.number('H')!=2 or r.number('B')!=0xe9:raise ValueError('source GameObj trailer')
 expected=b'Data.Table.NpcFuncTable.NpcFuncListTable0'
 if r.take(len(expected))!=expected:raise ValueError('source resource path')
 if r.number('I')!=1024:raise ValueError('source resource flags')
 return {'source':str(SOURCE),'source_offset':offset,'table_bytes':end,'table_sha256':hashlib.sha256(data[:end]).hexdigest(),
         'source_path':expected.decode(),'count':count,'checks':['exact field counts','all arrays exact sizes','strict UTF8','all rows byte-for-byte re-encoded','exact base/GameObj trailer'],
         'rows':rows}

def extract_entries(mm):
 start=mm.find(b'<NpcFuncEntryTable>')
 if start<0:raise ValueError('source NpcFuncEntryTable missing')
 close=b'</NpcFuncEntryTable>';end=mm.find(close,start)+len(close)
 if end<len(close):raise ValueError('source NpcFuncEntryTable incomplete')
 raw=mm[start:end];text=raw.decode('utf8');rows=[]
 # This proprietary XML-like dump contains literal '<...>' inside szMemo.
 # Parse the quoted opening attributes rather than silently changing source.
 pattern=re.compile(r'<m_NPCFunctionVector\s+(?P<head>(?:[^>\"]|\"[^\"]*\")*iId=(?:[^>\"]|\"[^\"]*\")*)>(?P<body>.*?)</m_NPCFunctionVector>',re.S)
 for match in pattern.finditer(text):
  a={k:html.unescape(v) for k,v in re.findall(r'(\w+)="([^"]*)"',match['head'])}
  if 'iId' not in a:continue
  body=match['body'];values=[int(v) for v in re.findall(r'<func v="(-?\d+)"\s*/>',body)]
  declared=re.search(r'<func\s[^>]*ArrayCount="(\d+)"',body)
  if declared is None or not 1<=len(values)<=100:raise ValueError('source entry function bounds')
  rows.append({'id':int(a['iId']),'memo':a.get('szMemo'),'default_dialog':int(a['iDefaultDialog']),
               'open_sound':a.get('szOpenSound'),'close_sound':a.get('szCloseSound'),'declared_function_count':int(declared[1]),'functions':values})
 count=int(re.search(r'<m_NPCFunctionVector\s+[^>]*ArrayCount="(\d+)"',text)[1])
 if len(rows)!=count:raise ValueError('source entry row count: '+str(len(rows)))
 if len({r['id'] for r in rows})!=len(rows):raise ValueError('duplicate source entry IDs')
 return {'source':str(SOURCE),'source_offset':start,'source_bytes':len(raw),'source_sha256':hashlib.sha256(raw).hexdigest(),'count':len(rows),
         'function_count_mismatch_ids':[r['id'] for r in rows if len(r['functions'])!=r['declared_function_count']],
         'note':'All source children retained, including source rows exceeding their declared array count. No clamping.', 'rows':rows}

def main():
 with SOURCE.open('rb') as source,mmap.mmap(source.fileno(),0,access=mmap.ACCESS_READ) as mm:
  offset=mm.find(b'\x10NpcFuncListTable\x10NpcFuncListTable')
  if offset<0:raise ValueError('source table missing')
  result=decode(mm[offset:offset+4000000],offset)
  entries=extract_entries(mm)
 (HERE/'npc_functions.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 (HERE/'npc_function_entries.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2),encoding='utf8')
 rows=[r for r in result['rows'] if 1010800000<=r['id']<1010900000 or r['type'] in (18,)]
 (HERE/'npc_functions_jiuhua_candidates.json').write_text(json.dumps({'coverage':'explicit source function IDs only; decimal prefix is a search aid, not NPC ownership proof','rows':rows},ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False))
 for row in rows:
  if 1010800000<=row['id']<1010900000:print(row['id'],row['text'],row['type'],row['params'],row['event_group_id'])
 print('ENTRIES',entries['count'])
 for row in entries['rows']:
  if 10108000<=row['id']<10109000 or row['memo'] in ('九华车夫','大宋邮差'):print('BOUND',row)

if __name__=='__main__':main()
