import copy,hashlib,json,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(Path(__file__).resolve().parent)]
import read_common_buff_conditions as c
from test_entry_buff_conditions import Memory

def cell(name,values,index=0):return dict(index=index,operation_name=name,arguments=[dict(value=v)for v in values])
def document():
    # Synthetic validator fixture uses the declared IDs. Production load_manifest
    # still verifies current source SHA independently;post-capture policy edits
    # intentionally make the old capture's live source binding unusable.
    manifest=json.loads((CORE/'static/learning/joint_condition_manifest.json').read_bytes());ids=next(b['skill_ids']for b in manifest['batches']if b['name']=='learning');rows=[]
    for sid in ids:
        raw=struct.pack('<I',sid);rows.append(dict(id=sid,raw_hex=raw.hex(),raw_size=4,raw_sha256=hashlib.sha256(raw).hexdigest(),
            functions={name:dict(pointer='0x0',null=True,frames=[])for name in c.joint.read_joint_conditions.__globals__['FUNCTION_OFFSETS']}))
    sources={'synthetic':'explicitFixture'}
    d=dict(schema='owned-joint-static-skill-conditions-v1',session='a'*32,batch='learning',read_only=True,capture_complete=True,
        method='ReadProcessMemory',sources=sources,native_before=dict(world=0x10000000),native_after=dict(world=0x10000000),
        native_calls=False,process_writes=False,resource_loading=False,max_rpm_bytes=1048576,max_rpm_seconds=10,bytes_read=123,
        conditions=dict(stable=True,read_only=True,truncated=False,requested=ids,missing=[],expression_errors=[],rows=rows))
    return d,manifest,sources

class OptionalTests(unittest.TestCase):
    def test_strict_same_session_common61_provenance(self):
        d,m,s=document();c.validate_joint(d,'a'*32,m,s)
        for key,value in(('session','b'*32),('batch','fusion_motion'),('capture_complete',False),('sources',{}),('native_after',{})):
            bad=copy.deepcopy(d);bad[key]=value
            with self.assertRaises(ValueError):c.validate_joint(bad,'a'*32,m,s)
        bad=copy.deepcopy(d);bad['conditions']['rows'][0]['raw_sha256']='bad'
        with self.assertRaises(ValueError):c.validate_joint(bad,'a'*32,m,s)
    def test_literals_only_and_distinct_namespaces(self):
        d,m,s=document();d['conditions']['rows'][0]['functions']['LogicFunc']['frames']=[dict(index=0,
            conditions=[cell('IsHaveBuff',['EventSource','Group','131212'])],
            operations=[cell('AddBuff',['EventSource','EventSource','1015']),cell('IsHaveBuff',['EventSource','ID','131212']),
                cell('AddBuff',['EventSource','EventSource','DynamicID']),cell('AddBuff',['EventSource','EventSource','0'])])]
        r=c.derive(d);self.assertEqual([1015,131212],r['exact_buff_ids']);self.assertEqual([131212],r['buff_group_references'])
        self.assertEqual(3,len(r['references']));self.assertEqual(2,len(r['unresolved']))
    def test_over64_reject_and_empty_not_needed_plan(self):
        d,m,s=document();self.assertEqual([],c.derive(d)['exact_buff_ids']);self.assertEqual([],c.derive(d)['buff_group_references'])
        d['conditions']['rows'][0]['functions']['LogicFunc']['frames']=[dict(index=0,conditions=[],operations=[cell('AddBuff',['EventSource','EventSource',str(i)])for i in range(1,66)])]
        with self.assertRaisesRegex(ValueError,'64'):c.derive(d)
    def test_derived_uses_original_algorithm_no_global_mutation(self):
        m=Memory();d,_,_=document();request=c.derive(d);request.update(exact_buff_ids=[1015],buff_group_references=[131212],
            derived_sha256='explicitSynthetic',source=dict(path='synthetic',sha256='notOriginal'))
        before=c.fixed.load_request
        r=c.read_derived(m.rd,m.base,request)
        self.assertEqual([1015,99900001],[x['id']for x in r['rows']]);self.assertEqual([99900001],r['group_members']['131212'])
        self.assertEqual('explicitSynthetic',r['request_sha256']);self.assertIs(before,c.fixed.load_request)
        self.assertEqual(49,len(c.fixed.load_request()['exact_buff_ids']))
    def test_unknown_qs_and_arbitrary_paths_reject(self):
        d,m,s=document();d['conditions']['rows'][0]['functions']['LogicFunc']['unread']=True
        with self.assertRaises(ValueError):c.validate_joint(d,'a'*32,m,s)
        with self.assertRaises(ValueError):c.output_paths('../unsafe')
        p,e=c.output_paths('a'*32);self.assertEqual(CORE/'static/combat'/('a'*32+'_common_buff_conditions.json'),p)

if __name__=='__main__':unittest.main()
