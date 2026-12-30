"""1872非战斗恢复阴性检查：原样AST切片/临时原子文件，不导入Session。"""
import ast,copy,hashlib,json,os,struct,sys,tempfile,threading,time,types,unittest
from pathlib import Path
from unittest.mock import patch
from compression import zstd
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'tmp/story_shenwei_1872_dialogue_resume_20261126'
MODE=os.environ.get('SHENWEI_1872_MODE','snapshot')
SUPPORT=WORK/'inputs' if MODE=='snapshot' else ROOT
OUT=Path(os.environ.get('SHENWEI_1872_OUT',str(WORK/'manual_lightweight')))
STAGE=json.loads((WORK/'stage_1872.json').read_text('utf8'))
STEPS=(0,8,10,12,19,25)
CUES={0:[12295,285],8:[483],10:[13356,13364],12:[13409,13407],19:[755],25:[12114,1034,10136]}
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
wire=types.ModuleType('static.dungeons.designer_event_protocol')
exec(compile((SUPPORT/'static/dungeons/designer_event_protocol.py').read_bytes(),str(SUPPORT/'static/dungeons/designer_event_protocol.py'),'exec'),wire.__dict__)
lf=definitions(SUPPORT/'native_inventory_store.py',['ATOMIC_REPLACE_BACKOFF','_sharing_violation','atomic_replace'],dict(os=os,time=time))
legacy=types.SimpleNamespace(atomic_replace=lf['atomic_replace'])
purchase=definitions(SUPPORT/'native_purchase_store.py',
    ['MAX_BYTES','_FAMILY_JOURNAL','PurchaseError','_read_purchase_bytes','_save_digest','_replace_purchase_bytes','_recover_family_save'],
    dict(copy=copy,hashlib=hashlib,json=json,os=os,tempfile=tempfile,Path=Path,legacy=legacy,purchase_save_guard=threading.RLock()))
definitions(SUPPORT/'native_purchase_store.py',['PurchaseStore'],purchase,commit_only=True)
scene=definitions(SUPPORT/'story_dialogue.py',['SceneDialogue','SchoolBattle','SceneTracks'],
    dict(copy=copy,build_generic_event=intro['build_generic_event'],build_system_chat=chat.build_system_chat))
Trial=definitions(SUPPORT/'story_shenwei.py',['YangjiaAssault'],dict(SchoolBattle=scene['SchoolBattle']))['YangjiaAssault']


def opcode(p):return int.from_bytes(p[4:8],'big')
def cues(ps):return [struct.unpack_from('>i',p,20)[0] for p in ps if opcode(p)==0x138D]


