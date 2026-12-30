"""从龙2622条件补技与当前学习入口定点验证；仅临时角色/隔离Store。"""
from pathlib import Path
import copy
from datetime import datetime
import hashlib
import json
import mmap
import struct
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from static import test_career_session_integration as fixture
from career_profiles import load_profiles
from native_offline_learning import catalog, decorate_profile
from native_purchase_store import PurchaseStore
from native_skill_entries import entry_from_resource
from native_travel_catalog import tables, transfer_location
from skill_protocol import decode_learn_all
import quest_protocol as q
import story_opening as story

SID = 11117001
OUTPUT = ROOT / 'static/story_conglong_2622_skill_source_audit.json'
SOURCE = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
COMMAND = 'E:/Python315/python.exe -B static/test_story_conglong_2622_skill_source.py --write-audit'
INPUTS = ('career_profiles.py', 'career_session.py', 'native_gameplay.py',
          'native_growth_profile.py', 'native_offline_learning.py', 'story_opening.py',
          'static/careers/career_runtime_profiles.json', 'static/careers/career_skill_profiles.json',
          'static/story_quest_rewards.json', 'static/story_modern_careers_route_source_audit.json')


def read_json(relative):
    return json.loads((ROOT / relative).read_text('utf8'))


def runtime_link(relative, text):
    number = next(i for i, line in enumerate((ROOT / relative).read_text('utf8').splitlines(), 1) if text in line)
    return dict(path=(ROOT / relative).as_posix(), line=number,
                markdown=f'[{relative}]({(ROOT / relative).as_posix()}:{number})')


def source_rows():
    previous = read_json('static/story_modern_careers_route_source_audit.json')['quests']
    selected = {}
    with SOURCE.open('rb') as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
        for key in ('2601', '2622'):
            old = previous[key]
            raw = mapped[old['offset']:old['end_offset']]
            assert hashlib.sha256(raw).hexdigest() == old['sha256']
            node = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
            selected[key] = dict(offset=old['offset'], end_offset=old['end_offset'], sha256=old['sha256'],
                attributes=node.attrib,
                completed_prerequisites=[int(x.attrib['v']) for x in node.findall('./dwForwardQuestsIdArray/dwForwardQuestsIdArray')],
                requests=[x.attrib for x in node.findall('./request/request')],
                children=[int(x.attrib['nID']) for x in node.findall('./vecQiaoduan/vecQiaoduan')],
                skill_rewards=[x.attrib for x in node.findall('./regularItemReward/regularItemReward')
                               if x.attrib['enumItemType'] == 'QUEST_REWARD_ITEM_SKILL'])
    return selected


