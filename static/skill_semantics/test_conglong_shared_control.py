"""从龙格反控制使用真实共享NPC注册和同一控制提交路径。"""
import copy,unittest

from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase,skill_request,content,MAP


class ConglongSharedControlTests(LongshouPartyCase):
    career_pair=(0,10)

    def test_paid_guard_real_shared_attack_then_counter_once_at1000(self):
        self.enter_pair()
        row=content(MAP)['bosses'][0]['position']
        target=self.a.call(lambda:self.a.c.dungeon.boss['actor'])
        self.b.call(lambda:self.b.effect.powers.update({9:(0,100)}))
        raw=skill_request(11131001,1961,target,actor=self.b.e.actor)
        self.record(self.b,self.b.dispatch(raw))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        self.advance(.9)
        hp=self.b.call(lambda:self.b.store.state.powers[0])
        self.record(self.b,self.b.at(row['x']-150,row['y'],row['layer']))
        self.flush(6)
        self.assertEqual(self.b.call(lambda:self.b.store.state.powers[0]),hp)
        self.assertEqual(self.b.call(lambda:self.b.effect.powers[9][0]),10)
        statuses=self.b.call(lambda:copy.deepcopy(self.b.e.state['career_semantics']['10']['statuses']))
        self.assertIn('guard_counter',statuses)
        self.assertEqual(statuses['guard']['gained'],10)
        incoming=[d for event,d in self.b.events if event=='shared_xiejin_incoming_committed']
        self.assertEqual(len(incoming),1,self.b.events[-15:])
        cd=self.b.call(lambda:self.b.c.dungeon.cooldowns[11131001])
        boss=self.a.dungeon_state()['boss'];x,y,_,layer=boss['physical']
        self.record(self.b,self.b.at(x-1001,y,layer))
        raw=skill_request(11131001,1962,target,actor=self.b.e.actor)
        self.record(self.b,self.b.dispatch(raw))
        self.assertFalse(self.b.call(lambda:self.b.e.last_result['accepted']))
        self.assertIn('guard_counter',self.b.call(lambda:self.b.e.state['career_semantics']['10']['statuses']))
        self.record(self.b,self.b.at(x-1000,y,layer))
        before=self.a.dungeon_state()['boss']['hp']
        self.record(self.b,self.b.dispatch(raw))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        self.advance(.8);self.flush(6)
        after=self.a.dungeon_state()['boss']
        self.assertLess(after['hp'][0],before[0])
        self.assertGreater(after['career_control_until'],self.now)
        self.assertGreaterEqual(after['next_attack'],after['career_control_until'])
        self.assertIsNone(after['step'])
        self.assertEqual(self.b.call(lambda:self.b.c.dungeon.cooldowns[11131001]),cd)
        self.assertNotIn('guard_counter',self.b.call(lambda:self.b.e.state['career_semantics']['10']['statuses']))
        saved=self.a.call(lambda:tuple(self.a.store.state.travel['instance']['hp'][str(target)]))
        self.assertEqual(saved,after['hp'])
        self.assertEqual(self.b.call(lambda:self.b.store.state.travel['instance']['hp']),{})
        self.assertIsNone(self.b.call(lambda:self.b.c.dungeon.boss))
        self.record(self.b,self.b.dispatch(raw));self.flush(6)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],after['hp'])
        phases=[d for event,d in self.b.events if event=='career_description_phase_committed'and d['flow']==1962]
        self.assertEqual(len(phases),1,self.b.events[-15:])

    def test_guard_knockdown_uses_shared_owner_patch_and_impact_position(self):
        self.enter_pair()
        target=self.a.call(lambda:self.a.c.dungeon.boss['actor'])
        def prepare():
            from native_entry_runtime import _snapshot
            from native_career_target_registry import bind,selected
            from native_career_effects import prepare
            e=self.b.e;r=self.b.c.dungeon
            context=_snapshot(r,dict(spell=11131001,flow=1960,target=target))
            context.update(root=11131001,now=self.now,flow=1960)
            registry=bind(r,e,context);npc=selected(registry,target)
            effects=prepare(e,[dict(kind='control',source_root=11131001,target=target,
                control='knockdown',seconds=2,require_trusted_hostile=True,
                require_not_control_immune=True,native_animation_verified=False)],
                e.state or e.fresh_state(context['scope']),context,registry=registry)
            return effects,npc
        effects,npc=self.b.call(prepare)
        patch,=effects.targets
        self.assertEqual(patch.changes,{'career_shared_control':{'until':self.now+2}})
        self.assertEqual(effects.packets,())
        from native_longshou_party_combat import apply_npc_patch
        base=copy.deepcopy(npc.before);proposal=copy.deepcopy(base);proposal.update(patch.changes)
        current=copy.deepcopy(base)
        current['physical']=(base['physical'][0]+75,*base['physical'][1:])
        current['wire']=(base['wire'][0]+75,*base['wire'][1:])
        current['step']=None
        after,stop=apply_npc_patch(current,base,proposal,self.now+.25)
        self.assertEqual(after['physical'],current['physical'])
        self.assertEqual(after['wire'],current['wire'])
        self.assertEqual(after['career_control_until'],self.now+2)
        self.assertGreaterEqual(after['next_attack'],self.now+2)
        self.assertIsNone(after['step'])
        self.assertIsNotNone(stop)


if __name__=='__main__':unittest.main()
