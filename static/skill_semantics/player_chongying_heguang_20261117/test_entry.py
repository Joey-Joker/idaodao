"""实际冲盈→和光玩家入口；正确行为应接受，当前拒绝作为失败保留。"""
import copy,hashlib,unittest
from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request,CHONGYING
from native_player_combat_skills import HEGUANG


class ChongyingHeguangEntryTests(unittest.TestCase):
    def setUp(self):
        self.observation={}
        self.x=fixture.PlayerCombatSessionTests();self.x.setUp();self.addCleanup(self.x.doCleanups)

    def test_armed_heguang_accepts_actual_duel_target_and_consumes_three_yang(self):
        x=self.x
        def full_yang():
            x.a.effect.powers[10]=(3,x.a.effect.powers[10][1])
            x.a.c.fashion_youyu.publish_current()
        x.a.call(full_yang);x.duel()
        raw_arm=arm_request(601,x.b.role['actor_id'],x.a.role['actor_id'])
        x.a.dispatch(raw_arm);x.flush(3)
        self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts[(CHONGYING,601)]['charged']))
        before_a=x.a.state();before_b=x.b.state()
        before_armed=copy.deepcopy(before_a['entry']['career_semantics']['0']['statuses']['chongying_armed'])
        self.assertEqual(before_a['powers'][10][0],3)
        event_index=len(x.a.events);raw,replies=x.cast(602);x.flush(3)
        after_a=x.a.state();after_b=x.b.state()
        cast=x.a.call(lambda:x.a.c.world_mobs.casts.get((HEGUANG,602)))
        after_armed=copy.deepcopy(after_a['entry']['career_semantics']['0']['statuses'].get('chongying_armed'))
        self.observation=dict(
            arm_request_hex=raw_arm.hex(),heguang_request_hex=raw.hex(),
            arm_charged=True,heguang_cast_present=cast is not None,
            heguang_charged=bool(cast and cast['charged']),
            events=copy.deepcopy(x.a.events[event_index:]),
            immediate_reply_opcodes=[int.from_bytes(p[4:8],'big')for p in replies],
            yang_before=before_a['powers'][10],yang_after=after_a['powers'][10],
            armed_before=before_armed,armed_after=after_armed,
            source_hp_before=before_a['hp'],source_hp_after=after_a['hp'],
            target_hp_before=before_b['hp'],target_hp_after=after_b['hp'],
            source_cooldowns_before=before_a['cooldowns'],source_cooldowns_after=after_a['cooldowns'],
            source_store_sha_before=hashlib.sha256(before_a['file']).hexdigest(),
            source_store_sha_after=hashlib.sha256(after_a['file']).hexdigest(),
            target_store_sha_before=hashlib.sha256(before_b['file']).hexdigest(),
            target_store_sha_after=hashlib.sha256(after_b['file']).hexdigest(),
            unchanged=dict(yang=before_a['powers'][10]==after_a['powers'][10],armed=before_armed==after_armed,
                source_hp=before_a['hp']==after_a['hp'],target_hp=before_b['hp']==after_b['hp'],
                source_cooldowns=before_a['cooldowns']==after_a['cooldowns'],
                source_all_powers=before_a['powers']==after_a['powers'],
                source_entry=before_a['entry']==after_a['entry'],
                source_store=before_a['file']==after_a['file'],target_store=before_b['file']==after_b['file']),
            player_jobs=[dict(key=j.request.key,status=j.status,target_committed=j.target_committed)
                for j in x.service.transfers.jobs.values()])
        # 期待描述要求的入口行为；拒绝不能记为测试通过。
        self.assertTrue(cast and cast['charged'],self.observation['events'])
        self.assertEqual(after_a['powers'][10][0],0)
        self.assertIsNone(after_armed)


if __name__=='__main__':unittest.main()
