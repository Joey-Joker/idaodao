"""1871刺杀尾句：生产方法切片与临时原子文件；不导入Session/完整存档栈。"""
import ast,copy,hashlib,itertools,json,math,os,re,struct,sys,tempfile,threading,time,types,unittest
from pathlib import Path
from unittest.mock import patch
from compression import zstd
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'tmp/story_shenwei_1871_assassination_resume_20261126'
MODE=os.environ.get('SHENWEI_1871_ASSASSINATION_MODE','production')
OUT=Path(os.environ.get('SHENWEI_1871_ASSASSINATION_OUT',str(WORK/'manual_lightweight')))
SUPPORT=ROOT if MODE=='production' else WORK/'inputs'
SELECTED=ROOT/'story_jiangfeng.py' if MODE=='production' else WORK/MODE/'story_jiangfeng.py'
STAGE=json.loads((WORK/'stage_1871.json').read_text('utf8'))
SLICES=[]


def load_definitions(path,names,namespace,*,commit_only=False):
    raw=path.read_bytes(); tree=ast.parse(raw,filename=str(path)); selected=[]
    for name in names:
        found=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name==name or
               isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets)]
        assert len(found)==1,(path,name)
        node=found[0]
        SLICES.append(dict(path=str(path),name=name,start_line=node.lineno,end_line=node.end_lineno,
                           file_sha256=hashlib.sha256(raw).hexdigest()))
        if commit_only and name=='PurchaseStore':
            node=copy.deepcopy(node)
            node.body=[n for n in node.body if isinstance(n,ast.FunctionDef) and n.name=='_commit']
            assert len(node.body)==1
        selected.append(node)
    exec(compile(ast.Module(body=selected,type_ignores=[]),str(path),'exec'),namespace)
    return namespace


skill=load_definitions(SUPPORT/'skill_protocol.py',['_u','response'],dict(struct=struct))
items=load_definitions(SUPPORT/'native_items.py',['response'],dict(struct=struct))
intro=load_definitions(SUPPORT/'intro_protocol.py',['_int','build_generic_event'],dict(struct=struct,response=skill['response']))
wire=load_definitions(SUPPORT/'native_dungeon_packets.py',['_int','_unit','build_unit_dead'],dict(struct=struct,response=items['response']))
lf=load_definitions(SUPPORT/'native_inventory_store.py',['ATOMIC_REPLACE_BACKOFF','_sharing_violation','atomic_replace'],dict(os=os,time=time))
legacy=types.SimpleNamespace(atomic_replace=lf['atomic_replace'])
purchase=load_definitions(SUPPORT/'native_purchase_store.py',
    ['MAX_BYTES','_FAMILY_JOURNAL','PurchaseError','_read_purchase_bytes','_save_digest',
     '_replace_purchase_bytes','_recover_family_save','PurchaseStore'],
    dict(copy=copy,hashlib=hashlib,json=json,os=os,tempfile=tempfile,Path=Path,re=re,
         legacy=legacy,purchase_save_guard=threading.RLock()),commit_only=True)
dialogue=load_definitions(SUPPORT/'story_dialogue.py',['SceneDialogue','SceneTracks'],
                         dict(copy=copy,build_generic_event=intro['build_generic_event']))
controller=load_definitions(SELECTED,['JiangfengTrial'],dict(math=math,
    SceneDialogue=dialogue['SceneDialogue'],SceneTracks=dialogue['SceneTracks'],
    SCHOOLS={2:dict(stages={'1871':STAGE})},build_unit_dead=wire['build_unit_dead']))
Trial=controller['JiangfengTrial']


