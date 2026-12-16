"""实际道生玩家入口；合法切磋施放应接受，当前根拒绝保留为红测。"""
import copy,hashlib,pickle,unittest
from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request as skill_request

DAOSHENG=18105001


class DaoshengEntryTests(unittest.TestCase):
    def setUp(self):
        self.observation={}
        self.x=fixture.PlayerCombatSessionTests();self.x.setUp();self.addCleanup(self.x.doCleanups)

    def test_original_daosheng_accepts_actual_duel_target(self):
        x=self.x;x.duel()
        self.assertTrue(x.a.call(lambda:DAOSHENG in x.a.c.profile['skills']))
        before_a=x.a.state();before_b=x.b.state()
        before_identity=x.a.call(lambda:(x.a.e.generation,x.a.e.serial,x.a.e.cancellation_serial,
            x.a.e.interruption_serial,pickle.dumps((x.a.e.pending,x.a.e.issued),protocol=5)))
        event_index=len(x.a.events)
        raw=skill_request(DAOSHENG,701,x.b.role['actor_id'],actor=x.a.role['actor_id'],direction=0.)
        replies=x.a.dispatch(raw);x.flush(3)
        after_a=x.a.state();after_b=x.b.state()
        after_identity=x.a.call(lambda:(x.a.e.generation,x.a.e.serial,x.a.e.cancellation_serial,
            x.a.e.interruption_serial,pickle.dumps((x.a.e.pending,x.a.e.issued),protocol=5)))
        cast=x.a.call(lambda:x.a.c.world_mobs.casts.get((DAOSHENG,701)))
        self.observation=dict(
            request_hex=raw.hex(),source_actor=x.a.role['actor_id'],target_actor=x.b.role['actor_id'],
            original_root=DAOSHENG,flow=701,learned=True,original_duel_accepted=True,
            cast_present=cast is not None,cast_charged=bool(cast and cast['charged']),
            events=copy.deepcopy(x.a.events[event_index:]),
            immediate_reply_opcodes=[int.from_bytes(p[4:8],'big')for p in replies],
            source_powers_before=before_a['powers'],source_powers_after=after_a['powers'],
            target_powers_before=before_b['powers'],target_powers_after=after_b['powers'],
            source_hp_before=before_a['hp'],source_hp_after=after_a['hp'],
            target_hp_before=before_b['hp'],target_hp_after=after_b['hp'],
            source_cooldowns_before=before_a['cooldowns'],source_cooldowns_after=after_a['cooldowns'],
            source_store_sha_before=hashlib.sha256(before_a['file']).hexdigest(),
            source_store_sha_after=hashlib.sha256(after_a['file']).hexdigest(),
            target_store_sha_before=hashlib.sha256(before_b['file']).hexdigest(),
            target_store_sha_after=hashlib.sha256(after_b['file']).hexdigest(),
            source_entry_sha_before=hashlib.sha256(pickle.dumps(before_a['entry'],protocol=5)).hexdigest(),
            source_entry_sha_after=hashlib.sha256(pickle.dumps(after_a['entry'],protocol=5)).hexdigest(),
            unchanged=dict(source_all_powers=before_a['powers']==after_a['powers'],
                target_all_powers=before_b['powers']==after_b['powers'],
                source_hp=before_a['hp']==after_a['hp'],target_hp=before_b['hp']==after_b['hp'],
                source_cooldowns=before_a['cooldowns']==after_a['cooldowns'],
                source_entry=before_a['entry']==after_a['entry'],target_entry=before_b['entry']==after_b['entry'],
                source_entry_identity_and_phases=before_identity==after_identity,
                source_store=before_a['file']==after_a['file'],target_store=before_b['file']==after_b['file']),
            player_jobs=[dict(key=j.request.key,status=j.status,target_committed=j.target_committed)
                for j in x.service.transfers.jobs.values()])
        # 目标是合法技能接受；原样拒绝的观察不能算实现通过。
        self.assertTrue(cast and cast['charged'],self.observation['events'])


if __name__=='__main__':unittest.main()
