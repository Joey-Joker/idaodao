"""源172候选使用真实临时Entry/Store/socket；不登记正式技能或赠送角色物品。"""
from pathlib import Path
from dataclasses import replace
import copy,struct,sys,unittest
from types import SimpleNamespace
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
import test_fashion_youyu_transaction as fixture
from fashion_youyu_cast import Casts
from fashion_youyu_effects import JOIN,LEAVE,permissions,quote
from fashion_youyu_peers import LAIYI
from native_career_speed_owner import KEY as SPEED_KEY
from native_gameplay import Skills
from native_fashion_summons import FashionSummons


def request(actor,target,*,sid=JOIN,flow=71,seq=901,direction=1.25):
    body=struct.pack('>IIHBQffQB',seq,sid,flow,1,target,direction,0.,target,0)
    return struct.pack('>IIQQL',28+len(body),0x172,0,actor,0x172)+body


class Host(SimpleNamespace):
    @property
    def context(self):return self.store.state.travel.get('instance')


class YouyuCastTests(unittest.TestCase):
    base=fixture.YouyuTransactionTests
    publish=base.publish;solo=base.solo;buff=base.buff
    consent=base.consent;capture=base.capture;joined_draft=base.joined_draft;bytes=base.bytes
    setUpClass=classmethod(base.setUpClass.__func__)

    def setUp(self):
        self.native_battle=set()
        self.base.setUp(self);self.casts=Casts(self.service)
        for owner in(self.a,self.b):
            values=vars(owner.speed_owner).copy();values.pop('context')
            owner.speed_owner=Host(**values,cooldowns={})
            owner.speed_owner._commit=owner.speed_owner.store._commit
            owner.speed_owner.c.connection=owner.server
            owner.speed_owner.c.world_mobs=None
            owner.speed_owner.c.family=None
            owner.speed_owner.c.role=dict(zip(('actor_id','name','model','career','level'),owner.current.role))
            owner.speed_owner.c.npcs.map_id=owner.current.scope[1]
            owner.e.effect=SimpleNamespace(powers=dict(owner.current.powers))
            skills=Skills(CORE/'player_speed_candidate.dat',lambda *a,**k:None,profile=owner.e.profile,
                actor=owner.actor,clock=lambda:self.now)
            skills.entry_skills=owner.e
            skills.skillbar.root=Path(self.tmp.name);skills.skillbar.path=Path(self.tmp.name)/(str(owner.actor)+'.skillbar.json')
            owner.speed_owner.c.active[0]=skills
            owner.speed_owner.c.fashion_summons=FashionSummons(
                owner.speed_owner.c,None,lambda *a,**k:None,clock=lambda:self.now)
            owner.tx=owner.call(lambda owner=owner:self.casts.owner(owner.lease,owner.e,
                lambda:self.context(owner),host=owner.speed_owner))

    def context(self,owner):
        context=self.base.context(self,owner)
        context['native_status']['battle']=dict(known=True,value=owner.actor in self.native_battle)
        return context

    def cast(self,*,flow=71,seq=901):
        effects=self.joined_draft();packet=request(self.a.actor,self.b.actor,flow=flow,seq=seq)
        self.assertEqual(self.a.call(lambda:self.a.tx.cast(packet,effects)),[])
        return effects,packet

    def poll(self,owner):return owner.call(owner.tx.poll)

    def send_root(self,owner,result):
        for packet in result.packets:
            self.assertTrue(owner.call(lambda:owner.tx.send_owned_response(owner.server,packet)))
            self.assertEqual(owner.receive(),bytes(packet))

    def ready(self):
        effects,packet=self.cast()
        for owner in(self.a,self.b,self.a,self.b,self.a,self.b):
            result=self.poll(owner);self.assertEqual(result.status,'pending');self.assertEqual(result.packets,())
        return effects,packet

    def commit(self,*args):raise AssertionError('legacy fixture writer must not run')

    def book_pair(self,gender=1,*,source_gender=0,book=2020002,skill=LAIYI):
        import test_fashion_youyu_peers as peer
        from test_literal_skill_books import LiteralBookTests
        from test_skill_books import use
        learned=LiteralBookTests.case(self,book,count=1,gender=source_gender)
        self.assertEqual(LiteralBookTests.error(self,learned.handler.handle_request(0x3e80,use())),0)
        for owner in(self.a,self.b):
            def configure(owner=owner):
                profile=copy.deepcopy(learned.current[0] if owner is self.a else owner.e.profile)
                profile['_role_gender']=source_gender if owner is self.a else gender
                owner.e.profile=profile
                owner.speed_owner.c.profile=profile
                owner.e.state=owner.e.fresh_state(owner.current.scope)
                owner.e.state['buffs'].clear()
                owner.tx.publish(replace(owner.current,buffs=(),learned=permissions(owner.e,owner.e.state)))
                owner.current=owner.tx.tx.manager.peers._view(owner.lease)
            owner.call(configure)
        self.a.flush();self.b.flush()
        response=self.a.call(lambda:self.a.tx.handle_request(peer.wire.INVITE,
            peer.request(self.a.actor,self.b.actor,skill=skill)))
        self.assertEqual(response,[])
        self.assertEqual([f.kind for f in self.b.flush()],['invited'])
        return peer

    def book_answer(self,peer,result=0,*,skill=LAIYI):
        response=self.b.call(lambda:self.b.tx.handle_request(peer.wire.ANSWER,
            peer.request(self.b.actor,self.a.actor,mid=peer.wire.ANSWER,skill=skill,result=result)))
        self.assertEqual(response,[])
        self.assertEqual([f.kind for f in self.a.flush()],['result'])

    def xiangsi_tree(self):
        from fashion_xiangsi import ROOT

        return self.spawn_visible_summon(20162024, ROOT, ground_cast=True)

    def spawn_visible_summon(self, book, spell, *, ground_cast):
        from fashion_youyu_effects import _view_buffs
        from native_fashion_summons import FashionSummons
        from native_raid_team import RaidTeam
        from npc_terrain import TerrainBridge
        from test_fashion_panda_summons import request as ground_request
        from test_literal_skill_books import LiteralBookTests
        from test_skill_books import use

        learned=LiteralBookTests.case(self,book,count=1,gender=0)
        self.assertEqual(LiteralBookTests.error(self,learned.handler.handle_request(0x3e80,use())),0)
        for owner in (self.a,self.b):
            def configure(owner=owner):
                c=owner.speed_owner.c
                if owner is self.a:owner.e.update_profile(copy.deepcopy(learned.current[0]))
                c.profile=owner.e.profile
                c.instance_id=0
                c.session_nonce=str(owner.actor)
                c.active.extend((object(),SimpleNamespace(store=self.stores[owner.actor])))
                c.team=RaidTeam.__new__(RaidTeam)
                c.team.registry,c.team.lease,c.team.detached=self.registry,owner.lease,False
                c.team.c,c.team.actor=c,owner.actor
                c.terrain=TerrainBridge(clock=lambda:self.now)
                owner.terrain_messages=[]
                c.terrain.bind(owner.terrain_messages.append)
                c.terrain.activate(c.npcs.scene,owner.actor,c.npcs.map_id)
                c.fashion_summons=FashionSummons(c,c.terrain,lambda *a,**k:None,clock=lambda:self.now)
                owner.e.scope=owner.current.scope
                owner.e.state=owner.e.fresh_state(owner.current.scope)
                owner.e.state['buffs'].clear()
                owner.sample=dict(kind='npc_player_sample',scene=c.npcs.scene,map_id=c.npcs.map_id,actor=str(owner.actor),
                    physical_position=list(owner.current.physical[:3]),position=list(owner.current.position),z_factor=1,
                    native_status=dict(water=dict(known=True,value=False,status_enum=24,reason='test',nodes=0,bytes=10),
                        battle=dict(known=True,value=False,actor_state=0,reason='test',bytes=298)))
                self.assertTrue(c.terrain.receive(owner.sample))
            owner.call(configure)

        def sow():
            owner=self.a;c=owner.speed_owner.c
            manager=c.fashion_summons
            req=(ground_request(spell=spell,actor=owner.actor,x=1020,y=2000,encoded_z=100)
                 if ground_cast else request(owner.actor,owner.actor,sid=spell,direction=0.))
            self.assertEqual(manager.handle(0x172,req),[])
            height=owner.terrain_messages[-1]['payload']
            points=[dict(height['points'][0],ok=True,wire_z=100,physical_z=100,z_factor=1)]
            self.assertTrue(c.terrain.receive(dict(height,kind='npc_height_result',points=points)))
            if ground_cast:
                self.assertEqual(manager.poll(),[])
                space=owner.terrain_messages[-1]['payload']
                self.assertTrue(c.terrain.receive(dict(space,kind='fashion_placement_result',known=True,
                                                       cylinder_ok=True,summon_ok=True)))
            self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x58d for p in manager.poll()))
            return manager.groups[spell]
        group=self.a.call(sow)
        self.now+=1.01
        for owner in (self.a,self.b):
            def publish(owner=owner):
                self.assertTrue(owner.speed_owner.c.terrain.receive(owner.sample))
                state=owner.e.state
                owner.tx.publish(replace(owner.current,buffs=_view_buffs(state,owner.actor),
                                         learned=permissions(owner.e,state)))
            owner.call(publish)
        self.a.flush();self.b.flush()
        return group

    def test_star_stack_spawn_and_container_state_reach_observer_and_retire_together(self):
        import socket
        from fashion_star_stack import BASE, BASE_STATUSES, ROOT
        from native_buff_protocol import build_buff_add,build_buff_remove
        from npc_protocol import build_npc_leave

        group=self.spawn_visible_summon(2020304,ROOT,ground_cast=False)
        npc,=group['actors']
        guest=self.b.speed_owner.c.fashion_summons
        views=self.registry.star_stacks
        self.assertIsNone(views.select(self.b.lease,self.b.current.scope,npc))
        packets=self.b.call(guest.poll)
        self.assertEqual(packets,[group['star_stack']['spawn'],
                                  build_buff_add(npc,BASE,npc,1,0,statuses=BASE_STATUSES,run_forever=True)])
        with patch.object(socket.socket,'sendall',side_effect=OSError('star spawn delivery failed')):
            with self.assertRaises(OSError):
                self.b.call(lambda:views.send(self.b.lease,self.b.server,packets[0]))
        self.assertEqual(self.b.call(guest.poll),packets)
        for packet in packets:
            self.assertIs(packet.delivery,views)
            self.b.call(lambda:views.send(self.b.lease,self.b.server,packet))
            self.assertEqual(self.b.receive(),bytes(packet))
        self.assertIs(views.select(self.b.lease,self.b.current.scope,npc),group)
        self.a.call(lambda:self.a.speed_owner.c.fashion_summons.clear_group(ROOT))
        self.assertIsNone(views.select(self.b.lease,self.b.current.scope,npc))
        packets=self.b.call(guest.poll)
        self.assertEqual(packets,[build_buff_remove(npc,BASE,1),build_npc_leave(npc)])
        for packet in packets:
            self.b.call(lambda:views.send(self.b.lease,self.b.server,packet))
            self.assertEqual(self.b.receive(),bytes(packet))
        self.assertEqual(self.b.call(guest.poll),[])

    def test_xiangsi_transfer_and_recipient_lean_use_the_same_delivered_tree(self):
        import socket
        from fashion_xiangsi import BIRTH,LEAN,PERMITS,POSE,ROOT,TRANSFER,TREE_BINDING
        from native_buff_protocol import build_buff_add,build_buff_remove
        from npc_protocol import build_npc_leave

        group=self.xiangsi_tree()
        tree,=group['actors']
        a,b=self.a,self.b
        self.assertNotIn(ROOT,b.e.profile.get('_literal_book_skills',()))
        action=request(a.actor,b.actor,sid=TRANSFER)
        self.assertEqual(a.call(lambda:a.tx.handle_request(0x172,action)),[],a.e.last_result)
        self.assertIsNotNone(a.tx.root)
        for owner in (a,b,a,b,a,b):self.assertEqual(self.poll(owner).status,'pending')
        results={}
        for owner in (a,b):
            result=self.poll(owner)
            self.assertEqual(result.status,'committed',result.error)
            self.send_root(owner,result)
            results[owner.actor]=result.packets
        permission=b.e.state['buffs'][str(b.actor)][str(PERMITS[0])]
        self.assertEqual((permission['source'],permission[TREE_BINDING],permission['until']),
                         (a.actor,tree,self.now+180))
        self.assertFalse(set(map(str,PERMITS))&a.e.state['buffs'][str(a.actor)].keys())
        self.assertIn(build_buff_add(b.actor,PERMITS[0],a.actor,permission['serial'],180000),results[b.actor])
        self.assertEqual(a.speed_owner.cooldowns,{TRANSFER:self.now+5})
        self.assertEqual(a.speed_owner.c.fashion_summons.cooldowns[(a.actor,0)],self.now+1)
        self.assertFalse(b.speed_owner.cooldowns)

        guest=b.speed_owner.c.fashion_summons
        lean=request(b.actor,tree,sid=LEAN,flow=72)
        self.assertEqual(b.call(lambda:guest.handle(0x172,lean))[0][4:8],(0x17d).to_bytes(4,'big'))
        visible=b.call(guest.poll)
        self.assertEqual(visible,[group['xiangsi']['spawn'],build_buff_add(tree,BIRTH,a.actor,1,0,run_forever=True)])
        with patch.object(socket.socket,'sendall',side_effect=OSError('tree spawn send failed')):
            with self.assertRaises(OSError):
                b.call(lambda:self.registry.xiangsi.send(b.lease,b.server,visible[0]))
        self.assertEqual(b.call(guest.poll),visible)
        for p in visible:
            b.call(lambda p=p:self.registry.xiangsi.send(b.lease,b.server,p))
            self.assertEqual(b.receive(),bytes(p))
        accepted=b.call(lambda:guest.handle(0x172,lean))
        pose=b.e.state['buffs'][str(b.actor)][str(POSE)]
        self.assertIn(build_buff_add(b.actor,POSE,tree,pose['serial'],120000,statuses=((12,1),(54,1))),accepted)
        self.assertNotIn(str(PERMITS[0]),b.e.state['buffs'][str(b.actor)])
        mark,=group['xiangsi']['marks'].values()
        for owner,packets in ((b,accepted),(a,a.call(a.speed_owner.c.fashion_summons.poll))):
            from fashion_xiangsi_trees import Packet
            packet,=[p for p in packets if type(p)is Packet]
            self.assertEqual(packet,build_buff_add(tree,mark['id'],b.actor,mark['serial'],80000,statuses=((12,1),)))
            owner.call(lambda:self.registry.xiangsi.send(owner.lease,owner.server,packet))
            self.assertEqual(owner.receive(),packet)
        a.call(lambda:a.speed_owner.c.fashion_summons.clear_group(ROOT))
        cleared=b.call(guest.poll)
        self.assertEqual(cleared,[build_buff_remove(tree,mark['id'],mark['serial']),
                                  build_buff_remove(tree,BIRTH,1),build_npc_leave(tree)])
        for p in cleared:
            b.call(lambda p=p:self.registry.xiangsi.send(b.lease,b.server,p))
            self.assertEqual(b.receive(),bytes(p))
        self.assertEqual(b.call(guest.poll),[])

    def test_xiangsi_transfer_rolls_back_if_tree_retires_before_commit(self):
        from fashion_xiangsi import PERMITS,ROOT,TRANSFER

        self.xiangsi_tree()
        a,b=self.a,self.b
        before_b=b.e.state
        original=self.bytes()
        self.assertEqual(a.call(lambda:a.tx.handle_request(0x172,request(a.actor,b.actor,sid=TRANSFER))),[])
        for owner in (a,b,a,b):self.assertEqual(self.poll(owner).status,'pending')
        self.assertIsNot(b.e.state,before_b)
        a.call(lambda:a.speed_owner.c.fashion_summons.clear_group(ROOT))
        result=self.poll(a);self.assertEqual(result.status,'aborted',result.error)
        self.assertEqual(self.poll(b).status,'aborted')
        self.assertIs(b.e.state,before_b)
        self.assertFalse(set(map(str,PERMITS))&a.e.state['buffs'][str(a.actor)].keys())
        self.assertEqual(self.bytes(),original)
        self.assertEqual(a.speed_owner.cooldowns,{})
        self.assertEqual(self.casts.transactions.reserved,{})

    def test_xiangsi_transfer_checks_the_original_target_category_before_any_effect(self):
        from fashion_xiangsi import PERMITS,TRANSFER
        from native_buff_extra_categories import ExtraCategories
        import native_shared_buff_resources

        self.xiangsi_tree()
        a,b=self.a,self.b
        overlay=ExtraCategories(CORE/'static/combat/extra_buff_categories_bound.json')
        with patch.object(native_shared_buff_resources,'_extra_overlay',overlay):
            self.buff(b,400252)
        b.call(lambda:b.tx.publish(b.current))
        self.a.flush();self.b.flush()
        before=(copy.deepcopy(a.e.state),copy.deepcopy(b.e.state))
        rejected=a.call(lambda:a.tx.handle_request(0x172,request(a.actor,b.actor,sid=TRANSFER)))
        self.assertEqual(rejected[0][4:8],(0x17d).to_bytes(4,'big'))
        self.assertEqual(a.e.last_result['reason'],'original_cosmetic_PreCastFunc_blocked')
        self.assertEqual((a.e.state,b.e.state),before)
        self.assertFalse(set(map(str,PERMITS))&b.e.state['buffs'][str(b.actor)].keys())
        self.assertEqual(self.casts.transactions.reserved,{})
        self.assertEqual(a.speed_owner.cooldowns,{})

    def test_world_and_flowers_player_invitation_and_npc_path_share_one_cooldown(self):
        from fashion_knights import FLOWERS
        from native_fashion_summons import FashionSummons
        from skill_behavior_protocol import with_behavior
        import fashion_youyu_protocol as wire

        context=self.context
        with patch.object(self,'context',side_effect=lambda owner:dict(context(owner),equipment={'heads':((),0,0)})):
            for owner in (self.a,self.b):
                controller=owner.speed_owner.c
                controller.fashion_summons=FashionSummons(controller,None,lambda *a,**k:None,clock=lambda:self.now)
            peer=self.book_pair(gender=2,source_gender=0,book=2020317,skill=FLOWERS)
            a,b=self.a,self.b
            packet=request(a.actor,b.actor,sid=FLOWERS)
            premature=a.call(lambda:a.tx.handle_request(0x172,packet))
            self.assertEqual(premature[0][4:8],(0x17d).to_bytes(4,'big'))
            self.book_answer(peer,skill=FLOWERS)
            summons=a.speed_owner.c.fashion_summons
            summons.cooldowns[(a.actor,FLOWERS)]=self.now+.25
            blocked=a.call(lambda:a.tx.handle_request(0x172,packet))
            self.assertEqual(blocked[0][4:8],(0x17d).to_bytes(4,'big'))
            self.assertEqual(a.e.last_result['reason'],'cooldown')
            summons.cooldowns.clear()
            self.assertEqual(a.call(lambda:a.tx.handle_request(0x172,packet)),[],a.e.last_result)
            for owner in (a,b,a,b,a,b):self.assertEqual(self.poll(owner).status,'pending')
            for owner in (a,b):
                result=self.poll(owner);self.assertEqual(result.status,'committed',result.error)
                self.send_root(owner,result)
                rows=owner.e.state['buffs'][str(owner.actor)]
                self.assertEqual(set(rows),{'1080','400256'})
                self.assertAlmostEqual(rows['1080']['until'],self.now+23.3)
            self.assertEqual(summons.cooldowns[(a.actor,FLOWERS)],self.now+60)
            self.assertFalse(a.speed_owner.cooldowns)
            default,=a.call(a.e._next_entry_phase)
            expected=with_behavior(wire.cast(FLOWERS,a.actor,b.actor,71,routine=0x101,direction=1.25),20201724)
            self.assertEqual(default,expected)
            self.assertTrue(a.call(lambda:a.tx.accept(default)))

    def test_laiyi_book_invitation_cast_applies_both_original_buffs_and_default(self):
        peer=self.book_pair();self.book_answer(peer)
        request_packet=request(self.a.actor,self.b.actor,sid=LAIYI)
        self.assertEqual(self.a.call(lambda:self.a.tx.handle_request(0x172,request_packet)),[],
                         self.a.e.last_result)
        for owner in(self.a,self.b,self.a,self.b,self.a,self.b):
            self.assertEqual(self.poll(owner).status,'pending')
        for owner,peer_owner in ((self.a,self.b),(self.b,self.a)):
            result=self.poll(owner);self.assertEqual(result.status,'committed')
            self.send_root(owner,result)
            rows=owner.e.state['buffs'][str(owner.actor)]
            for buff,seconds in ((1080,33),(400488,25)):
                self.assertEqual((rows[str(buff)]['source'],rows[str(buff)]['until']),
                                 (peer_owner.actor,self.now+seconds))
            self.assertNotIn(str(peer_owner.actor),owner.e.state['buffs'])
            from native_buff_protocol import build_buff_add
            self.assertIn(build_buff_add(owner.actor,1080,peer_owner.actor,rows['1080']['serial'],33000,
                                         statuses=((54,1),(12,1))),result.packets)
        self.assertEqual(self.a.speed_owner.cooldowns,{LAIYI:self.now+30})
        self.assertEqual(self.b.speed_owner.cooldowns,{})
        self.assertEqual(self.casts.transactions.groups.active,{})
        default,=self.a.call(self.a.e._next_entry_phase)
        self.assertTrue(self.a.call(lambda:self.a.tx.accept(default)))
        self.assertEqual(struct.unpack_from('>IQQBQHH',default,12),
                         (LAIYI,self.a.actor,0,1,self.b.actor,71,0x101))
        for owner in(self.a,self.b):
            phase,=owner.call(owner.tx.delivery_replies)
            self.assertEqual(bytes(phase),default)
            self.assertTrue(owner.call(lambda:owner.tx.send_owned_response(owner.server,phase)))
            self.assertEqual(owner.receive(),default)
        self.assertEqual(self.a.call(lambda:self.a.tx.handle_request(0x172,request_packet)),[])
        for timeout,buff in ((25,400488),(8,1080)):
            self.now+=timeout
            for owner in(self.a,self.b):
                from native_buff_protocol import build_buff_remove
                serial=owner.e.state['buffs'][str(owner.actor)][str(buff)]['serial']
                self.assertIn(build_buff_remove(owner.actor,buff,serial),owner.call(owner.e.poll))
                self.assertNotIn(str(buff),owner.e.state['buffs'].get(str(owner.actor),{}))

    def test_laiyi_decline_and_same_model_cast_leave_both_actors_untouched(self):
        peer=self.book_pair(gender=0)
        self.book_answer(peer,result=1)
        packet=request(self.a.actor,self.b.actor,sid=LAIYI)
        before=(self.a.e.state,self.b.e.state)
        self.assertEqual(len(self.a.call(lambda:self.a.tx.handle_request(0x172,packet))),1)
        self.a.request(self.b.actor,skill=LAIYI);self.b.flush();self.book_answer(peer)
        self.assertEqual(len(self.a.call(lambda:self.a.tx.handle_request(0x172,packet))),1)
        self.assertIn('PreCastFunc',self.a.e.last_result['reason'])
        self.assertEqual((self.a.e.state,self.b.e.state),before)
        self.assertEqual(self.a.speed_owner.cooldowns,{})
        self.assertEqual(self.casts.transactions.reserved,{})

    def test_laiyi_target_battle_change_rolls_back_after_target_staging(self):
        peer=self.book_pair(gender=2);self.book_answer(peer)
        packet=request(self.a.actor,self.b.actor,sid=LAIYI)
        before=(self.a.e.state,self.b.e.state)
        self.assertEqual(self.a.call(lambda:self.a.tx.handle_request(0x172,packet)),[],self.a.e.last_result)
        for owner in(self.a,self.b,self.a,self.b):
            self.assertEqual(self.poll(owner).status,'pending')
        self.assertIsNot(self.b.e.state,before[1])
        self.native_battle.add(self.b.actor)
        self.assertEqual(self.poll(self.a).status,'pending')
        self.assertEqual(self.poll(self.b).status,'aborted')
        self.assertEqual(self.poll(self.a).status,'aborted')
        self.assertIs(self.a.e.state,before[0]);self.assertIs(self.b.e.state,before[1])
        self.assertEqual(self.a.speed_owner.cooldowns,{})
        self.assertEqual(self.casts.transactions.reserved,{})

    def test_laiyi_approval_is_bound_to_skill_and_lost_when_target_leaves(self):
        from native_raid_team import TeamRejected
        peer=self.book_pair()
        with self.assertRaises(TeamRejected):
            self.b.request(self.a.actor,mid=peer.wire.ANSWER,skill=JOIN,result=0)
        self.book_answer(peer)
        with self.assertRaises(TeamRejected):
            self.a.call(lambda:self.service.approval(self.a.lease,self.b.actor,skill=JOIN))
        self.b.publish(self.b.current,ready=False)
        packet=request(self.a.actor,self.b.actor,sid=LAIYI)
        self.assertEqual(len(self.a.call(lambda:self.a.tx.handle_request(0x172,packet))),1)
        self.assertEqual(self.service.invites,{})
        self.assertEqual(self.a.speed_owner.cooldowns,{})
        self.assertEqual(self.casts.transactions.reserved,{})

    def test_laiyi_rechecks_original_120_range_after_consent(self):
        peer=self.book_pair();self.book_answer(peer)
        old=self.b.current;source=self.a.current.physical
        point=(source[0]+121,*source[1:])
        def move():
            self.b.current=replace(old,physical=point,position=point)
            self.b.tx.publish(self.b.current)
        self.b.call(move)
        packet=request(self.a.actor,self.b.actor,sid=LAIYI)
        self.assertEqual(len(self.a.call(lambda:self.a.tx.handle_request(0x172,packet))),1)
        self.assertEqual(self.a.e.last_result['reason'],'target_out_of_range')
        self.assertEqual(self.a.speed_owner.cooldowns,{})

    def test_sword_duet_checks_source_head_alias_and_uses_loli_duration(self):
        from fashion_sword_duet import ROOT,target_point
        peer=self.book_pair(gender=2,book=ROOT,skill=ROOT)
        self.book_answer(peer,skill=ROOT)
        contexts={o.actor:dict(self.context(o),native_position_sequence=1,
                               equipment={'heads':((),0,0)})for o in (self.a,self.b)}
        actor,map_id,scene,_=self.a.current.scope
        result=dict(known=True,skill_id=ROOT,actor=str(actor),map_id=map_id,scene=scene,
                    target_actor=str(self.b.actor),position=target_point(contexts[self.b.actor]),
                    cylinder_ok=True,sample_sequence=1)
        def effect():
            return self.a.call(lambda:quote(source,target,skill=ROOT,entry=self.a.e,placement=result))
        def snapshots():
            return [o.call(lambda o=o:o.tx.publish(o.current,context=contexts[o.actor]))for o in(self.a,self.b)]

        # 主玩家第二套物理头饰也参与限制。
        contexts[self.a.actor]['equipment']['heads']=((7003001,),0,0)
        source,target=snapshots()
        with self.assertRaisesRegex(ValueError,'original_NeedsStatusFunc_blocked'):
            effect()
        # 时装头饰优先于物理头饰，原穿戴条件放行。
        contexts[self.a.actor]['equipment']['heads']=((7003001,),0,8109958)
        source,target=snapshots()
        value=effect()
        self.assertEqual(value.common['behavior_override'],20182774)
        for side in value.sides:
            rows=side.state['buffs'][str(side.snapshot.lease.actor)]
            self.assertEqual({b:rows[b]['original_lifetime_literal']for b in('400256','1080','400488')},
                             {'400256':49000,'1080':49000,'400488':49000})
        self.assertEqual(self.casts.transactions.reserved,{})

    def test_sword_duet_reads_the_remote_visible_head_and_keeps_reversed_model_branch(self):
        from fashion_sword_duet import ROOT,target_point
        peer=self.book_pair(gender=0,source_gender=2,book=ROOT,skill=ROOT)
        self.book_answer(peer,skill=ROOT)
        def capture(owner,heads):
            context=dict(self.context(owner),native_position_sequence=1,equipment={'heads':heads})
            return owner.call(lambda:owner.tx.publish(owner.current,context=context))
        source=capture(self.a,((),0,0))
        actor,map_id,scene,_=source.context['scope']
        proof=dict(known=True,skill_id=ROOT,actor=str(actor),map_id=map_id,scene=scene,
                   target_actor=str(self.b.actor),position=target_point(self.context(self.b)),
                   cylinder_ok=True,sample_sequence=1)
        for heads in (((7003001,),7003001,0),((),0,7103003)):
            target=capture(self.b,heads)
            with self.assertRaisesRegex(ValueError,'original_NeedsStatusFunc_blocked'):
                self.a.call(lambda:quote(source,target,skill=ROOT,entry=self.a.e,placement=proof))
        # 远端隐藏页的战斗头饰不在ActorInfo的投影中。
        target=capture(self.b,((7003001,),0,0))
        value=self.a.call(lambda:quote(source,target,skill=ROOT,entry=self.a.e,placement=proof))
        self.assertEqual(value.common['behavior_override'],20182778)
        self.assertEqual([s.state['buffs'][str(s.snapshot.lease.actor)]['1080']['original_lifetime_literal']
                          for s in value.sides],[49000,49000])

    def test_song_loli_branch_uses_original_horizontal_distance_and_child_logic_order(self):
        from fashion_sword_duet import target_point
        from fashion_youyu_protocol import SONG
        peer=self.book_pair(gender=2,book=2020058,skill=SONG)
        self.book_answer(peer,skill=SONG)
        x,y,z,layer=self.a.current.physical
        physical=(x+1,y,z+25,layer)
        self.b.current=replace(self.b.current,physical=physical,position=physical)
        def capture(owner):
            context=dict(self.context(owner),native_position_sequence=1,equipment={'heads':((),0,0)})
            if owner is self.b:context['native_status']={}
            return owner.call(lambda:owner.tx.publish(owner.current,context=context))
        source,target=capture(self.a),capture(self.b)
        actor,map_id,scene,_=source.context['scope']
        proof=dict(known=True,skill_id=SONG,actor=str(actor),map_id=map_id,scene=scene,
                   target_actor=str(self.b.actor),position=target_point(self.context(self.b)),
                   cylinder_ok=True,sample_sequence=1)
        value=self.a.call(lambda:quote(source,target,skill=SONG,entry=self.a.e,placement=proof))
        self.assertEqual(value.common['child'],20201220)
        self.assertEqual([int.from_bytes(p[24:28],'big')for p in value.shared_packets if p[4:8]==b'\0\0\x01\x61'],
                         [400256,400256,1080,1080,400951,400951])
        for side in value.sides:
            buffs=side.state['buffs'][str(side.snapshot.lease.actor)]
            self.assertEqual({bid:row['until']for bid,row in buffs.items()},
                             {'400256':self.now+90,'1080':self.now+90,'400951':self.now+90})
            self.assertEqual(buffs['1080']['literal_book_source'],20201220)

    def test_qianyuan_replaces_opposite_link_in_new_recipient_draft_only(self):
        from fashion_sword_duet import target_point
        from fashion_youyu_protocol import QIANYUAN
        from native_buff_protocol import build_buff_add,build_buff_remove
        peer=self.book_pair(book=2490859,skill=QIANYUAN)
        self.book_answer(peer,skill=QIANYUAN)
        source_binding=(self.a.lease.token,self.a.current.scope)
        def seed():
            e=self.b.e;state=e.fresh_state(self.b.current.scope)
            e.add_buff(state,e.actor,400676,0,[],source=self.a.actor,lifetime='cosmetic-scene',literal_book=True)
            e.state=state;e.scope=self.b.current.scope
            old=state['buffs'][str(e.actor)]['400676']
            old.update(literal_book_anchor=QIANYUAN,literal_book_source=QIANYUAN,tie_source=source_binding)
            return old['serial']
        serial=self.b.call(seed)
        from fashion_youyu_effects import _view_buffs
        def capture(owner):
            def snapshot():
                context=dict(self.context(owner),native_position_sequence=1,equipment={'heads':((),0,0)})
                view=replace(owner.current,buffs=_view_buffs(owner.e.state,owner.actor))
                return owner.tx.publish(view,context=context)
            return owner.call(snapshot)
        source,target=capture(self.a),capture(self.b)
        actor,map_id,scene,_=source.context['scope']
        proof=dict(known=True,skill_id=QIANYUAN,actor=str(actor),map_id=map_id,scene=scene,
                   target_actor=str(self.b.actor),position=target_point(target.context),
                   cylinder_ok=True,sample_sequence=1)
        value=self.a.call(lambda:quote(source,target,skill=QIANYUAN,entry=self.a.e,placement=proof))
        rows=value.sides[1].state['buffs'][str(self.b.actor)]
        self.assertNotIn('400676',rows)
        self.assertIn('400676',self.b.e.state['buffs'][str(self.b.actor)])
        self.assertEqual(rows['400673']['tie_source'],source_binding)
        self.assertEqual(value.shared_packets[-2:],(
            build_buff_remove(self.b.actor,400676,serial),
            build_buff_add(self.b.actor,400673,self.a.actor,rows['400673']['serial'],0,run_forever=True)))
        self.assertIsNone(value.common['behavior_override'])

    def private(self):
        from dataclasses import replace
        for owner in(self.a,self.b):
            h=owner.speed_owner;loc=dict(map_id=10940,x=180784,y=134681,z=10,layer=0,direction=0.)
            ctx=dict(id=123456,plane_id=504342,map_id=10940,origin=dict(loc,map_id=10011),location=loc,
                created=100000,phase='active',session='youyu-source-cast-fixture',hp={},dead=[],casts=[])
            draft=copy.deepcopy(h.store.state);draft.travel['instance']=ctx;h.store._commit(draft)
            scope=(owner.actor,10940,owner.current.scope[2],123456)
            owner.publish(replace(owner.current,scope=scope))
            def reset(owner=owner,scope=scope):
                owner.e.reset();owner.e.scope=scope;owner.e.state=owner.e.fresh_state(scope)
                owner.speed_owner.map_id=10940;owner.speed_owner.instance=123456
                owner.speed_owner.c.npcs.map_id=10940
            owner.call(reset);self.publish(owner)
        self.solo(self.b)

    def test_public_zero_cost_installs_root_seen_cd_and_final_speed_without_store_write(self):
        before=self.bytes();old=(self.a.e.state,self.a.e.generation,self.a.e.cancellation_serial)
        effects,packet=self.ready();self.assertIs(self.a.e.state,old[0])
        with patch.object(self.a.speed_owner.store,'_commit',side_effect=AssertionError('public MP0 must not write')):
            result=self.poll(self.a)
        self.assertEqual(result.status,'committed');self.assertEqual(self.bytes(),before)
        e=self.a.e;p=e.pending['plan']
        self.assertEqual((p['sequence_id'],p['flow'],p['direction']),(901,71,1.25))
        self.assertEqual((e.generation,e.cancellation_serial),(old[1]+1,old[2]+1))
        self.assertIn((JOIN,71),e.seen);self.assertEqual(self.a.speed_owner.cooldowns,{JOIN:self.now+3})
        self.assertEqual(e.state['status'][SPEED_KEY]['effective'],(140,0))
        self.assertEqual(result.packets[-1],p['ack']);self.assertIsNotNone(e.authorize(p['ack']))
        target=self.poll(self.b);self.assertEqual(target.packets[-1],p['ack'])
        self.assertEqual(self.b.speed_owner.cooldowns,{})
        self.assertEqual(self.casts.frames,{})
        self.assertFalse(e.handles(JOIN))

    def test_actual_entry_default_is_issued_once_and_consumed_without_new_qs_or_cost(self):
        self.ready();a=self.poll(self.a);b=self.poll(self.b);e=self.a.e
        self.send_root(self.a,a);self.send_root(self.b,b)
        before=copy.deepcopy(e.state);cd=dict(self.a.speed_owner.cooldowns);serial=e.serial
        self.assertFalse(self.a.call(lambda:self.a.tx.accept(e.pending['plan']['stages'][0]['default'])))
        default=self.a.call(e._next_entry_phase);self.assertEqual(len(default),1)
        self.assertIsNotNone(e.authorize(default[0]))
        self.assertTrue(self.a.call(lambda:self.a.tx.accept(default[0])))
        self.assertFalse(self.a.call(lambda:self.a.tx.accept(default[0])))
        self.assertEqual((e.state,e.serial,self.a.speed_owner.cooldowns),(before,serial,cd))
        self.now+=.81;self.assertEqual(self.a.call(e._next_entry_phase),[]);self.assertIsNone(e.pending)

    def test_duplicate_pending_and_accepted_request_never_restarts_writer_or_cd(self):
        effects,packet=self.cast();token=self.a.tx.tx.active.token
        self.assertEqual(self.a.call(lambda:self.a.tx.cast(packet,effects)),[])
        self.assertEqual(self.a.tx.tx.active.token,token)
        other=request(self.a.actor,self.b.actor,flow=72)
        self.assertEqual(len(self.a.call(lambda:self.a.tx.cast(other,effects))),1)
        for owner in(self.a,self.b,self.a,self.b,self.a,self.b,self.a,self.b):self.poll(owner)
        cd=dict(self.a.speed_owner.cooldowns);gen=self.a.e.generation
        self.now+=.1;self.assertEqual(self.a.call(lambda:self.a.tx.cast(packet,effects)),[])
        self.assertEqual((self.a.speed_owner.cooldowns,self.a.e.generation),(cd,gen))

    def test_wrong_actor_and_target_are_rejected_before_reserving_or_installing(self):
        effects=self.joined_draft();old=self.a.e.state
        with self.assertRaises(ValueError):self.a.call(lambda:self.a.tx.cast(request(self.b.actor,self.b.actor),effects))
        result=self.a.call(lambda:self.a.tx.cast(request(self.a.actor,self.a.actor),effects))
        self.assertEqual(len(result),1);self.assertEqual(self.casts.transactions.reserved,{})
        self.assertIs(self.a.e.state,old);self.assertEqual(self.a.speed_owner.cooldowns,{})

    def test_private_writes_existing_receipt_once_without_touching_power_guid_or_item_cd(self):
        self.private();before=copy.deepcopy(self.a.speed_owner.store.state);self.ready()
        commit=self.a.speed_owner._commit
        with patch.object(self.a.speed_owner,'_commit',wraps=commit)as write:
            result=self.poll(self.a);self.assertEqual(write.call_count,1)
        self.assertEqual(result.status,'committed');self.poll(self.b)
        after=copy.deepcopy(self.a.speed_owner.store.state);receipts=after.travel['instance']['casts']
        self.assertEqual(len(receipts),1);self.assertTrue(receipts[0].startswith('entry:'));self.assertTrue(receipts[0].endswith(':cost'))
        after.travel['instance']['casts']=[];self.assertEqual(after,before)

    def test_private_store_failure_preserves_previous_action_seen_cd_and_retry_permission(self):
        self.private();old=(self.a.e.state,self.a.e.pending,self.a.e.issued,self.a.e.generation,self.a.e.cancellation_serial)
        before=self.bytes();effects,packet=self.ready()
        with patch.object(self.a.speed_owner,'_commit',side_effect=OSError('source disk unavailable')):
            result=self.poll(self.a)
        self.assertEqual(result.status,'aborted');self.assertEqual(len(result.packets),1)
        self.assertEqual(self.poll(self.b).status,'aborted');self.assertEqual(self.bytes(),before)
        e=self.a.e;self.assertIs(e.state,old[0]);self.assertIs(e.pending,old[1]);self.assertIs(e.issued,old[2])
        self.assertEqual((e.generation,e.cancellation_serial),old[3:]);self.assertEqual(e.seen,{})
        self.assertEqual(self.a.speed_owner.cooldowns,{})
        self.assertEqual(self.a.call(lambda:self.a.tx.cast(packet,effects)),[])

    def test_real_remote_image_pending_is_preserved_and_cast_is_not_reserved(self):
        effects=self.joined_draft();pending=SimpleNamespace(phase={'done':False})
        self.a.e._remote_image_pending=pending;old=self.a.e.state
        result=self.a.call(lambda:self.a.tx.cast(request(self.a.actor,self.b.actor),effects))
        self.assertEqual(len(result),1);self.assertEqual(self.casts.transactions.reserved,{})
        self.assertIs(self.a.e._remote_image_pending,pending);self.assertIs(self.a.e.state,old)
        self.a.e._remote_image_pending=None

    def test_leave_has_own_cd_and_ignores_current_selected_target(self):
        self.ready();a=self.poll(self.a);self.poll(self.b)
        self.send_root(self.a,a);self.publish(self.a);self.publish(self.b)
        snapshot=self.capture(self.a)
        effects=self.a.call(lambda:quote(snapshot,skill=LEAVE,entry=self.a.e))
        packet=request(self.a.actor,self.b.actor,sid=LEAVE,flow=72)
        self.assertEqual(self.a.call(lambda:self.a.tx.cast(packet,effects)),[])
        for _ in range(3):self.assertEqual(self.poll(self.a).status,'pending')
        self.assertEqual(self.poll(self.a).status,'committed')
        self.assertEqual(set(self.a.speed_owner.cooldowns),{JOIN,LEAVE})
        self.assertEqual(self.a.e.state['buffs'][str(self.a.actor)],{})

    def test_disappeared_recipient_releases_frame_without_source_cost_or_stale_reservation(self):
        self.cast();self.b.call(lambda:self.registry.unregister(self.b.lease))
        self.assertEqual(self.poll(self.a).status,'aborted')
        self.assertEqual(self.casts.frames,{})
        self.assertEqual(self.casts.transactions.reserved,{})
        self.assertEqual(self.a.speed_owner.cooldowns,{})

    def test_default_cannot_be_consumed_after_actual_host_retires_or_changes_role_or_scene(self):
        self.ready();a=self.poll(self.a);b=self.poll(self.b)
        self.send_root(self.a,a);self.send_root(self.b,b)
        packet=self.a.call(self.a.e._next_entry_phase)[0];phase=self.a.e.authorize(packet)
        current=self.a.tx.current;host=self.a.speed_owner
        for field,value in(('active',lambda:False),('scene','other-scene')):
            with self.subTest(field=field),patch.object(host,field,value):
                self.a.tx.current=current
                self.assertFalse(self.a.call(lambda:self.a.tx.accept(packet)))
                self.assertFalse(phase.get('done',False))

        for container,field,value in((host.c,'profile',copy.deepcopy(host.c.profile)),
            (host.c.active[0],'entry_skills',object())):
            with self.subTest(field=field),patch.object(container,field,value):
                self.a.tx.current=current
                self.assertFalse(self.a.call(lambda:self.a.tx.accept(packet)))
                self.assertFalse(phase.get('done',False))

    def test_slow_private_writer_keeps_original_pre_io_cooldown_start(self):
        self.private();self.ready();accepted_at=self.now;commit=self.a.speed_owner._commit
        def slow(draft):
            commit(draft);self.now+=2
        with patch.object(self.a.speed_owner,'_commit',side_effect=slow):
            self.assertEqual(self.poll(self.a).status,'committed')
        self.assertEqual(self.a.speed_owner.cooldowns[JOIN],accepted_at+3)
        self.assertEqual(self.poll(self.b).status,'committed')

    def test_default_retires_when_current_native_context_is_unavailable(self):
        self.ready();a=self.poll(self.a);b=self.poll(self.b)
        self.send_root(self.a,a);self.send_root(self.b,b)
        packet=self.a.call(self.a.e._next_entry_phase)[0];phase=self.a.e.authorize(packet)
        with patch.object(self.a.tx.tx,'context',side_effect=ValueError('current native sample unavailable')):
            self.assertFalse(self.a.call(lambda:self.a.tx.accept(packet)))
        self.assertIsNone(self.a.tx.current);self.assertFalse(phase.get('done',False))

    def test_success_runs_actual_skills_finish_and_failure_keeps_its_previous_pending(self):
        skills=self.a.speed_owner.c.active[0];previous=[(200.,[],20201198,88,0.)];skills.pending=previous
        self.ready();self.assertIs(skills.pending,previous)
        result=self.poll(self.a);self.assertEqual(result.status,'committed')
        self.assertEqual(skills.pending,[]);self.assertEqual(skills.seen[(20201198,88)],[])
        self.assertEqual(skills.seen[(JOIN,71)],list(result.packets))

    def test_public_world_host_does_not_require_private_context_property(self):
        for owner in(self.a,self.b):
            host=SimpleNamespace(**vars(owner.speed_owner))
            owner.speed_owner=host;owner.tx.host=host;owner.tx.tx.speed_owner=host
        self.ready();self.assertEqual(self.poll(self.a).status,'committed')
        self.assertEqual(self.poll(self.b).status,'committed')

    def test_private_dungeon_host_uses_actual_npc_map_without_public_world_map_attribute(self):
        self.private()
        for owner in(self.a,self.b):del owner.speed_owner.map_id
        self.ready();self.assertEqual(self.poll(self.a).status,'committed')
        self.assertEqual(self.poll(self.b).status,'committed')


if __name__=='__main__':unittest.main()
