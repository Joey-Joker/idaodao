"""Synthetic fixed8 allocations only;never opens a process or executes RPM."""
from pathlib import Path
import contextlib,io,json,struct,sys,tempfile,unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
from test_gaibang_skill_condition_reader import Memory
from static.movement import roll_motion_reader_20261103 as reader
import read_roll_motion_resources as owned


def vector(raw,off,p,n):struct.pack_into('<QQQ',raw,off,p,p+n,p+n)


def fixture():
    m=Memory();base=0x10000000;world=0x20000000;manager=0x30010000;buckets=0x41000000;count=65521
    m.put(base+0x6AE5058,struct.pack('<Q',world));m.put(world+0x1A0,struct.pack('<Q',manager))
    m.put(manager+0xA0,struct.pack('<QI',buckets,count))
    def rtti(va,index,name):
        vt=base+va-0x400000;col=base+0x6000000+index*0x100;td=base+0x6100000+index*0x100
        m.put(vt-8,struct.pack('<Q',col));m.put(col,struct.pack('<6I',1,0,0,td-base,0,col-base))
        m.put(td,b'\0'*16+name.encode()+b'\0');return vt
    vts={0:rtti(0x5380140,1,'.?AUstAnimationBehavior@@'),3:rtti(0x537FA20,2,'.?AUstMoveBehavior@@'),
        5:rtti(0x537FA50,3,'.?AUstCurveBehavior@@'),6:rtti(0x537FA38,4,'.?AUstDashBehavior@@'),
        49:rtti(0x5382220,5,'.?AUstUnknownTransitionBehavior@@')}
    refs=[]
    for index,bid in enumerate(reader.BEHAVIORS):
        elements=[];first={}
        for usage in(32,1):
            strikes=[]
            for kind in((0,1)if usage==1 else(0,)):
                events=[];descriptors=[];group_rows=[]
                for typ in(0,3,49):
                    size={0:20,3:24,49:8}[typ];event=bytearray(size);struct.pack_into('<Q',event,0,vts[typ])
                    if size>8:struct.pack_into('<HBBff',event,8,7,1,0,.1,.6)
                    if typ==3:struct.pack_into('<f',event,0x14,-82.25 if usage==32 else 300.+kind)
                    address=m.allocate(event);events.append(address);descriptors.append(struct.pack('<BBH',typ,0,1))
                    if index==0 and usage==32:first[{0:'animation',3:'move',49:'unknown'}[typ]]=address
                    if typ==3:
                        member=m.allocate(struct.pack('<Q',address));mg=bytearray(0x20)
                        struct.pack_into('<If',mg,0,0,-82.25 if usage==32 else 300.+kind);vector(mg,8,member,8)
                        group_rows.append(bytes(mg))
                        if index==0 and usage==32:first['member']=member
                ptrs=m.allocate(struct.pack('<3Q',*events));desc=m.allocate(b''.join(descriptors));groups=m.allocate(b''.join(group_rows))
                case=bytearray(0x58);case[4:7]=b'\1\1\1';vector(case,0x10,ptrs,24);vector(case,0x28,desc,12);vector(case,0x40,groups,len(group_rows)*0x20)
                cs=m.allocate(case);strike=bytearray(0x60);struct.pack_into('<fI',strike,0,1.,kind);vector(strike,0x48,cs,0x58);strikes.append(bytes(strike))
                if index==0 and usage==32:first.update(case=cs,descriptor=desc)
            st=m.allocate(b''.join(strikes));el=bytearray(0x68);struct.pack_into('<II',el,0,usage,3);vector(el,8,st,len(strikes)*0x60);elements.append(bytes(el))
        element=m.allocate(b''.join(elements));body=bytearray(0x80);struct.pack_into('<I',body,0x20,bid);vector(body,0x60,element,len(elements)*0x68)
        definition=m.allocate(body);node=m.allocate(struct.pack('<I4xQQ',bid,definition,0));head=buckets+(bid%count)*8;m.put(head,struct.pack('<Q',node))
        refs.append(dict(first,behavior=definition,node=node,head=head,element=element))
    return m,base,refs