def static_audit():
    profiles = read_json('static/careers/career_runtime_profiles.json')['profiles']
    profile = profiles['10']
    root = next(r for r in profile['resources']['rows'] if r['id'] == SID)
    skill = next(r for c in read_json('static/careers/career_skill_profiles.json')['careers']
                 if c['career_id'] == 10 for r in c['principal_skills'] if r['skill_id'] == SID)
    entry = entry_from_resource(root)
    return dict(schema_version=1, workspace=ROOT.as_posix(), audited_at=datetime.now().astimezone().isoformat(),
        source=dict(path=SOURCE.as_posix(), range_end_semantics='exclusive byte offset',
                    reused_and_rehashed='static/story_modern_careers_route_source_audit.json', quests=source_rows()),
        skill=dict(id=SID, name=skill['name'], acquisition_text=skill['acquisition_text'],
                   acquisition_level=skill['acquisition_level'], mainquest_auto_learn=skill['mainquest_auto_learn'],
                   current_base_profile_has_root=SID in profile['skills'],
                   native_identity=dict(group=entry.group_id, rank=entry.level, skill=entry.skill_id),
                   root_definition=root, current_learning_catalog=catalog()['rows'][SID]),
        current_quest_behavior=dict(quest_2601_reward=story.REWARDS[2601],
            quest_2622_in_rewards=2622 in story.REWARDS,
            quest_2622_in_school_path=2622 in story.SCHOOL_PATHS[10],
            quest_2622_in_known=2622 in story.quest_status(dict(quest=31,since=1760000000,bits=0,receipt=''),1,1760000000)['known'],
            next_after_2601=story.SCHOOL_PATHS[10][story.SCHOOL_PATHS[10].index(2601)+1]),
        runtime_links=[runtime_link('career_profiles.py', "profile=dict(skills[key])"),
            runtime_link('career_session.py', 'self.base_profile=base_profile_for(role)'),
            runtime_link('career_session.py', 'self.active=[Skills('),
            runtime_link('native_gameplay.py', 'class Skills:'),
            runtime_link('native_gameplay.py', 'def update_profile('),
            runtime_link('native_growth_profile.py', 'learned=decorate_profile('),
            runtime_link('native_offline_learning.py', "pending=[i for i in data['rows'].values()if i['family']!='career']"),
            runtime_link('story_opening.py', "for good in reward['goods']:"),
            runtime_link('story_opening.py', "packets.append(quick.c.active[0].learn_packet)")],
        input_snapshots={relative:dict(size_bytes=(ROOT / relative).stat().st_size,
                            sha256=hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()) for relative in INPUTS},
        runtime_observations={},
        findings=dict(current_supported_entry='covered_by_base_career_profile_pregrant',
            normal_entry_missing_reproduced=False,
            original_conditional_auto_accept_commit_implemented=False,
            controlled_missing_live_state_repair_on_2601=False,
            cold_login_reconstructs_root=True,
            decision='不修改生产。标准从龙入口已预授11117001，未复现正常角色缺技；人为移除在线学习状态可暴露条件补学分支缺口，但不能据此声称真实存档缺技。',
            original_semantics='从龙完成2601且CheckSpellHasLearn(11117001)为假时，2622自动接取/自动提交，技能奖励为11117001；无目标、无子桥段。',
            current_semantics='基础职业profile预含11117001；Skills建立学习组、可施放集合及0x187。2601不发此技能，其技能奖励处理要求奖励技能已存在。学习装饰器不为缺失的career根补授。',
            absent_profile_limit='本轮缺技对照只删除临时会话的profile/学习条目，未改基础资源、Store或存档；不等同于发现正常入口可产生的缺技状态。'),
        boundaries=dict(production_files_written=[], shared_route_changed=False, shared_store_changed=False,
            game_started=False, game_restart=False, game_injection=False, real_save_access=False,
            subagents_used=False, combat_replay=False,
            parent_fixture='在隔离Store直接布置2601可提交父任务检查点；不重放26005巡游，不据此声明原事件18586成功。'))


