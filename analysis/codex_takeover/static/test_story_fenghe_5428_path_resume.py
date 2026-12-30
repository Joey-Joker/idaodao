"""5428原路线末端提交恢复：原样AST切片/临时原子文件，不导入Session。"""
import ast,copy,hashlib,math,json,os,struct,sys,tempfile,threading,time,types,unittest
from pathlib import Path
from unittest.mock import patch
from compression import zstd
ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'tmp/story_fenghe_5428_path_resume_20261126'
MODE=os.environ.get('FENGHE_5428_PATH_MODE','baseline')
SUPPORT=ROOT if MODE=='production' else WORK/'inputs'
OUT=Path(os.environ.get('FENGHE_5428_PATH_OUT',str(WORK/'manual_lightweight')))
STAGE=json.loads((WORK/'stage_5428.json').read_text('utf8'))
SLICES=[]


def definitions(path,names,namespace,*,commit_only=False):
    raw=path.read_bytes();tree=ast.parse(raw,filename=str(path));selected=[]
    for name in names:
        found=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name==name or
            isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets)]
        assert len(found)==1,(path,name)
        node=found[0]
        SLICES.append(dict(path=str(path),name=name,start_line=node.lineno,end_line=node.end_lineno,
                           file_sha256=hashlib.sha256(raw).hexdigest()))
        if commit_only:
            node=copy.deepcopy(node)
            node.body=[n for n in node.body if isinstance(n,ast.FunctionDef) and n.name=='_commit']
            assert len(node.body)==1
        selected.append(node)
    exec(compile(ast.Module(body=selected,type_ignores=[]),str(path),'exec'),namespace)
    return namespace


skill=definitions(SUPPORT/'skill_protocol.py',['_u','response'],dict(struct=struct))
items=definitions(SUPPORT/'native_items.py',['response'],dict(struct=struct))
intro=definitions(SUPPORT/'intro_protocol.py',['_int','build_generic_event'],dict(struct=struct,response=skill['response']))
chat=types.ModuleType('native_system_chat');chat.__dict__.update(struct=struct,response=items['response'])
definitions(SUPPORT/'native_system_chat.py',
    ['SYSTEM_NOTICE','SYSTEM_CHAT_NOTICE_TYPE','SYSTEM_CHAT_CHANNEL','_plain_rtf','build_system_chats','build_system_chat'],chat.__dict__)
lf=definitions(SUPPORT/'native_inventory_store.py',['ATOMIC_REPLACE_BACKOFF','_sharing_violation','atomic_replace'],dict(os=os,time=time))
legacy=types.SimpleNamespace(atomic_replace=lf['atomic_replace'])
purchase=definitions(SUPPORT/'native_purchase_store.py',
    ['MAX_BYTES','_FAMILY_JOURNAL','PurchaseError','_read_purchase_bytes','_save_digest','_replace_purchase_bytes','_recover_family_save'],
    dict(copy=copy,hashlib=hashlib,json=json,os=os,tempfile=tempfile,Path=Path,legacy=legacy,purchase_save_guard=threading.RLock()))
definitions(SUPPORT/'native_purchase_store.py',['PurchaseStore'],purchase,commit_only=True)
SELECTED=ROOT/'story_dialogue.py' if MODE=='production' else WORK/MODE/'story_dialogue.py'
packets=types.ModuleType('native_dungeon_packets');packets.__dict__.update(struct=struct,math=math,response=items['response'])
definitions(SUPPORT/'native_dungeon_packets.py',['_int','_unit','_compact_position','_npc_ground_path','build_npc_move','build_npc_walk_speed'],packets.__dict__)
npc=types.ModuleType('npc_protocol');npc.__dict__.update(struct=struct,response=items['response'])
definitions(SUPPORT/'npc_protocol.py',['NPC_LEAVE','_npc_id','build_npc_leave'],npc.__dict__)
scene=definitions(SELECTED,['SceneDialogue','SceneWalk','ScenePath'],dict(copy=copy,build_generic_event=intro['build_generic_event']))
SPEC=types.SimpleNamespace(quest=5428,event=14004,done=35)
Trial=definitions(SUPPORT/'story_hangzhou.py',['HangzhouEncounter','FengheBridge'],
    dict(SceneDialogue=scene['SceneDialogue'],ScenePath=scene['ScenePath'],FENGHE_BRIDGE=SPEC,
         build_system_chat=chat.build_system_chat))['FengheBridge']


def opcode(p):return int.from_bytes(p[4:8],'big')