def cues(packets):
    return [struct.unpack_from('>i',p,20)[0] for p in packets if struct.unpack_from('>I',p,4)[0]==0x138D]


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        OUT.mkdir(parents=True,exist_ok=True)
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory(prefix='tail_slice_',dir=OUT)))
        hook=types.ModuleType('achievement_events'); hook.record_changes=lambda before,after,store:None
        self.enterContext(patch.dict(sys.modules,{'achievement_events':hook}))
        self.store=purchase['PurchaseStore'](); self.store.path=self.folder/'fixture_state.json'
        # 状态和序列化为测试边界；实际_commit/_replace/临时文件/fsync原样执行。
        self.store.state=types.SimpleNamespace(_social_revision=0,children={'skills':{'request_ids':[]}},
            achievements={},story_opening={'quest':1871,'bits':2,'receipts':['fixture-prior-receipt']},
            travel={'pending':None,'instance':{'phase':'active'}},powers={0:[1,1]},
            wallets={'fixture':37},items=['fixture-item'],equipped=['fixture-equipment'])
        self.store.social_revision=0; self.store._noop_commit_eligible=False
        self.store._serialize=lambda state:json.dumps(vars(state),ensure_ascii=False,sort_keys=True).encode()
        raw=self.store._serialize(self.store.state); self.store.path.write_bytes(raw)
        self.store.persisted_sha256=hashlib.sha256(raw).hexdigest(); self.store.wall_clock=lambda:1700000000.
        self.clock=types.SimpleNamespace(now=100.)
        slots={slot for speech in STAGE['speeches'] for _,slot,_ in speech}
        self.world=types.SimpleNamespace(points={str(s):{'actor':(2<<48)+s} for s in slots},
            visible={(2<<48)+s for s in slots},talking='fixture-talking')
        self.dungeon=types.SimpleNamespace(store=self.store,clock=lambda:self.clock.now,c=types.SimpleNamespace(npcs=self.world))
        self.event=self.make_event()

    def make_event(self):
        event=Trial(self.dungeon,types.SimpleNamespace(quest=1871,event=15004,done=7))
        event.tracks={}  # 本切片隔离路线/视野；不声称完整场景或网络发送验证。
        return event

    def prepare_tail(self):
        self.assertEqual(cues(self.event.poll()),[115162]); self.assertEqual(self.event.next_line,105.)
        self.clock.now=self.event.next_line
        self.assertEqual(cues(self.event.poll()),[115196]); self.assertEqual(self.event.next_line,107.5)
        self.clock.now=self.event.next_line
        self.assertEqual((len(self.event.lines),self.event.step),(1,2))

    def tail_packets(self):
        actor=self.world.points['112']['actor']
        return [self.event.cue(115185,actor),wire['build_unit_dead'](actor,timestamp=1700000000)]

    def observe(self):
        return dict(step=self.event.step,next_line=self.event.next_line,after_stab=self.event.after_stab,
            pending=[dict(duration=t,packets=[p.hex() for p in ps]) for t,ps in self.event.lines],
            disk_sha256=hashlib.sha256(self.store.path.read_bytes()).hexdigest())

    def test_atomic_failure_retains_tail_and_retry_emits_exactly_once(self):
        self.prepare_tail(); original=copy.deepcopy(self.store.state); identity=self.store.state
        raw=self.store.path.read_bytes(); before=self.observe()
        with patch.object(legacy,'atomic_replace',side_effect=OSError('1871 assassination atomic failure')) as failed:
            with self.assertRaisesRegex(OSError,'1871 assassination atomic failure'):self.event.poll()
            failed.assert_called_once()
        failure=self.observe()
        self.assertIs(self.store.state,identity); self.assertEqual(self.store.state,original)
        self.assertEqual(self.store.path.read_bytes(),raw); self.assertEqual(list(self.folder.glob('*.tmp')),[])
        self.clock.now=max(self.clock.now,self.event.after_stab)
        with patch.object(legacy,'atomic_replace',wraps=legacy.atomic_replace) as saved:retry=self.event.poll()
        record=dict(mode=MODE,before=before,after_failure=failure,retry=self.observe(),retry_cues=cues(retry),
            retry_packet_ids=[struct.unpack_from('>I',p,4)[0] for p in retry],retry_replace_calls=saved.call_count,
            disk_and_full_state_unchanged_on_failure=True,fixture_serialization_only=True,session_created=False)
        (OUT/'failure_retry_observation.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+chr(10),encoding='utf8')
        self.assertEqual(failure,before,'failed commit consumed unsent assassination tail')
        self.assertEqual(retry,self.tail_packets()); saved.assert_called_once()
        expected=copy.deepcopy(original); expected.story_opening['bits']=3
        self.assertEqual(self.store.state,expected); self.assertEqual(self.event.step,3)
        self.assertEqual(self.event.poll(),[])

    def test_no_commit_until_last_line_is_due(self):
        with patch.object(self.store,'_commit',wraps=self.store._commit) as commit:
            self.prepare_tail(); self.clock.now=107.499
            self.assertEqual(self.event.poll(),[]); self.assertEqual((self.event.step,len(self.event.lines)),(2,1))
            commit.assert_not_called()

    def test_success_commits_pending_tail_then_emits_and_waits_two_seconds(self):
        self.prepare_tail(); seen=[]; commit=self.store._commit
        def observe_commit(state):
            seen.append((len(self.event.lines),self.event.next_line,self.event.after_stab)); return commit(state)
        with patch.object(self.store,'_commit',side_effect=observe_commit) as saved:
            result=self.event.poll(); saved.assert_called_once()
        self.assertEqual(seen,[(1,107.5,0)]); self.assertEqual(result,self.tail_packets())
        self.assertEqual((self.event.step,self.event.next_line,self.event.after_stab),(3,0,109.5))
        self.clock.now=109.499; self.assertEqual(self.event.poll(),[])
        self.clock.now=109.5; self.assertEqual(cues(self.event.poll()),[115206]); self.assertEqual(self.event.step,3)

    def test_two_failures_keep_tail_until_single_successful_replace(self):
        self.prepare_tail(); before=self.observe()
        with patch.object(legacy,'atomic_replace',side_effect=OSError('tail commit failure')) as failed:
            for _ in range(2):
                with self.assertRaisesRegex(OSError,'tail commit failure'):self.event.poll()
                self.assertEqual(self.observe(),before)
            self.assertEqual(failed.call_count,2)
        with patch.object(legacy,'atomic_replace',wraps=legacy.atomic_replace) as saved:
            self.assertEqual(self.event.poll(),self.tail_packets()); self.assertEqual(self.event.poll(),[])
            saved.assert_called_once()

    def test_delayed_retry_times_gate_from_actual_tail_emission(self):
        self.prepare_tail()
        with patch.object(legacy,'atomic_replace',side_effect=OSError('late retry failure')):
            with self.assertRaises(OSError):self.event.poll()
        self.clock.now=117.5; self.assertEqual(self.event.poll(),self.tail_packets())
        self.assertEqual(self.event.after_stab,119.5)
        self.clock.now=119.499; self.assertEqual(self.event.poll(),[])
        self.clock.now=119.5; self.assertEqual(cues(self.event.poll()),[115206])

    def test_temporary_json_stays_step2_on_failure_and_step3_after_retry(self):
        self.prepare_tail()
        with patch.object(legacy,'atomic_replace',side_effect=OSError('cold fixture failure')):
            with self.assertRaises(OSError):self.event.poll()
        self.assertEqual(json.loads(self.store.path.read_bytes())['story_opening']['bits'],2)
        restarted=self.make_event(); self.assertEqual(restarted.step,2)
        self.assertEqual(cues(restarted.poll()),[115162])
        self.assertEqual(self.event.poll(),self.tail_packets())
        self.assertEqual(json.loads(self.store.path.read_bytes())['story_opening']['bits'],3)
        restarted=self.make_event(); self.assertEqual(restarted.step,3)
        self.assertEqual(cues(restarted.poll()),[115206])

    def test_pending_travel_preserves_tail_without_commit(self):
        self.prepare_tail(); self.store.state.travel['pending']={'fixture':True}; before=self.observe()
        with patch.object(self.store,'_commit',wraps=self.store._commit) as commit:
            self.assertEqual(self.event.poll(),[]); commit.assert_not_called()
        self.assertEqual(self.observe(),before)


class SourceTests(unittest.TestCase):
    def test_original_table_and_single_sfc_frame_bind_tail(self):
        evidence=json.loads((WORK/'source_evidence.json').read_text('utf8'))
        with Path(evidence['table']['path']).open('rb') as stream:
            for row in evidence['table']['ranges']:
                stream.seek(row['offset']); raw=stream.read(row['size'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                self.assertEqual(raw,(WORK/('original_'+row['label']+'.xml')).read_bytes())
        parent=ET.fromstring((WORK/'original_parent1922.xml').read_bytes().replace(b'[XlsProp]',b'XlsProp'))
        self.assertEqual([int(c.attrib['nID']) for c in parent.findall('./vecQiaoduan/vecQiaoduan')],[1870,1871,1880])
        request=ET.fromstring((WORK/'original_request0.xml').read_bytes())
        self.assertEqual((request.attrib['requestIndex'],request.attrib['dwGoalParam1']),('0','15004'))
        sfc=evidence['sfc']
        with Path(sfc['path']).open('rb') as stream:
            stream.seek(sfc['compressed_prefix_offset']); length=struct.unpack('<I',stream.read(4))[0]
            self.assertEqual(length,sfc['compressed_size']); compressed=stream.read(length)
        self.assertEqual(hashlib.sha256(compressed).hexdigest(),sfc['compressed_sha256'])
        self.assertEqual(compressed,(WORK/'original_event15004.zstd').read_bytes())
        raw=zstd.ZstdDecompressor().decompress(compressed,max_length=65536)
        self.assertEqual(raw,(WORK/'original_event15004.lua').read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(),sfc['uncompressed_sha256'])
        for cue,yell in ((115162,103020),(115196,103026),(115185,103042)):
            self.assertRegex(raw.decode('utf8'),rf'(?s)EventFunc_{cue}\s*=\s*function.*?NPCQuestYell\(param1,\s*{yell}\)')
        self.assertEqual(STAGE['speeches'][1],[[115162,107,5],[115196,391,2.5],[115185,112,2]])

    def test_exact_patch_preserves_parent_frozen_files_and_six_orders(self):
        m=json.loads((WORK/'exact_edits.json').read_text('utf8'))
        before=(WORK/'baseline/story_jiangfeng.py').read_bytes(); after=(WORK/'candidate/story_jiangfeng.py').read_bytes()
        self.assertEqual(hashlib.sha256(before).hexdigest(),m['baseline_sha256'])
        self.assertEqual(hashlib.sha256(after).hexdigest(),m['candidate_sha256'])
        self.assertEqual(before.count(m['old'].encode()),1)
        self.assertEqual(after,before.replace(m['old'].encode(),m['new'].encode(),1))
        self.assertEqual(after.replace(m['new'].encode(),m['old'].encode(),1),before)
        split=before.index(b'class JiangfengTrial'); self.assertEqual(before[:split],after[:split])
        self.assertEqual((before.count(b'\r\n'),after.count(b'\r\n')),(0,0))
        ordinary=json.loads((ROOT/'tmp/story_shenwei_1871_dialogue_recovery/exact_edits.json').read_text('utf8'))
        walk=json.loads((ROOT/'tmp/story_shenwei_1921_walk_recovery/exact_edits.json').read_text('utf8'))
        original=(ROOT/'tmp/story_shenwei_1871_dialogue_recovery/baseline/story_jiangfeng.py').read_bytes()
        for order in itertools.permutations([ordinary,walk,m]):
            composed=original
            for edit in order:
                self.assertEqual(composed.count(edit['old'].encode()),1)
                composed=composed.replace(edit['old'].encode(),edit['new'].encode(),1)
            self.assertEqual(composed,after)
        expected,absent=('old','new') if MODE=='baseline' else ('new','old')
        self.assertEqual(SELECTED.read_bytes().count(m[expected].encode()),1)
        self.assertEqual(SELECTED.read_bytes().count(m[absent].encode()),0)
        for name,want in json.loads((WORK/'prior_frozen_manifest.json').read_text('utf8')).items():
            data=(ROOT/name).read_bytes()
            self.assertEqual(dict(size=len(data),sha256=hashlib.sha256(data).hexdigest()),want,name)


if __name__=='__main__':unittest.main()
