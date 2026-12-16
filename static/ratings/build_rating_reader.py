"""Build a passive runtime reader from retained native reflection evidence.

Only writes analysis artifacts and JS. Does not attach or run the reader.
"""
import hashlib,json,re,struct,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as n
HERE=Path(__file__).resolve().parent
resources=json.loads((HERE/'rating_resources.json').read_text(encoding='utf-8'))
tables={}
for table_name,kind,world,interval in [('stUnitAttrZhanliTransTable','zhanli',0x18f8,(0x4c22e00,0x4c2b000)),
 ('stUnitAttrJianxinTransTable','jianxin',0x1900,(0x4c3d000,0x4c43000))]:
    resource=next(t for t in resources['tables'] if t['name']==table_name and len(t['rows'])==14)
    wanted={key for key in resource['rows'][0] if key.endswith('TransRatio')}
    wanted.add('m_nCareer')
    if kind=='jianxin':wanted.add('m_fGongliTransRatio')
    targets={};raw=n.EXE_PATH.read_bytes()
    for term in wanted:
        off=0
        while (off:=raw.find(term.encode()+b'\0',off))>=0:
            try:targets[n.IB+n.PE.get_rva_from_offset(off)]=term
            except Exception:pass
            off+=1
    found={}
    for region in n.MAP['regions']:
        code=n.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(rb'[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
            i=m.start();va=region['va']+i
            if not interval[0]<=va<interval[1] or i+7>len(code):continue
            target=va+7+struct.unpack_from('<i',code,i+3)[0]
            if target not in targets:continue
            before=n.rd(va-80,80)
            offsets=[]
            for match in re.finditer(rb'\x48\x83\xc1(.)',before):offsets.append((match.start(),match[1][0]))
            for match in re.finditer(rb'\x48\x81\xc1(.{4})',before,flags=re.S):offsets.append((match.start(),struct.unpack('<I',match[1])[0]))
            # Career sits at offset0: compiler may omit add rcx,0 entirely.
            field=targets[target]
            offset=max(offsets)[1] if offsets else 0 if field=='m_nCareer' else None
            if offset is None or offset>=0x10c:raise ValueError((field,hex(va),offset))
            if field in found and found[field]['offset']!=offset:raise ValueError('Conflicting field offset '+field)
            found[field]=dict(offset=offset,registration=hex(va),guard_start=hex(va-80),guard_hex=before.hex())
    missing=wanted-set(found)
    if missing:raise ValueError((kind,'missing reflection fields',missing))
    # Row career and well-known offset derive independently from native map.
    if found['m_nCareer']['offset']!=0:raise ValueError('Career is not row prefix')
    seven='m_fGongliTransRatio' if kind=='zhanli' else 'm_fPrimeJianxinTransRatio'
    if found[seven]['offset']!=(0x1c if kind=='zhanli' else 0x20):raise ValueError(('Wrong score coefficient offset',kind,found[seven]))
    tables[kind]=dict(table=table_name,world_offset=world,vector_offset=0x20,stride=0x10c,
       resource_file=resource['file'],resource_sha256=resource['sha256'],fields=found,
       expected_rows={r['m_nCareer']:{k:r.get(k) for k in wanted} for r in resource['rows']})
doc={'source':'retained client reflection and inverse equipment preview','tables':tables,
 'vector_evidence':'1E62284 rowbegin=table20;1E6228F career*10C;1E67210 repeats same layout',
 'scope':'Two score tables only. PrimeGrowth440 omitted until independent row layout proved.'}
(HERE/'rating_table_layout.json').write_text(json.dumps(doc,indent=2),encoding='utf-8')
reader_tables={kind:{'world_offset':t['world_offset'],'vector_offset':t['vector_offset'],'stride':t['stride'],
    'fields':{k:v['offset']for k,v in t['fields'].items()},'expected_rows':t['expected_rows'],
    'source_sha256':t['resource_sha256']}for kind,t in tables.items()}
guards=[{'va':hex(va),'bytes':n.rd(va,size).hex()}for va,size in ((0x1e621e0,16),(0x4c2376f,7),(0x4c3dfbf,7))]
source='''// Generated passive reader: no hooks, NativeFunction, target writes or calls.
// Run only inside the existing owned-session/hash-verified observer.
// PrimeGrowth world440 intentionally omitted: row layout is not independently proved.
(() => {
 const definitions=__DEFINITIONS__,guards=__GUARDS__;
 const module=Process.getModuleByName('WuXia_Client_dx12.exe'),at=va=>module.base.add(va-0x400000);
 const hex=p=>Array.from(new Uint8Array(p)).map(v=>v.toString(16).padStart(2,'0')).join('');
 function readTables(){
  for(const guard of guards){const expected=guard.bytes;if(hex(at(parseInt(guard.va,16)).readByteArray(expected.length/2))!==expected)throw Error('rating code guard mismatch '+guard.va);}
  const world=at(0x6ee5058).readPointer();if(world.isNull())throw Error('rating world absent');
  const output={world:String(world),read_only:true,tables:{}};
  for(const [kind,definition]of Object.entries(definitions)){
   const table=world.add(definition.world_offset).readPointer();if(table.isNull())throw Error(kind+' table absent');
   const begin=table.add(definition.vector_offset).readPointer(),end=table.add(definition.vector_offset+8).readPointer();
   const bytes=Number(end.sub(begin).toString()),count=bytes/definition.stride;
   if(begin.isNull()||!Number.isInteger(count)||count<1||count>64)throw Error(kind+' invalid table range '+count);
   const rows=[],seen=new Set();let compared=0,mismatches=0;
   for(let i=0;i<count;i++){
    const p=begin.add(i*definition.stride),career=p.add(definition.fields.m_nCareer).readS32();
    if(career<0||career>63||seen.has(career))throw Error(kind+' invalid/duplicate career '+career);seen.add(career);
    const expected=definition.expected_rows[String(career)],values={},differences=[],unknown=[];
    for(const [field,offset]of Object.entries(definition.fields)){
     if(field==='m_nCareer')continue;
     const value=p.add(offset).readFloat();if(!Number.isFinite(value))throw Error(kind+' nonfinite coefficient '+field);
     values[field]=value;
     if(!expected||expected[field]===null||expected[field]===undefined){unknown.push(field);continue;}
     const wanted=Math.fround(Number(expected[field]));compared++;
     if(!Object.is(value,wanted)){mismatches++;differences.push({field,actual:value,expected_float32:wanted,original_literal:expected[field]});}
    }
    rows.push({index:i,address:String(p),career,values,unknown_in_selected_xml:unknown,differences,
      raw_words:Array.from({length:definition.stride/4},(_,j)=>p.add(j*4).readU32())});
   }
   output.tables[kind]={table:String(table),begin:String(begin),end:String(end),stride:definition.stride,count,
      expected_count:14,compared,mismatches,selected_xml_sha256:definition.source_sha256,rows};
  }
  return output;
 }
 globalThis.__readRatingTables=readTables;
 try{send({kind:'rating_tables_snapshot',snapshot:readTables()});}
 catch(error){send({kind:'rating_tables_snapshot_error',error:String(error)});}
})();
'''.replace('__DEFINITIONS__',json.dumps(reader_tables,separators=(',',':'))).replace('__GUARDS__',json.dumps(guards))
(HERE/'read_rating_tables.js').write_text(source,encoding='utf-8')
print({kind:{'fields':len(t['fields']),'offsets':sorted(set(f['offset']for f in t['fields'].values()))} for kind,t in tables.items()})
