"""原始动作书和我意凌云：背包消耗与学习状态同一次事务提交。

按原道具明确脚本和条件处理，登录时不自动学习。动作效果由 Entry 负责。
"""
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,re
from native_items import NormalItem,decode_use,build_used,build_result
from native_purchase_store import PurchaseError,transaction_lock
from skill_book_state import BOOKS,SPECIAL
from career_transfer_skills import flight_unlocks
from skill_protocol import SkillEntry,build_learn_all
import fashion_dual_idle as dual_idle
import fashion_idle_slots as idle_slots

HERE=Path(__file__).resolve().parent


def _commit_learning(store,before,proposed,row):
    with transaction_lock(store):
        if store.state is not before:raise PurchaseError('学习期间角色存档已更新')
        store.assert_current_save()
        now=store.mono_clock()
        if now<before.gift_ready_at.get(row['id'],0):raise PurchaseError('技能书使用冷却')
        if row['cooldown']>0:
            proposed.gift_ready_at={tid:deadline for tid,deadline in proposed.gift_ready_at.items() if deadline>now}
            proposed.gift_ready_at[row['id']]=now+row['cooldown']/1000
        store._commit(proposed)


@lru_cache(maxsize=1)
def rules():
    rows=json.loads((HERE/'static/gifts/item_gift_rows.json').read_bytes())['items'];result={}
    for tid in BOOKS:
        row=rows[str(tid)];script=row['other_effect']
        pairs={int(c):int(s)for c,s in re.findall(r'GetActorCareer\(\)\s*==\s*(\d+)\s*then\s*LearnSpell\((\d+)\)',script)}
        expected={c:s for c,s in SPECIAL.items()if tid==2490080 or c<=9}
        if(row['id']!=tid or row['min_level']!=50 or row['max_level']!=0 or row['use_num']!=1
           or row['careers']!=[-1]or row['batch_max']!=1 or row['cooldown']!=200
           or not script.startswith('LearnSpell(1200000) ')or pairs!=expected
           or len(re.findall(r'LearnSpell\(',script))!=len(pairs)+1):
            raise ValueError('Original special-jump book source changed')
        result[tid]=dict(row,pairs=pairs)
    return result


