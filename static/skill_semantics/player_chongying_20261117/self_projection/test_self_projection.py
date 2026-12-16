"""原冲盈自身请求：来源门禁、公共Skills与副本真实Entry/Store。"""
import copy,struct,unittest
from types import SimpleNamespace
from unittest.mock import patch
from static.skill_semantics import test_career_driver_parent as fixture
from native_zhenwu_self_request import CHONGYING,POLICY,project,owns
from skill_protocol import decode_cast_request


class SelfProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.DriverParentTests.setUpClass()
        cls.profile=fixture.DriverParentTests.profile

    def ready(self):return fixture.DriverParentTests.ready(self)

    def test_selected_boss_arms_self_without_boss_context_or_resource_consumption(self):
        f,r,e=self.ready();before=copy.deepcopy(f.effect.powers);hp=r.boss['hp']
        raw=fixture.chongying_request(901,r.boss['actor'],e.actor)
        self.assertIsNone(r.preflight(0x172,raw))
        request=r.casts[(CHONGYING,901)]['request']
        self.assertEqual(request['observed_selected_target_id'],r.boss['actor'])
        self.assertEqual(request['selected_target_id'],0)
        self.assertEqual(request['effective_target_policy'],POLICY)
        context=e.authority('snapshot',dict(spell=CHONGYING,flow=901,target=0))
        self.assertIsNone(context['target']);self.assertFalse(context['target_is_boss'])
        self.assertNotIn('target_powers',context)
        r.accepted(f.skills.handle_request(0x172,raw))
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertIn('chongying_armed',e.state['career_semantics']['0']['statuses'])
        self.assertEqual(f.effect.powers[10],before[10]);self.assertEqual(r.boss['hp'],hp)

    def test_foreign_selected_npc_is_removed_before_shared_target_gate(self):
        f,r,e=self.ready();raw=fixture.chongying_request(902,0x2000000000042,e.actor)
        def reject(*args):raise AssertionError('自身武功不应查询共享敌方目标')
        with patch.object(r,'shared_npc',SimpleNamespace(target=reject,closed=True,ready=False)):
            self.assertIsNone(r.preflight(0x172,raw))
        self.assertEqual(r.casts[(CHONGYING,902)]['request']['selected_target_id'],0)

    def test_self_snapshot_never_acquires_shared_enemy_target(self):
        f,r,e=self.ready();raw=fixture.chongying_request(906,r.boss['actor'],e.actor)
        self.assertIsNone(r.preflight(0x172,raw))
        shared=SimpleNamespace(member=SimpleNamespace(encounter=SimpleNamespace(npc=dict(r.boss,aggro=True))))
        with patch('native_longshou_party_combat.service',return_value=shared),patch(
            'native_longshou_party_combat.entry_target',side_effect=AssertionError('冲盈不能申请共享敌方目标')):
            context=e.authority('snapshot',dict(spell=CHONGYING,flow=906,target=0))
        self.assertIsNone(context['target']);self.assertTrue(context['battle'])

    def test_selected_image_is_only_metadata_in_public_and_dungeon_entry(self):
        for public in (False,True):
            with self.subTest(public=public):
                f,r,e=fixture.DriverParentTests.public(self)if public else self.ready()
                selected=0x1f000000000042;raw=fixture.chongying_request(917,selected,e.actor)
                before=tuple(f.effect.powers[10])
                self.assertIsNone(r.preflight(0x172,raw),f.events[-5:])
                request=r.casts[(CHONGYING,917)]['request']
                self.assertEqual(request['observed_selected_target_id'],selected)
                self.assertEqual(request['selected_target_id'],0)
                self.assertNotIn('image_alias',r.casts[(CHONGYING,917)])
                r.accepted(f.skills.handle_request(0x172,raw))
                self.assertTrue(e.last_result['accepted'],e.last_result)
                self.assertIn('chongying_armed',e.state['career_semantics']['0']['statuses'])
                self.assertEqual(f.effect.powers[10],before)
                self.doCleanups()

    def test_image_boundary_revalidates_original_bytes_and_projection(self):
        from native_career_image_entry import preflight
        f,r,e=self.ready();raw=fixture.chongying_request(918,0x1f000000000042,e.actor)
        request=project(decode_cast_request(raw),raw,e.actor,e)
        malformed=bytearray(raw);malformed[39]=0x33
        with self.assertRaises(ValueError):preflight(r,e,bytes(malformed),request)
        with self.assertRaises(ValueError):preflight(r,e,raw,dict(request,observed_selected_target_id=0))
        with self.assertRaises(ValueError):preflight(r,e,raw,dict(request,selected_target_id=0x1f000000000042))

    def test_original_request_shapes_and_actor_reject_before_store(self):
        f,r,e=self.ready();base=fixture.chongying_request(903,r.boss['actor'],e.actor)
        changes=((28,struct.pack('>I',CHONGYING)),(39,b'\x33'),(16,(e.actor+1).to_bytes(8,'big')))
        before=f.store.path.read_bytes()
        for offset,value in changes:
            raw=bytearray(base);raw[offset:offset+len(value)]=value
            with self.subTest(offset=offset):
                self.assertIsNotNone(r.preflight(0x172,bytes(raw)))
                self.assertNotIn((CHONGYING,903),r.casts)
                self.assertEqual(f.store.path.read_bytes(),before)
        malformed=bytearray(base);malformed[39]=0x33
        f.skills.handle_request(0x172,bytes(malformed))
        self.assertFalse(e.last_result.get('accepted',False));self.assertEqual(f.store.path.read_bytes(),before)

    def test_learned_entry_and_selector_source_are_required(self):
        f,r,e=self.ready();raw=fixture.chongying_request(904,0,e.actor);request=decode_cast_request(raw)
        with patch.object(e,'handles',return_value=False):
            with self.assertRaisesRegex(ValueError,'已学'):project(request,raw,e.actor,e)
        original=e.row(CHONGYING)
        for field,value in(('selection',dict(original['selection'],identity=1)),('behaviorID',181021),
            ('subSkills',dict(values=[18103101])),('logicFunction','0x1')):
            changed=dict(original,**{field:value})
            with self.subTest(field=field),patch.object(e,'row',return_value=changed):
                with self.assertRaisesRegex(ValueError,'来源'):project(request,raw,e.actor,e)
        self.assertFalse(owns(e,dict(request=request),CHONGYING))

    def test_intro_gate_remains_and_failed_store_does_not_arm(self):
        f,r,e=self.ready();raw=fixture.chongying_request(905,r.boss['actor'],e.actor)
        with patch.object(r,'intros',SimpleNamespace(blocked=lambda _:True)):
            self.assertIsNotNone(r.preflight(0x172,raw))
            self.assertNotIn((CHONGYING,905),r.casts)
        before=f.store.path.read_bytes();self.assertIsNone(r.preflight(0x172,raw))
        with patch.object(f.store,'_commit',side_effect=OSError('冲盈真实Store失败')):
            r.accepted(f.skills.handle_request(0x172,raw))
        self.assertFalse(e.last_result['accepted']);self.assertEqual(f.store.path.read_bytes(),before)
        self.assertNotIn('chongying_armed',(e.state or{}).get('career_semantics',{}).get('0',{}).get('statuses',{}))


if __name__=='__main__':unittest.main()
