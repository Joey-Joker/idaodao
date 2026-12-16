"""实际公共场景登录、原诀要选择及付费守中验证阵法创建时间契约。"""
import struct,unittest
from unittest.mock import patch
from static.skill_semantics import test_player_combat_session as fixture
from native_career_team_effects import snapshot
from knack_state import catalog
from knack_protocol import _name


class PublicZhenwuArraySessionTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.PlayerCombatSessionTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.a=self.f.a
        self.a.call(lambda:setattr(self.a.c.active[1].power4,'clock',lambda:self.f.now))

    def test_original_knack_and_paid_shouzhong_publish_created_then_revoke_when_charge_ends(self):
        group=18109701
        choices=[(slot,row['iKnackID'])for slot in range(6)for row in catalog().options(0,slot)
                 if row['iSkillDecoID']==group]
        self.assertEqual(len(choices),1);slot,knack=choices[0]
        self.a.request(0x196f,b'\0'+_name('守中公开场景验收'))
        page=self.a.call(lambda:len(self.a.store.state.cultivation['knack']['pages'])-1)
        self.a.request(0x1967,struct.pack('>B',page))
        self.a.request(0x196d,struct.pack('>Bi',slot,knack));self.f.flush(2)
        self.assertTrue(self.a.call(lambda:group in self.a.c.profile['_knack_deco_groups']))
        self.assertTrue(self.a.call(lambda:group in self.a.c.profile['deco_ids']))
        b=self.f.b
        self.a.call(lambda:self.a.c.team.registry.create(self.a.c.team.lease))
        invitation=self.a.call(lambda:self.a.c.team.invite(b.e.actor))
        b.call(lambda:b.c.team.answer(invitation,True))
        point=self.a.x;b.x=point+800;self.f.advance(.05)
        def drain():
            maximum=b.effect.powers[3][1];b.effect.powers[3]=(20,maximum)
            return maximum
        maximum=b.call(drain)
        from skill_support import build_cast_failure
        from native_buff_protocol import build_buff_add,build_buff_remove
        actor=self.a.e.actor
        second=fixture.skill_request(18109901,92,0,actor=self.a.e.actor,direction=0.)
        self.assertIn(build_cast_failure(18109901,92),self.a.dispatch(second))
        created=self.f.now
        start=fixture.skill_request(18109501,91,0,actor=actor,direction=0.)
        with patch.object(self.a.store,'_commit',side_effect=OSError('蓄力起手写入失败')):
            self.assertIn(build_cast_failure(18109501,91),self.a.dispatch(start))
        self.assertFalse(self.a.call(lambda:self.a.e.state is not None and self.a.e._buff(self.a.e.state,actor,181501,self.f.now)))
        at=len(self.f.sent[actor]);opening=self.a.dispatch(start)
        def published_buffs():
            owner=self.a.c.fashion_youyu
            published=owner.manager.snapshots[owner.tx.lease.token]
            return set(published.state['buffs'][str(actor)])
        self.assertIn('181501',self.a.call(published_buffs))
        self.f.flush(2)
        self.assertTrue(self.a.call(lambda:self.a.c.active[0].entry_skills.last_result['accepted']))
        cast=self.a.call(lambda:dict(self.a.c.world_mobs.casts[(18109501,91)]))
        self.assertTrue(cast['charged']);self.assertEqual(cast['created'],created)
        aura=self.a.call(lambda:dict(self.a.e.state['buffs'][str(actor)]['181501']))
        self.assertEqual((aura['source'],aura['group'],aura['until']),(actor,181501,created+10))
        add=build_buff_add(actor,181501,actor,aura['serial'],10000)
        self.assertEqual((opening+self.f.sent[actor][at:]).count(add),1)
        remove=build_buff_remove(actor,181501,aura['serial'])
        published=self.a.call(lambda:snapshot(self.a.c,self.a.terrain))
        sources=[s for s in published['sources']if s['root']==18109501]
        self.assertEqual(len(sources),1);self.assertEqual(sources[0]['created'],created)
        self.assertEqual(sources[0]['until'],created+10)
        self.assertEqual(sources[0]['radius'],800)
        self.a.x=point-1200
        sample=b.sample
        with patch.object(b,'sample',side_effect=lambda:sample(height=300)):
            self.f.advance(1.1)
        restored=(20+maximum//10,maximum)
        self.assertEqual(b.state()['powers'][3],restored)
        from native_dungeon_packets import build_unit_powers
        self.assertEqual(self.f.sent[b.e.actor].count(build_unit_powers(b.e.actor,powers={3:restored})),1)
        def set_aura_cast(key):
            self.a.e.state['buffs'][str(actor)]['181501']['shouzhong_cast']=key
        self.f.advance(created+2.999-self.f.now)
        self.assertIn(build_cast_failure(18109901,92),self.a.dispatch(second))
        self.f.advance(created+3-self.f.now)
        final_dingli=b.state()['powers'][3]
        self.assertEqual(final_dingli,(20+2*(maximum//10),maximum))
        self.a.call(lambda:set_aura_cast('18109501:0:0'))
        self.assertIn(build_cast_failure(18109901,92),self.a.dispatch(second))
        self.a.call(lambda:set_aura_cast(aura['shouzhong_cast']))
        before=self.a.state()
        with patch.object(self.a.store,'_commit',side_effect=OSError('提前蓄满写入失败')):
            failed=self.a.dispatch(second)
            self.assertIn(build_cast_failure(18109901,92),failed)
            self.assertNotIn(remove,failed)
        self.assertEqual(self.a.state(),before)
        at=len(self.f.sent[self.a.e.actor])
        reply=self.a.dispatch(second)
        buffs=self.a.call(published_buffs)
        self.assertNotIn('181501',buffs)
        self.assertIn('181503',buffs)
        self.f.flush(2)
        result=self.a.call(lambda:dict(self.a.c.active[0].entry_skills.last_result))
        self.assertTrue(result['accepted'],result)
        self.assertEqual((result['spell'],result['flow']),(18109501,92))
        frames=reply+self.f.sent[self.a.e.actor][at:]
        self.assertEqual(frames.count(remove),1)
        routines=[]
        from native_dungeon_packets import _cast_layout
        from skill_behavior_protocol import BEHAVIOR_ID
        for packet in frames:
            if packet[8:12]!=struct.pack('>I',0x15f) or len(packet)<38:continue
            flow,routine=struct.unpack_from('>HH',packet,33+8*packet[32])
            if flow!=92:continue
            targets,_,_,tags=_cast_layout(packet)
            routines.append((int.from_bytes(packet[12:16],'big'),routine))
            self.assertEqual(targets,[])
            self.assertNotIn(BEHAVIOR_ID,tags)
        self.assertEqual(routines,[(18109901,1),(18109901,0x101)])
        after=self.a.state()
        ready=after['entry']['buffs'][str(actor)]['181503']
        self.assertEqual(ready['shouzhong_cast'],aura['shouzhong_cast'])
        self.assertEqual(frames.count(build_buff_add(actor,181503,actor,ready['serial'],20000)),1)
        self.assertEqual(after['cooldowns'],before['cooldowns'])
        self.assertEqual(after['powers'],before['powers'])
        self.assertEqual(self.a.dispatch(second),[])
        root=fixture.skill_request(18109501,92,0,actor=self.a.e.actor,direction=0.)
        self.assertEqual(self.a.dispatch(root),[])
        late=fixture.skill_request(18109901,93,0,actor=self.a.e.actor,direction=0.)
        self.assertIn(build_cast_failure(18109901,93),self.a.dispatch(late))
        self.assertEqual(self.a.state(),after)
        published=self.a.call(lambda:snapshot(self.a.c,self.a.terrain))
        self.assertFalse(any(s['root']==18109501 for s in published['sources']))
        self.f.advance(1)
        self.assertEqual(b.state()['powers'][3],final_dingli)


if __name__=='__main__':unittest.main()