class PathRecoveryChecks(unittest.TestCase):
    def setUp(self):
        OUT.mkdir(parents=True,exist_ok=True)
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory(prefix='5428_path_',dir=OUT)))
        ach=types.ModuleType('achievement_events');ach.record_changes=lambda before,after,store:None
        duel=types.ModuleType('achievement_duel_store');duel.recover=lambda root:None
        duel.prepare=lambda path,actor,state,victory,*,consume=False:None
        def forbidden(*args):raise AssertionError('duel hook outside path-only check')
        duel.begin=duel.finish=forbidden
        self.enterContext(patch.dict(sys.modules,{'achievement_events':ach,'achievement_duel_store':duel,
            'native_dungeon_packets':packets,'npc_protocol':npc}))

    def make(self,step):
        store=purchase['PurchaseStore']();store.path=self.folder/'fixture.json';store.actor=1
        store.state=types.SimpleNamespace(_social_revision=0,children={'skills':{'request_ids':[]}},achievements={},
            story_opening={'quest':5428,'bits':step,'receipt':['prior-fixture-receipt']},
            travel={'pending':None,'instance':{'phase':'active'}},powers={0:[1,1]},
            wallets={'fixture':37},items=['fixture-item'],equipped=['fixture-equipment'])
        store.social_revision=0;store._noop_commit_eligible=False;store._duel_recovery_enabled=False
        store._serialize=lambda s:json.dumps(vars(s),sort_keys=True).encode()
        raw=store._serialize(store.state);store.path.write_bytes(raw)
        store.persisted_sha256=hashlib.sha256(raw).hexdigest();store.wall_clock=lambda:1700000000.
        clock=types.SimpleNamespace(now=100.)
        x,y,z,layer,*_=STAGE['li_paths'][int(step==34)][0];actor=(2<<48)+9759
        world=types.SimpleNamespace(points={'9759':dict(actor=actor,x=x,y=y,layer=layer)},visible={actor},
            height_details={'9759':dict(z_factor=2)},heights={'9759':round(z/2)},talking='fixture')
        d=types.SimpleNamespace(store=store,clock=lambda:clock.now,c=types.SimpleNamespace(npcs=world))
        return store,clock,self.controller(d)

    def controller(self,d):
        e=Trial.__new__(Trial);scene['SceneDialogue'].__init__(e,d,SPEC)
        e.stage=STAGE;e.shown=None;e.last_panel=None;e.path=scene['ScenePath'](e,'9759')
        return e

    def poll(self,e):
        e.d.c.npcs.visible.add(e.d.c.npcs.points['9759']['actor'])
        def no_combat():self.fail('path check crossed combat boundary')
        return e.poll(no_combat)

    def arrive(self,clock,e):
        route=STAGE['li_paths'][int(e.step==34)];step=e.step;seen=[]
        for _ in range(64):
            seen+=self.poll(e)
            if e.path.leg==len(route):break
            deadlines=[clock.now+0.001]
            if e.path.ready_at is not None:deadlines.append(e.path.ready_at)
            if e.path.jump_at is not None:deadlines.append(e.path.jump_at)
            if e.path.walk is not None:deadlines.append(e.path.walk.arrival)
            clock.now=max(deadlines)
        self.assertEqual(e.path.leg,len(route));self.assertEqual(e.step,step)
        self.assertFalse(e.path.finished);self.assertTrue(any(opcode(p)==7 for p in seen))
        self.assertEqual((e.d.c.npcs.points['9759']['x'],e.d.c.npcs.points['9759']['y']),tuple(route[-1][:2]))
        return seen

    def path_state(self,e):
        return dict(leg=e.path.leg,finished=e.path.finished,ready_at=e.path.ready_at,
                    jump_at=e.path.jump_at,walk_is_none=e.path.walk is None)

    def test_failed_terminal_save_preserves_arrival_and_immediate_retry_without_rewalk(self):
        observations=[]
        for step in (32,34):
            with self.subTest(step=step):
                store,clock,e=self.make(step);route=STAGE['li_paths'][int(step==34)]
                walked=self.arrive(clock,e);live=store.state;before=copy.deepcopy(live)
                raw=store.path.read_bytes();digest=store.persisted_sha256
                with patch.object(legacy,'atomic_replace',side_effect=OSError('5428 terminal atomic failure')) as failed:
                    with self.assertRaisesRegex(OSError,'5428 terminal atomic failure'):self.poll(e)
                    failed.assert_called_once()
                failure=self.path_state(e)
                self.assertIs(store.state,live);self.assertEqual(store.state,before)
                self.assertEqual(store.path.read_bytes(),raw);self.assertEqual(store.persisted_sha256,digest)
                clock.now+=0.25
                with patch.object(legacy,'atomic_replace',wraps=legacy.atomic_replace) as saved:
                    retry=self.poll(e)
                observations.append(dict(mode=MODE,checkpoint=step,failure_path=failure,retry_path=self.path_state(e),
                    retry_step=e.step,retry_replaces=saved.call_count,retry_opcodes=list(map(opcode,retry)),
                    original_walk_opcodes=list(map(opcode,walked)),failed_full_state_and_disk_unchanged=True))
                (OUT/'failure_retry_observation.json').write_text(json.dumps(observations,ensure_ascii=False,indent=2)+chr(10),encoding='utf8')
                self.assertEqual(failure['leg'],len(route),'failed save reset terminal path leg')
                self.assertFalse(failure['finished'],'failed save marked path finished')
                self.assertIsNotNone(failure['ready_at'])
                saved.assert_called_once();self.assertFalse(any(opcode(p) in (7,0xda3,0x597) for p in retry))
                expected=copy.deepcopy(before);expected.story_opening['bits']+=1
                if step==34:expected.travel['instance']['phase']='complete'
                self.assertEqual(store.state,expected);self.assertEqual(e.step,step+1)
                self.assertEqual((e.path.leg,e.path.ready_at,e.path.finished),(1,None,True))

    def test_natural_route_does_not_commit_before_last_arrival(self):
        for step in (32,34):
            with self.subTest(step=step):
                store,clock,e=self.make(step)
                with patch.object(store,'_commit',wraps=store._commit) as commit:
                    self.arrive(clock,e);commit.assert_not_called()
                    self.poll(e);commit.assert_called_once()
                self.assertEqual(e.step,step+1)

    def test_advance_false_callers_keep_successful_terminal_reset_without_commit(self):
        for step in (32,34):
            with self.subTest(step=step):
                store,clock,e=self.make(step);self.arrive(clock,e)
                with patch.object(store,'_commit',wraps=store._commit) as commit:
                    self.assertEqual(e.path.poll(STAGE['li_paths'][int(step==34)],advance=False),[])
                    commit.assert_not_called()
                self.assertEqual((e.path.leg,e.path.ready_at,e.path.finished,e.step),(1,None,True,step))

    def test_failed_checkpoint_can_rebuild_path_and_naturally_complete(self):
        for step in (32,34):
            with self.subTest(step=step):
                store,clock,e=self.make(step);self.arrive(clock,e)
                with patch.object(legacy,'atomic_replace',side_effect=OSError('cold path fixture failure')):
                    with self.assertRaises(OSError):self.poll(e)
                self.assertEqual(json.loads(store.path.read_bytes())['story_opening']['bits'],step)
                resumed=self.controller(e.d);self.arrive(clock,resumed);self.poll(resumed)
                self.assertEqual(resumed.step,step+1)


