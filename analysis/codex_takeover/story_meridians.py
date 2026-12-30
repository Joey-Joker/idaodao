"""杭州凤凰集的经脉指引、剧情道具和满包邮件。"""
import copy
import hashlib

from native_purchase_store import Offer,PurchaseError,transaction_lock
from story_dialogue import SceneDialogue,ScenePath
from story_places import MERIDIAN_GUIDE

BOOKS=(10610070,10517300,10517320)


def deliver_book(store,state,tid):
    offer=Offer('story.20023',tid,1,'points',0,1)
    store._offer(offer)
    store._deliver(state,offer,1)


def book_mail(actor,record,expires):
    mail_id=int.from_bytes(hashlib.sha256(f'story:20023:{actor}'.encode()).digest()[:8],'big')
    return dict(id=mail_id,sender='燕南飞',title='江湖助力',text='凤凰集相逢，赠书三卷。背包未能收下的书卷随信附上。',
                sent=record['sent'],expires=expires,read_at=record['read_at'],claimed=record['claimed'],
                attachments=[(tid,1) for tid in record['items']],story_books=True)


class MeridianGuide(SceneDialogue):
    def __init__(self,dungeon):
        super().__init__(dungeon,MERIDIAN_GUIDE)
        from story_opening import HANGZHOU
        self.routes=HANGZHOU['43436']['yan_paths']
        self.path=ScenePath(self,'10499')
        if self.step>=2:
            x,y,_,layer,*_=self.routes[int(self.step>=4)][-1]
            dungeon.c.npcs.points['10499'].update(x=x,y=y,layer=layer)

    def poll(self):
        d=self.d
        if d.store.state.travel['pending']:return []
        if self.step==self.spec.done:return d.c.instances._leave(b'meridian-guide:'+str(d.instance).encode())
        if d.store.state.powers[0][0]<=0:return []
        if self.step in (1,3):return self.path.poll(self.routes[int(self.step==3)])
        if self.step==4:
            # 三本书分别尝试入包；装不下的书同剧情完成标志一并记入角色邮箱。
            import family_drunk_mail_protocol as wire
            with transaction_lock(d.store):
                d.store.assert_current_save()
                if self.step!=4:return []
                state=copy.deepcopy(d.store.state)
                overflow=[]
                for tid in BOOKS:
                    try:deliver_book(d.store,state,tid)
                    except PurchaseError as error:
                        if str(error)!='Bag is full':raise
                        overflow.append(tid)
                if overflow:
                    state.story_opening['meridian_mail']=dict(items=overflow,sent=int(d.store.wall_clock()),read_at=0,claimed=False)
                state.story_opening['bits']=self.spec.done
                state.travel['instance']['phase']='complete'
                d.store._commit(state)
            d.mall._restore()
            packets=d.mall.snapshot_packets()
            if overflow:packets.append(wire.new_mail())
            return [*packets,self.cue(1062),self.cue(653162)]
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            if self.step==2:
                import jingmai_catalog
                with transaction_lock(d.store):
                    d.store.assert_current_save()
                    if self.step!=2:return []
                    state=copy.deepcopy(d.store.state)
                    progress=state.cultivation['jingmai']
                    nodes=progress.setdefault('nodes',[])
                    # 任脉起点是穴位表101（丹田一级），其余穴位由角色继续冲穴。
                    if not any((v['channel'],v['position'])==(1,0) for v in nodes):
                        nodes.append(dict(channel=1,position=0,level=1))
                        nodes.sort(key=lambda v:(v['channel'],v['position']))
                    state.story_opening['bits']=3
                    d.store._commit(state)
                self.next_line=0
                d.c.npcs.talking=None
                return jingmai_catalog.initial(d.mall.actor,progress)
            self.advance()
            self.next_line=0
            return []
        world=d.c.npcs
        actor=world.points['10499']['actor']
        if self.step==0:
            if actor not in world.visible:return []
            return self.dialogue([(2,[self.cue(653107),self.cue(279)]),(2,[self.cue(172)])])
        if world.talking!=actor or not world.interaction_point(actor):return []
        return self.dialogue([(10,[self.cue(489,actor)]),(9,[self.cue(188,actor)]),
                              (4,[self.cue(561),self.cue(558,actor)]),(5,[self.cue(566)])])

    def leave(self):
        return [self.cue(1028)]