class DialogueRecoveryChecks(unittest.TestCase):
    def setUp(self):
        OUT.mkdir(parents=True,exist_ok=True)
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory(prefix='1872_slice_',dir=OUT)))
        achievement=types.ModuleType('achievement_events');achievement.record_changes=lambda before,after,store:None
        duel=types.ModuleType('achievement_duel_store')
        duel.recover=lambda root:None;duel.prepare=lambda path,actor,state,victory:None
        def forbidden(*args):raise AssertionError('duel outbox outside noncombat slice')
        duel.begin=duel.finish=forbidden
        self.enterContext(patch.dict(sys.modules,{'achievement_events':achievement,'achievement_duel_store':duel,
            'native_system_chat':chat,'static.dungeons.designer_event_protocol':wire}))

    def make(self,step):
        store=purchase['PurchaseStore']();store.path=self.folder/'fixture.json';store.actor=1
        store.state=types.SimpleNamespace(_social_revision=0,children={'skills':{'request_ids':[]}},achievements={},
            story_opening={'quest':1872,'bits':step,'receipt':['prior-fixture-receipt']},
            travel={'pending':None,'instance':{'phase':'active'}},powers={0:[1,1]},
            wallets={'fixture':37},items=['fixture-item'],equipped=['fixture-equipment'])
        store.social_revision=0;store._noop_commit_eligible=False
        # 完整schema/成就hook是夹具边界；实际_commit、临时文件、fsync、atomic_replace原样执行。
        store._serialize=lambda state:json.dumps(vars(state),ensure_ascii=False,sort_keys=True).encode()
        raw=store._serialize(store.state);store.path.write_bytes(raw)
        store.persisted_sha256=hashlib.sha256(raw).hexdigest();store.wall_clock=lambda:1700000000.
        clock=types.SimpleNamespace(now=100.)
        world=types.SimpleNamespace(points={'422':{'actor':422},'661':{'actor':661}},talking='fixture-talking')
        d=types.SimpleNamespace(store=store,clock=lambda:clock.now,c=types.SimpleNamespace(npcs=world),context={'created':1700000000})
        return store,clock,self.controller(d)

    def controller(self,d):
        e=Trial.__new__(Trial)
        scene['SceneDialogue'].__init__(e,d,types.SimpleNamespace(quest=1872,event=15006,done=26))
        e.stage=STAGE;e.panel=None;e.started={};e.shown=None
        # 真实路线计时公式；只隔离路线位置包，不声称验证视野或完整场景。
        track=scene['SceneTracks'](d,{'389':STAGE['duel_path']});track.poll=lambda elapsed:[]
        e.marches={10:track}
        return e

    def poll(self,e):
        def no_combat():self.fail('noncombat check crossed into combat')
        return e.poll(no_combat)

    def play(self,clock,e):
        step=e.step;packets=self.poll(e)
        for _ in range(4):
            if not e.lines:break
            clock.now=e.next_line;packets+=self.poll(e)
        self.assertEqual((e.lines,e.step),([],step));self.assertEqual(cues(packets),CUES[step])
        self.assertEqual(sum(opcode(p)==0x1343 for p in packets),int(step==10))
        return packets,e.next_line

    def test_failure_retains_state_disk_timer_retry_commits_once_all_six(self):
        rows=[]
        for step in STEPS:
            with self.subTest(step=step):
                store,clock,e=self.make(step);delivered,deadline=self.play(clock,e);clock.now=deadline
                live=store.state;before=copy.deepcopy(live);raw=store.path.read_bytes();digest=store.persisted_sha256;lines=e.lines
                with patch.object(legacy,'atomic_replace',side_effect=OSError('1872 atomic failure')) as failed:
                    with self.assertRaisesRegex(OSError,'1872 atomic failure'):self.poll(e)
                    failed.assert_called_once()
                self.assertIs(store.state,live);self.assertEqual(store.state,before)
                self.assertEqual(store.path.read_bytes(),raw);self.assertEqual(store.persisted_sha256,digest)
                self.assertIs(e.lines,lines);self.assertEqual((e.step,e.lines,e.next_line),(step,[],deadline))
                self.assertEqual(e.d.c.npcs.talking,'fixture-talking');self.assertEqual(list(self.folder.glob('*.tmp')),[])
                clock.now+=0.75
                with patch.object(legacy,'atomic_replace',wraps=legacy.atomic_replace) as saved:
                    retry=self.poll(e);saved.assert_called_once()
                self.assertEqual(cues(retry),[]);self.assertFalse(any(opcode(p)==0x1343 for p in retry))
                expected=copy.deepcopy(before);expected.story_opening['bits']+=1
                if step==25:expected.travel['instance']['phase']='complete'
                self.assertEqual(store.state,expected);self.assertEqual((e.step,e.lines,e.next_line),(step+1,[],0))
                self.assertIsNone(e.d.c.npcs.talking)
                self.assertEqual(json.loads(store.path.read_bytes())['story_opening']['bits'],step+1)
                rows.append(dict(checkpoint=step,deadline=deadline,failed_state_disk_timer_unchanged=True,
                    delivered_cues=cues(delivered),retry_cues=cues(retry),successful_replaces=1,final_step=e.step,
                    final_phase=store.state.travel['instance']['phase'],stopped_before_combat_or_leave=True))
        (OUT/'failure_retry_observation.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+chr(10),encoding='utf8')

    def test_no_commit_before_last_duration_all_six(self):
        for step in STEPS:
            with self.subTest(step=step):
                store,clock,e=self.make(step)
                with patch.object(store,'_commit',wraps=store._commit) as saved:
                    _,deadline=self.play(clock,e);clock.now=deadline-0.001
                    self.assertEqual(self.poll(e),[]);saved.assert_not_called()
                    self.assertEqual((e.step,e.next_line),(step,deadline))

    def test_failed_disk_checkpoint_rebuilds_and_naturally_replays_all_six(self):
        for step in STEPS:
            with self.subTest(step=step):
                store,clock,e=self.make(step);_,deadline=self.play(clock,e);clock.now=deadline
                with patch.object(legacy,'atomic_replace',side_effect=OSError('cold fixture failure')):
                    with self.assertRaises(OSError):self.poll(e)
                # 仅JSON夹具重建；真实冷Session另有只编译未执行代码。
                loaded=json.loads(store.path.read_bytes());self.assertEqual(loaded['story_opening']['bits'],step)
                store.state=types.SimpleNamespace(**loaded);store.state.powers={int(k):v for k,v in loaded['powers'].items()}
                resumed=self.controller(e.d);replay,due=self.play(clock,resumed)
                self.assertEqual(cues(replay),CUES[step]);clock.now=due;self.poll(resumed)
                self.assertEqual(resumed.step,step+1)

    def test_pending_travel_no_consumption_or_commit_all_six(self):
        for step in STEPS:
            with self.subTest(step=step):
                store,clock,e=self.make(step);self.play(clock,e);clock.now=e.next_line;deadline=e.next_line
                store.state.travel['pending']={'fixture':True}
                with patch.object(store,'_commit',wraps=store._commit) as saved:
                    self.assertEqual(self.poll(e),[]);saved.assert_not_called()
                self.assertEqual((e.step,e.lines,e.next_line),(step,[],deadline))


class SourceChecks(unittest.TestCase):
    def test_original_table_parent_child_and_request_ranges(self):
        evidence=json.loads((WORK/'source_evidence.json').read_text('utf8'))
        with Path(evidence['table']['path']).open('rb') as stream:
            for row in evidence['table']['ranges']:
                stream.seek(row['offset']);raw=stream.read(row['size'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                self.assertEqual(raw,(WORK/('original_'+row['label']+'.xml')).read_bytes())
        def parent(q):return ET.fromstring((WORK/f'original_parent{q}.xml').read_bytes().replace(b'[XlsProp]',b'XlsProp'))
        self.assertEqual([int(c.attrib['nID']) for c in parent(1922).findall('./vecQiaoduan/vecQiaoduan')],[1870,1871,1880])
        self.assertEqual([int(c.attrib['nID']) for c in parent(1927).findall('./vecQiaoduan/vecQiaoduan')],[1872,1873])
        child=ET.fromstring((WORK/'original_child1872.xml').read_bytes().replace(b'[XlsProp]',b'XlsProp'))
        self.assertEqual((child.attrib['nID'],child.attrib['miDifficultyLevelId']),('1872','15006'))
        req=ET.fromstring((WORK/'original_request0.xml').read_bytes())
        self.assertEqual((req.attrib['enumGoal'],req.attrib['dwGoalParam1']),('QRT_COMPLETE_EVENT','15006'))
        school=json.loads((WORK/'inputs/static/story_school_openings.json').read_text('utf8'))['2'];p=school['following']
        self.assertEqual(p[p.index(1922):p.index(1927)+1],[1922,1923,1924,1925,1926,1927])

    def test_single_original_sfc_frame_matches_existing_lua(self):
        row=json.loads((WORK/'source_evidence.json').read_text('utf8'))['sfc']
        with Path(row['path']).open('rb') as stream:
            stream.seek(row['compressed_prefix_offset']);size=struct.unpack('<I',stream.read(4))[0]
            self.assertEqual(size,row['compressed_size']);packed=stream.read(size)
        self.assertEqual(hashlib.sha256(packed).hexdigest(),row['compressed_sha256'])
        self.assertEqual(packed,(WORK/'original_event15006.zstd').read_bytes())
        raw=zstd.ZstdDecompressor().decompress(packed,max_length=65536)
        self.assertEqual(raw,(WORK/'original_event15006.lua').read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(),row['uncompressed_sha256'])
        text=raw.decode('utf8');self.assertIn('DEventInstance("INSTANCE.15006")',text)
        for code in {11963,11966,*sum(CUES.values(),[])}:
            self.assertIn(f'[{code}] = ClientFuncTable.shenwei_6_stage01_EventFunc_{code}',text)
        self.assertIn('qs.DgnEventCountdown(10)',text)

    def test_frozen_files_and_existing_commit_before_timer_clear(self):
        for name,want in json.loads((WORK/'prior_frozen_manifest.json').read_text('utf8')).items():
            raw=(ROOT/name).read_bytes();self.assertEqual(dict(size=len(raw),sha256=hashlib.sha256(raw).hexdigest()),want,name)
        tree=ast.parse((SUPPORT/'story_dialogue.py').read_bytes())
        klass=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='SchoolBattle')
        poll=next(n for n in klass.body if isinstance(n,ast.FunctionDef) and n.name=='poll')
        branch=next(n for n in poll.body if isinstance(n,ast.If) and ast.unparse(n.test)=='self.next_line')
        body=[ast.unparse(n) for n in branch.body]
        self.assertLess(body.index('self.advance()'),body.index('self.next_line = 0'))


if __name__=='__main__':unittest.main()