class ReaderTests(unittest.TestCase):
    def test_fixed8_all_start_default_water_signed_groups_and_readonly_stability(self):
        m,base,refs=fixture();before=dict(m.blocks);data=reader.read_roll_motion(m.rd,base)
        self.assertEqual(m.blocks,before);self.assertEqual(data['requested_behaviors'],list(reader.BEHAVIORS))
        self.assertEqual(data['missing_behaviors'],[]);self.assertTrue(data['stable']);self.assertLess(data['read_bytes'],100000)
        self.assertEqual(data['read_bytes'],sum(n for a,n in m.reads))
        self.assertEqual(len(data['rows']),8)
        for row in data['rows']:
            self.assertEqual([e['usage']for e in row['elements']],[32,1])
            self.assertEqual([s['strike_type']for s in row['elements'][1]['groups'][0]['strikes']],[0,1])
            case=row['elements'][0]['groups'][0]['strikes'][0]['cases'][0]
            self.assertEqual(case['movement_groups'][0]['signed_length'],-82.25)
            self.assertEqual(case['events'][1]['duration'],.6000000238418579)
            self.assertEqual(case['events'][1]['enabled'],1);self.assertEqual(case['events'][2]['raw_size'],8)
        summary=owned.view_summary(data);self.assertEqual(len(summary),24)
        presence=owned.view_presence(data);self.assertEqual(len(presence),16)
        self.assertTrue(all(r['present']for r in presence));self.assertEqual(presence[1]['strike_types'],[0,1])
        self.assertEqual({r['usage']for r in summary},{1,32});self.assertTrue(any(r['strike_type']==1 for r in summary))
        self.assertTrue(all(r['cached_group_count']==1 and r['case_flags']=='010101'for r in summary))
        self.assertTrue(all(n==8 for a,n in m.reads if 0x41000000<=a<0x41000000+65521*8))
        self.assertTrue(all(n==8 for a,n in m.reads if a==refs[0]['unknown']))
    def test_missing_behavior_and_empty_cached_group_are_explicit_not_zero_motion(self):
        m,base,refs=fixture();m.put(refs[-1]['head'],b'\0'*8)
        raw=bytearray(m.blocks[refs[0]['case']]);raw[0x40:0x58]=bytes(24);m.put(refs[0]['case'],raw)
        data=reader.read_roll_motion(m.rd,base)
        self.assertEqual(data['missing_behaviors'],[171194]);self.assertEqual(data['rows'][-1]['motion_status'],'UNKNOWN_CACHED_BEHAVIOR_MISSING')
        self.assertEqual(owned.view_summary(data)[0]['group_cache_status'],'empty-unknown-materialization')
        self.assertIsNone(owned.view_presence(data)[-1]['present'])
    def test_curve_dash_flags_and_multiple_original_groups_are_not_collapsed(self):
        m,base,refs=fixture();r=refs[0]
        curve=bytearray(40);struct.pack_into('<QHBBffff',curve,0,base+0x537FA50-0x400000,9,1,0,.2,.5,-42.,0.)
        struct.pack_into('<f',curve,0x1C,-1.);cp=m.allocate(curve)
        dash=bytearray(56);struct.pack_into('<QHBBffIIf',dash,0,base+0x537FA38-0x400000,10,1,0,.3,.8,5,1,630.)
        struct.pack_into('<f',dash,0x20,720.);dp=m.allocate(dash)
        pointers=[r['animation'],r['move'],r['unknown'],cp,dp]
        ptrs=m.allocate(struct.pack('<5Q',*pointers));desc=m.allocate(b''.join(struct.pack('<BBH',typ,0,1)for typ in(0,3,49,5,6)))
        groups=[]
        for kind,length,member in((0,-82.25,r['move']),(1,-42.,cp),(2,630.,dp)):
            pointer=m.allocate(struct.pack('<Q',member));raw=bytearray(0x20);struct.pack_into('<If',raw,0,kind,length);vector(raw,8,pointer,8);groups.append(bytes(raw))
        gp=m.allocate(b''.join(groups));case=bytearray(m.blocks[r['case']]);vector(case,0x10,ptrs,40);vector(case,0x28,desc,20);vector(case,0x40,gp,96);m.put(r['case'],case)
        data=reader.read_roll_motion(m.rd,base);case=data['rows'][0]['elements'][0]['groups'][0]['strikes'][0]['cases'][0]
        self.assertEqual([g['type']for g in case['movement_groups']],[0,1,2])
        self.assertEqual([g['signed_length']for g in case['movement_groups']],[-82.25,-42.,630.])
        self.assertEqual(case['events'][-2]['signed_length'],-42.)
        self.assertEqual(case['events'][-1]['distance'],630.);self.assertEqual(case['events'][-1]['ignore_block'],0)
    def test_node_cycle_typed_mismatch_nonfinite_and_mutation_fail_closed(self):
        for change in('cycle','type','nan','member_changed'):
            m,base,refs=fixture();at=refs[0]['move'];visits=[0]
            if change=='cycle':m.put(refs[0]['node'],struct.pack('<I4xQQ',1,refs[0]['behavior'],refs[0]['node']))
            elif change=='type':raw=bytearray(m.blocks[at]);raw[:8]=m.blocks[refs[0]['unknown']];m.put(at,raw)
            elif change=='nan':raw=bytearray(m.blocks[at]);struct.pack_into('<f',raw,20,float('nan'));m.put(at,raw)
            def rd(a,n):
                raw=m.rd(a,n)
                if change=='member_changed'and a==refs[0]['member']:
                    visits[0]+=1
                    if visits[0]==2:return bytes([raw[0]^1])+raw[1:]
                return raw
            with self.subTest(change=change),self.assertRaises(ValueError):reader.read_roll_motion(rd,base)
    def test_deadline_shortread_limit_and_no_arbitrary_id_argument(self):
        m,base,refs=fixture()
        with patch.object(reader,'READ_LIMIT',128),self.assertRaises(ValueError):reader.read_roll_motion(m.rd,base)
        self.assertLessEqual(sum(n for a,n in m.reads),128)
        with self.assertRaises(ValueError):reader.read_roll_motion(lambda a,n:b'',base)
        with self.assertRaises(TypeError):reader.read_roll_motion(m.rd,base,ids=[123])
        now=[0]
        def clock():now[0]+=.2;return now[0]
        with self.assertRaises(ValueError):reader.read_roll_motion(m.rd,base,max_seconds=.1,clock=clock)
    def test_manifest_actual_producer_guards_and_aggregate_capture(self):
        manifest=owned.load_manifest();self.assertEqual(manifest['behavior_ids'],list(reader.BEHAVIORS))
        m,base,refs=fixture();proof=json.loads((CORE/'static/combat/gaibang_skill_lookup_native.json').read_bytes())
        bp=json.loads((CORE/'static/combat/gaibang_behavior_lookup_native.json').read_bytes())
        for row in proof['guards']+bp['guards']:m.put(base+int(row['va'],16)-0x400000,bytes.fromhex(row['expected_hex']))
        rd=owned.BoundedRead(m.rd);result=owned.capture(rd,base,proof,bp,proof['original_exe_sha256'])
        self.assertEqual(len(result['native_lookup_code_guards']),17);self.assertEqual(len(result['native_behavior_code_guards']),3)
        self.assertEqual(rd.bytes_read,result['resources']['read_bytes']+2*(108+20));self.assertLess(rd.bytes_read,1048576)
        row=bp['guards'][0];m.put(base+int(row['va'],16)-0x400000,bytes(row['size']))
        with self.assertRaises(ValueError):owned.capture(owned.BoundedRead(m.rd),base,proof,bp,proof['original_exe_sha256'])
    def test_cli_session_scope_output_paths_and_no_arbitrary_process_switches(self):
        token='a'*32;out,error=owned.output_paths(token);self.assertEqual(out.parent,CORE/'static/movement')
        for bad in('../x','a'*31,'A'*32):
            with self.assertRaises(ValueError):owned.output_paths(bad)
        for extra in('--pid','--address','--ids','--batch'):
            with patch.object(owned,'run')as run,contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                owned.main(['--session',token,extra,'1'])
            run.assert_not_called()
        exe=CORE.parents[1]/'XVersion/WuXia_Client_dx12.exe';record=dict(token=token,state='complete',root=str(CORE.parents[1]),game_sha256='x')
        with self.assertRaises(ValueError):owned.validate_record(record,token,exe,'x')
    def test_nonrunning_owner_stops_before_any_process_api_and_result_never_overwrites(self):
        token='a'*32;exe=CORE.parents[1]/'XVersion/WuXia_Client_dx12.exe'
        record=dict(token=token,state='complete',root=str(CORE.parents[1]),game_sha256='x')
        api=unittest.mock.Mock(side_effect=AssertionError('process API forbidden in fixture'))
        fake=NS(RUNS=CORE/'offline_sessions',load_record=lambda p:record,EXE=exe,EXPECTED_EXE='x',api=api)
        with patch.dict(sys.modules,{'offline_prototype':fake,'read_panel_attributes':NS(MODULEENTRY32W=object)}):
            with self.assertRaises(ValueError):owned.run(token)
        api.assert_not_called()
        with tempfile.TemporaryDirectory()as temp:
            out=Path(temp)/'existing.json';out.write_bytes(b'original');error=out.with_suffix('.error.json')
            with patch.object(owned,'output_paths',return_value=(out,error)),patch.object(owned,'run')as run:
                with self.assertRaises(FileExistsError):owned.main(['--session',token])
            self.assertEqual(out.read_bytes(),b'original');run.assert_not_called()
    def test_manifest_changed_fixed_ids_rejects_before_resources(self):
        doc=json.loads(owned.REQUEST.read_bytes());doc['behavior_ids'][-1]=123
        with tempfile.TemporaryDirectory()as temp:
            path=Path(temp)/'bad.json';path.write_text(json.dumps(doc),encoding='utf-8')
            with patch.object(owned,'REQUEST',path),self.assertRaises(ValueError):owned.load_manifest()


if __name__=='__main__':unittest.main()