class SourceChecks(unittest.TestCase):
    def test_patch_is_single_local_hunk_crlf_and_prior_materials_unchanged(self):
        edit=json.loads((WORK/'exact_edits.json').read_text('utf8'))
        b=(WORK/'baseline/story_dialogue.py').read_bytes();c=(WORK/'candidate/story_dialogue.py').read_bytes()
        old=edit['old'].encode();new=edit['new'].encode()
        self.assertEqual(hashlib.sha256(b).hexdigest(),edit['baseline_sha256'])
        self.assertEqual(hashlib.sha256(c).hexdigest(),edit['candidate_sha256'])
        self.assertEqual(b.count(old),1);self.assertEqual(c,b.replace(old,new,1))
        self.assertEqual(b.count(bytes([13,10])),c.count(bytes([13,10])))
        self.assertEqual(c.replace(new,old,1),b)
        for name,want in json.loads((WORK/'prior_frozen_manifest.json').read_text('utf8')).items():
            raw=(ROOT/name).read_bytes();self.assertEqual(dict(size=len(raw),sha256=hashlib.sha256(raw).hexdigest()),want,name)

    def test_original_task_and_single_sfc_frame(self):
        evidence=json.loads((WORK/'source_evidence.json').read_text('utf8'));q=evidence['table'];s=evidence['sfc']
        with Path(q['path']).open('rb') as f:
            f.seek(q['offset']);raw=f.read(q['end_offset']-q['offset'])
        self.assertEqual(hashlib.sha256(raw).hexdigest(),q['sha256'])
        self.assertEqual(raw,(WORK/'original_quest5428.xml').read_bytes())
        self.assertIn(b'QRT_COMPLETE_EVENT',raw);self.assertIn(b'14004',raw)
        with Path(s['archive']).open('rb') as f:
            f.seek(s['archive_offset']);size=struct.unpack('<I',f.read(4))[0];packed=f.read(size)
        self.assertEqual(size,s['compressed_length']);self.assertEqual(hashlib.sha256(packed).hexdigest(),s['compressed_sha256'])
        raw=zstd.ZstdDecompressor().decompress(packed,max_length=65536)
        self.assertEqual(raw,(WORK/'original_event14004.lua').read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(),s['decoded_sha256'])


if __name__=='__main__':unittest.main()