class SkillBooks:
    def __init__(self,mall,role,nonce,emit,*,prepare_profile,post_commit,profile_provider):
        if mall.actor!=role['actor_id']:raise ValueError('Skill book actor mismatch')
        self.mall=mall;self.role=role;self.nonce=nonce;self.emit=emit
        self.prepare_profile=prepare_profile;self.post_commit=post_commit;self.profile_provider=profile_provider

    def _learning(self,profile):
        from native_career_max_ranks import upgrade_entries
        return build_learn_all(self.mall.actor,upgrade_entries([SkillEntry(**r)for r in profile['skill_entries']]))

    def handle_request(self,mid,inner):
        if mid==dual_idle.SET:return dual_idle.set_slots(self.mall.store,self.mall.actor,inner)
        if mid==dual_idle.QUERY:return dual_idle.query(self.mall.store,self.mall.actor,inner)
        if mid==idle_slots.QUERY:return idle_slots.query(self.mall.store,self.mall.actor,inner)
        if mid==idle_slots.SET:return idle_slots.set_slots(self.mall.store,self.mall.actor,inner)
        if mid!=0x3e80 or len(inner)<29 or inner[28]not in(3,7,8):return None
        request=decode_use(inner)
        if int.from_bytes(inner[16:24],'big')!=self.mall.actor:return []
        store=self.mall.store;before=store.state;progress=before.skill_books
        flight_unlocks(before,self.role['career'])
        token=hashlib.sha256(self.nonce.encode()+b'\0'+bytes(inner)).hexdigest()
        literal=self._literal(request,inner,token)
        if literal is not None:return literal
        if 'receipt'in progress and progress['receipt']['token']==token:
            r=progress['receipt']
            profile=self.profile_provider();extra=[]
            if not set(progress['unlocks'])<=set(profile['skills']):
                profile=self.prepare_profile(store.state);extra=self.post_commit(profile)or[]
            return [*self.mall.snapshot_packets(),self._learning(profile),*extra,
                    build_used(r['template_id'],1,r['bound']),build_result(3,0,r['template_id'],r['callback'])]
        source=self.mall.items.bag.items.get((request['container'],request['position']))
        if type(source)is not NormalItem or source.template_id not in BOOKS:return None
        try:
            row=rules()[source.template_id];career=self.role['career']
            if(request['action']!=3 or request['container']!=2 or request['batch']not in(0,1)
               or request['target_type']!=0 or any(request['target'])or request['reward']
               or request['slots']or request['amounts']or source.subtype!=0):
                raise PurchaseError('unverified_book_use_shape')
            if self.role['level']<row['min_level']:raise PurchaseError('original_character_level50_required')
            if career not in row['pairs']:raise PurchaseError('original_book_career_branch_missing')
            pair=[1200000,row['pairs'][career]];current=self.profile_provider()
            if set(pair)<=set(current['skills']):raise PurchaseError('本门派我意凌云已学习，无需重复使用')
            proposed=copy.deepcopy(before)
            original=next((i for i in proposed.items if i.guid==source.guid),None)
            if original!=source:raise PurchaseError('book_differs_from_authoritative_bag')
            proposed.items.remove(original)
            if source.count>1:proposed.items.append(replace(source,count=source.count-1))
            proposed.skill_books=dict(progress,career=career,unlocks=pair,receipt=dict(token=token,
                template_id=source.template_id,guid=source.guid,bound=int(bool(source.flags&1)),callback=request['callback']))
            profile=self.prepare_profile(proposed)
            # Full original learning definitions must exist before consuming.
            # A partial historical prefix is never promoted to a new skill.
            if not set(pair)<=set(profile['skills']):raise PurchaseError('original_book_learning_definition_missing')
            packet=self._learning(profile)
            replies=[*self.mall.snapshot_packets(proposed),packet,
                build_used(source.template_id,1,int(bool(source.flags&1))),
                build_result(3,0,source.template_id,request['callback'])]
            _commit_learning(store,before,proposed,row)
        except (ValueError,KeyError,OSError)as error:
            self.emit('skill_book_rejected',actor=self.mall.actor,template_id=source.template_id,reason=str(error))
            return [build_result(request['action'],-120008,source.template_id,request['callback'])]
        # Publish only after the same atomic writer has persisted bag+unlocks.
        self.mall._restore();extra=self.post_commit(profile)
        self.emit('skill_book_learned',actor=self.mall.actor,template_id=source.template_id,
                  consumed=1,learned=pair,hidden_leaves_granted=[],quest_state_changed=False)
        return [*replies,*[p for p in(extra or[])if int.from_bytes(p[4:8],'big')!=0x187]]

    def _literal(self,request,inner,token):
        from literal_skill_books import material,condition_skills
        from wardrobe_achievements import book_refresh_packets
        store=self.mall.store;before=store.state;progress=before.skill_books.get('literal',dict(items=[],receipts={}))
        receipt=progress['receipts'].get(token)
        if receipt is not None:
            profile=self.prepare_profile(store.state);extra=self.post_commit(profile)or[]
            return [*self.mall.snapshot_packets(),self._learning(profile),
                    *[p for p in extra if int.from_bytes(p[4:8],'big')!=0x187],
                    build_used(receipt['template_id'],1,receipt['bound']),
                    build_result(3,0,receipt['template_id'],receipt['callback']),
                    *book_refresh_packets(store.state,self.role['career'],receipt['template_id'])]
        source=self.mall.items.bag.items.get((request['container'],request['position']))
        if type(source)is not NormalItem:return None
        row=material()['books'].get(source.template_id)
        if row is None:return None
        try:
            if(request['action']!=3 or request['container']!=2 or request['batch']not in(0,1)
               or request['target_type']!=0 or any(request['target'])or request['reward']
               or request['slots']or request['amounts']or source.subtype!=0
               or row['use_num']!=1 or row['batch_max']!=1):
                raise PurchaseError('unverified_literal_book_use_shape')
            if self.role['level']<row['min_level']or row['max_level']and self.role['level']>row['max_level']:
                raise PurchaseError('original_book_character_level_required')
            gender={0:1,1:2,2:3}[int.from_bytes(bytes.fromhex(self.role['model'])[:4],'big')]
            if row['sex']and gender not in row['sex']:raise PurchaseError('original_book_gender_required')
            if row['careers']!=[-1]and self.role['career']not in row['careers']:
                raise PurchaseError('original_book_career_required')
            current_profile=self.profile_provider()
            current=set(current_profile['skills'])|set(current_profile.get('_literal_book_skills',()))
            gate=condition_skills(row['condition'])
            if set(row['learns'])<=current or gate and set(gate)<=current:
                raise PurchaseError('此动作已学会，无需重复使用')
            if len(progress['receipts'])>=4096:raise PurchaseError('literal_book_receipt_capacity')
            proposed=copy.deepcopy(before)
            original=next(i for i in proposed.items if i.guid==source.guid)
            if original!=source:raise PurchaseError('book_differs_from_authoritative_bag')
            proposed.items.remove(original)
            if source.count>1:proposed.items.append(replace(source,count=source.count-1))
            learned=copy.deepcopy(progress);learned['items']=sorted(set(learned['items'])|{source.template_id})
            learned['receipts'][token]=dict(template_id=source.template_id,guid=source.guid,
                bound=int(bool(source.flags&1)),callback=request['callback'])
            proposed.skill_books['literal']=learned
            profile=self.prepare_profile(proposed)
            if not set(row['learns'])<=set(profile['_literal_book_skills']):raise PurchaseError('original_book_learning_definition_missing')
            packet=self._learning(profile)
            replies=[*self.mall.snapshot_packets(proposed),packet,
                     build_used(source.template_id,1,int(bool(source.flags&1))),
                     build_result(3,0,source.template_id,request['callback'])]
            _commit_learning(store,before,proposed,row)
        except (ValueError,KeyError,OSError)as error:
            self.emit('skill_book_rejected',actor=self.mall.actor,template_id=source.template_id,reason=str(error))
            return [build_result(request['action'],-120008,source.template_id,request['callback'])]
        self.mall._restore();extra=self.post_commit(profile)or[]
        self.emit('skill_book_learned',actor=self.mall.actor,template_id=source.template_id,
                  consumed=1,learned=row['learns'],hidden_leaves_granted=[],quest_state_changed=False)
        return [*replies,*[p for p in extra if int.from_bytes(p[4:8],'big')!=0x187],
                *book_refresh_packets(store.state,self.role['career'],source.template_id)]