def probe_case(missing):
    fx = fixture.CareerSessionTests()
    fx.setUp()
    try:
        session = fx.session
        role = fx.create(10)
        login_packets = fx.select(session, role)
        def send(mid, payload):
            return session.handle_request(mid, fixture.partner_request(mid, role['actor_id'], payload))
        send(0xd47, struct.pack('>III', 10001, 0, 0))
        store = session.active[2].store
        assert fx.root.resolve() in store.path.resolve().parents
        assert session.active[0].skillbar.root.resolve() == fx.root.resolve()
        def skill_state(current):
            skills = current.active[0]
            return dict(profile=SID in current.profile['skills'], groups=SID in skills.groups,
                        spells=SID in skills.spells,
                        wire=[dict(group=e.group_id, rank=e.level, skill=e.skill_id)
                              for e in decode_learn_all(skills.learn_packet)[1] if e.skill_id == SID])
        observed = dict(initial=skill_state(session),
            initial_187_root_counts=[sum(e.skill_id==SID for e in decode_learn_all(p)[1])
                                     for p in login_packets if fixture.op(p)==0x187])
        path = story.SCHOOL_PATHS[10]
        state = copy.deepcopy(store.state)
        state.story_opening = dict(quest=2601, since=int(session.calendar.force_quick.clock()), bits=0,
            receipt=[f"{'a'*32}.{qid:064x}" for qid in path[:path.index(2601)] if qid in story.PAID])
        store._commit(state)
        target = transfer_location(tables()[1][1038])
        session.travel.story_transfer(1038, target)
        send(0xd47, struct.pack('>III', target['map_id'], 0, 0))
        if missing:
            # 独立内存缺技对照：不修改基础profile资源或任何持久化技能字段。
            profile = copy.deepcopy(session.profile)
            profile['skills'] = [s for s in profile['skills'] if s != SID]
            profile['skill_entries'] = [e for e in profile['skill_entries'] if e['skill_id'] != SID]
            profile['main_slots'] = [s for s in profile['main_slots'] if s != SID]
            session.profile = profile
            session.active[0].update_profile(profile)
        observed['before_commit'] = skill_state(session)
        packets = send(q.COMMIT_REQ, struct.pack('>IBI',2601,0,0))
        observed['commit_results'] = [list(struct.unpack_from('>Ii',p,12)) for p in packets if fixture.op(p)==q.COMMIT_RSP]
        observed['commit_187_root_counts'] = [sum(e.skill_id==SID for e in decode_learn_all(p)[1])
                                              for p in packets if fixture.op(p)==0x187]
        observed['after_commit'] = skill_state(session)
        observed['after_quest'] = store.state.story_opening['quest']
        status = story.quest_status(store.state.story_opening,role['level'],session.calendar.force_quick.clock())
        observed['quest_2601_completed'] = 2601 in status['committed']
        observed['quest_2622_accepted_or_completed'] = 2622 in status['accepted'] | status['committed']
        before_duplicate = store.path.read_bytes()
        duplicate = send(q.COMMIT_REQ,struct.pack('>IBI',2601,0,0))
        observed['duplicate_commit_results'] = [list(struct.unpack_from('>Ii',p,12)) for p in duplicate if fixture.op(p)==q.COMMIT_RSP]
        observed['duplicate_kept_store_bytes'] = store.path.read_bytes() == before_duplicate
        observed['after_duplicate'] = skill_state(session)
        persisted = PurchaseStore(store.path,store.actor,store.policies)
        observed['cold_store_kept_progress'] = persisted.state.story_opening == store.state.story_opening
        cold = fx.fresh()
        fx.login(cold)
        cold_packets = fx.select(cold,role)
        assert fx.root.resolve() in cold.active[2].store.path.resolve().parents
        observed['cold_login'] = skill_state(cold)
        observed['cold_187_root_counts'] = [sum(e.skill_id==SID for e in decode_learn_all(p)[1])
                                            for p in cold_packets if fixture.op(p)==0x187]
        observed['cold_quest'] = cold.active[2].store.state.story_opening['quest']
        observed['standard_base_profile_retained_root'] = SID in session.base_profile['skills']
        return observed
    finally:
        fx.tearDown()


