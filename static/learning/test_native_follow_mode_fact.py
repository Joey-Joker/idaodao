from pathlib import Path
import json,subprocess,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
from native_follow_mode_fact import POLICY,project,selection
import test_fashion_youyu_auto_session as actual


def fact(**changes):
    value=dict(policy=POLICY,known=True,mode='old',reason='stable original dispatcher selector',bytes=400,
        acl='0x0',begin=None,end=None,cap=None,rows=0,raw_cache=0,selector=[1,187,17],match_row=None)
    value.update(changes);return value


class FollowModeFactTests(unittest.TestCase):
    def setUp(self):
        self.context=dict(scope=(123,10001,'ab'*16,0))
        self.sample=dict(actor='123',map_id=10001,scene='ab'*16,native_follow_mode=fact())

    def test_null_cache_and_nonnull_vector_have_different_selection_contracts(self):
        for raw in(0,1,255):
            self.sample['native_follow_mode']=fact(raw_cache=raw,mode='new'if raw else'old')
            self.assertEqual(project(self.context,self.sample)['original_native_follow_mode']['raw_cache'],raw)
        self.sample['native_follow_mode']=fact(acl='0x20000',begin='0x30000',end='0x30029',cap='0x30029',
            rows=1,raw_cache=255)
        got=project(self.context,self.sample);self.assertEqual(got['original_native_follow_mode']['mode'],'old')
        self.sample['native_follow_mode'].update(mode='new',match_row=0,raw_cache=0)
        self.assertEqual(project(self.context,self.sample)['original_native_follow_mode']['mode'],'new')
        got['original_native_follow_mode']['selector'][0]=99
        self.assertEqual(self.sample['native_follow_mode']['selector'],[1,187,17])

    def test_unknown_diagnostics_never_turn_into_old_or_block_other_context(self):
        self.sample['native_follow_mode']=fact(known=False,mode=None,reason='ACL pointer',acl='0xffffffffffffffff')
        self.assertIsNone(project(self.context,self.sample)['original_native_follow_mode']['mode'])
        self.sample.pop('native_follow_mode');self.assertIs(project(self.context,self.sample),self.context)

    def test_wrong_identity_provenance_and_contradictory_modes_fail(self):
        for changes in(dict(policy='fake'),dict(known=1),dict(mode='new'),dict(selector=[True,187,17]),
                       dict(known=False,mode='old'),dict(acl=None),dict(raw_cache=True),dict(bytes=100001),
                       dict(acl='0x8',begin='0x0',end='0x0',cap='0x0'),
                       dict(acl='0x20000',begin='0x30000',end='0x30029',cap='0x3002a',rows=1)):
            self.sample['native_follow_mode']=fact(**changes)
            with self.assertRaises(ValueError):project(self.context,self.sample)
        self.sample['native_follow_mode']=fact();self.sample['scene']='cd'*16
        with self.assertRaisesRegex(ValueError,'identity'):project(self.context,self.sample)

    def test_actual_javascript_reader_outputs_cross_python_boundary(self):
        script=r'''
const api=require(process.argv[1]),memory=new Map(),base=0x180000000n;
const at=va=>base+BigInt(va-0x400000);
function put(p,b){for(let i=0;i<b.length;i++)memory.set(p+BigInt(i),b[i]);}
function u64(p,v){const b=Buffer.alloc(8);b.writeBigUInt64LE(v);put(p,b);}
const io={now:()=>0,readable:()=>true,read:(p,n)=>{
 const b=[];for(let i=0;i<n;i++){const v=memory.get(p+BigInt(i));if(v===undefined)throw Error('unmapped');b.push(v);}return b;}};
for(const [va,hex]of api.GUARDS)put(at(va),Buffer.from(hex,'hex'));
u64(at(0x6ee5078),0n);put(at(0x71e2b98),[0]);const samples=[api.sample(io,base)];
put(at(0x71e2b98),[255]);samples.push(api.sample(io,base));
u64(at(0x6ee5078),0x20000n);u64(0x20000n,at(0x560c368));
u64(0x20010n,0x30000n);u64(0x20018n,0x30029n);u64(0x20020n,0x30029n);
put(0x30000n,Buffer.alloc(12));samples.push(api.sample(io,base));
u64(at(0x6ee5078),0xffffffffffffffffn);samples.push(api.sample(io,base));
io.read=()=>{throw Error('X'.repeat(161));};samples.push(api.sample(io,base));
console.log(JSON.stringify(samples));
'''
        result=subprocess.run(['node','-e',script,str(CORE/'static/learning/youyu_follow_mode_reader.js')],
            text=True,capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        samples=json.loads(result.stdout);self.assertEqual([f['mode']for f in samples],['old','new','old',None,None])
        self.assertEqual(len(samples[-1]['reason']),160)
        for value in samples:
            self.sample['native_follow_mode']=value
            self.assertEqual(project(self.context,self.sample)['original_native_follow_mode'],value)

    def test_actual_world_snapshot_and_sealed_peer_snapshot_retain_same_owned_fact(self):
        case=actual.YouyuAutoSessionTests();case.setUp();self.addCleanup(case.doCleanups)
        s=case.fresh();case.ready(s);case.sample(s)
        native=s.terrain.player_sample(s.c.npcs.scene,s.c.role['actor_id'],s.c.npcs.map_id)
        native['native_follow_mode']=fact();native['placement_sequence']+=1
        self.assertTrue(s.terrain.receive(native));case.pump(s)
        owner=s.c.fashion_youyu;snapshot=case.casts.snapshots[owner.tx.lease.token]
        self.assertEqual(snapshot.context['original_native_follow_mode'],fact())
        self.assertEqual(snapshot.context['native_position_sequence'],native['placement_sequence'])
        native['native_follow_mode']['mode']='new'
        self.assertEqual(snapshot.context['original_native_follow_mode']['mode'],'old')


if __name__=='__main__':unittest.main()