class Conglong2622SkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = static_audit()

    def test_original_auto_accept_commit_reward_and_condition(self):
        source = self.audit['source']['quests']
        row = source['2622']
        self.assertEqual(row['completed_prerequisites'], [2601])
        self.assertEqual(row['attributes']['enCareer'], 'CONGLONG')
        self.assertEqual(row['attributes']['otherCondition'], 'return not CheckSpellHasLearn(11117001)')
        self.assertEqual((row['attributes']['bAutoAccept'], row['attributes']['bAutoCommit']), ('true','true'))
        self.assertEqual(row['requests'], [])
        self.assertEqual(row['children'], [])
        reward, = row['skill_rewards']
        self.assertEqual((reward['dwItemReward'],reward['enumItemType'],reward['nCareer'],reward['nItemRewardCount']),
                         ('11117001','QUEST_REWARD_ITEM_SKILL','CONGLONG','0'))
        self.assertEqual(source['2601']['completed_prerequisites'], [27])
        self.assertNotIn(SID,[int(r['dwItemReward']) for r in source['2601']['skill_rewards']])

    def test_current_root_has_exact_group_rank_and_no_level_gate(self):
        identity = dict(group=SID,rank=1,skill=SID)
        self.assertEqual(self.audit['skill']['native_identity'], identity)
        self.assertTrue(self.audit['skill']['current_base_profile_has_root'])
        self.assertIsNone(self.audit['skill']['acquisition_level'])
        self.assertTrue(self.audit['skill']['mainquest_auto_learn'])
        self.assertEqual(self.audit['skill']['current_learning_catalog']['family'], 'career')

    def test_learning_decorator_preserves_pregrant_but_is_not_2622_repair(self):
        base = load_profiles(1)[10]
        present = decorate_profile(base)
        self.assertIn(SID,present['skills'])
        self.assertIn(SID,present['_offline_learning']['mainquest_compensation_ids'])
        absent = copy.deepcopy(base)
        absent['skills'].remove(SID)
        absent['main_slots'] = [s for s in absent['main_slots'] if s != SID]
        absent_projection = decorate_profile(absent)
        self.assertNotIn(SID,absent_projection['skills'])
        self.assertNotIn(SID,absent_projection['_offline_learning']['added_ids'])
        self.assertFalse(absent_projection['_offline_learning']['quest_state_changed'])
        self.audit['runtime_observations']['decorator'] = dict(standard_profile_has_root=True,
            removed_career_root_is_not_readded=True, quest_state_changed=False)

    def check_case(self, observed, missing):
        identity = [dict(group=SID,rank=1,skill=SID)]
        self.assertEqual(observed['initial'], dict(profile=True,groups=True,spells=True,wire=identity))
        self.assertEqual(observed['initial_187_root_counts'], [1])
        expected = dict(profile=not missing,groups=not missing,spells=not missing,wire=[] if missing else identity)
        self.assertEqual(observed['before_commit'], expected)
        self.assertEqual(observed['commit_results'], [[2601,0]])
        self.assertEqual(observed['commit_187_root_counts'], [0 if missing else 1])
        self.assertEqual(observed['after_commit'], expected)
        self.assertEqual(observed['after_duplicate'], expected)
        self.assertEqual(observed['after_quest'],25331)
        self.assertTrue(observed['quest_2601_completed'])
        self.assertFalse(observed['quest_2622_accepted_or_completed'])
        self.assertEqual(observed['duplicate_commit_results'], [[2601,-1]])
        self.assertTrue(observed['duplicate_kept_store_bytes'])
        self.assertTrue(observed['cold_store_kept_progress'])
        self.assertEqual(observed['cold_login'],dict(profile=True,groups=True,spells=True,wire=identity))
        self.assertEqual(observed['cold_187_root_counts'],[1])
        self.assertEqual(observed['cold_quest'],25331)
        self.assertTrue(observed['standard_base_profile_retained_root'])

    def test_normal_temporary_role_pregrant_commit_duplicate_and_cold_login(self):
        observed = probe_case(False)
        self.check_case(observed,False)
        self.audit['runtime_observations']['normal_temporary_role'] = observed

    def test_controlled_unlearned_live_profile_commit_does_not_repair_cold_login_does(self):
        observed = probe_case(True)
        self.check_case(observed,True)
        self.audit['runtime_observations']['controlled_in_memory_missing'] = observed

    def test_2622_is_not_inserted_into_required_route_or_generic_reward_delivery(self):
        behavior = self.audit['current_quest_behavior']
        self.assertFalse(behavior['quest_2622_in_rewards'])
        self.assertFalse(behavior['quest_2622_in_school_path'])
        self.assertFalse(behavior['quest_2622_in_known'])
        self.assertEqual(behavior['next_after_2601'],25331)
        self.assertNotIn(SID,[g['id'] for g in behavior['quest_2601_reward']['goods'] if g['kind']=='skill'])
        self.assertFalse(self.audit['boundaries']['shared_store_changed'])


if __name__ == '__main__':
    if sys.argv[1:] == ['--write-audit']:
        assert not OUTPUT.exists(), OUTPUT
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(Conglong2622SkillTests)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        if not result.wasSuccessful():
            raise SystemExit(1)
        report = Conglong2622SkillTests.audit
        report['validation'] = dict(command=COMMAND, concrete_testcase='Conglong2622SkillTests',
            tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
            temporary_role_cases=2, real_game_runs=0)
        for relative,snapshot in report['input_snapshots'].items():
            assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == snapshot['sha256'], relative
        with OUTPUT.open('x',encoding='utf8',newline='\n') as file:
            file.write(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print('audit:',OUTPUT)
    else:
        unittest.main()
