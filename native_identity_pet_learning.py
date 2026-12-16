"""消耗原始兽诀，学习已接入实际效果的宠物技能。"""
import identity_hunting_pet_catalog as catalog
import identity_hunting_pet_protocol as wire
from identity_pet_management_protocol import info_sync
from native_items import NormalItem
from native_purchase_store import transaction_lock
from personal_mail import MAIL_SKILL
from pet_lifetime import require_alive


SHOP_SKILL = 10061
LUCK_SKILLS = frozenset(range(10091, 10096))
LEARNABLE_SKILLS = frozenset((10001, MAIL_SKILL, 10051, SHOP_SKILL, 10071, 10081, 10101)) | LUCK_SKILLS
ERROR_INVALID_REQUEST = -135003
ERROR_NOT_OWNED = -135009
ERROR_DEAD = -135010
ERROR_SKILL_GROUP = -135012
ERROR_SKILL_COUNT = -135013
ERROR_SKILL_POOL = -135014
ERROR_LEVEL_CAP = -135016
ERROR_MISSING_BOOK = -135034


class PetLearning:
    def __init__(self, pets):
        self.pets = pets

    def learn(self, command, inner):
        host = self.pets.h
        store = host.mall.store
        rid, skill_id = command['rid'], command['skill_id']

        def rejected(error):
            return [wire.learn_reply(rid, skill_id, error=error)]

        if skill_id not in LEARNABLE_SKILLS:
            return rejected(ERROR_INVALID_REQUEST)
        operation = 'pet_learn_skill'
        try:
            with transaction_lock(store):
                self.pets._scope()
                store.assert_current_save()
                state = self.pets.state
                pet = state['owned'].get(str(rid))
                if pet is None:
                    return rejected(ERROR_NOT_OWNED)
                now = int(host.clock())
                try:
                    require_alive(pet, now)
                except ValueError:
                    return rejected(ERROR_DEAD)
                learned = pet['common_skills']
                reply = wire.learn_reply(rid, skill_id)
                if host.tx.previous(operation, command, inner) is not None:
                    return [reply, info_sync(pet), *host.mall.snapshot_packets(),
                            *host.attribute_packets(force=False)]
                definitions = catalog.skills()
                skill = definitions[skill_id]
                pool = catalog.row(pet['type_id'])['arrays']
                pool_skill_id = 10091 if skill_id in LUCK_SKILLS else skill_id
                if pool_skill_id not in pool['mCommSkillArray']:
                    return rejected(ERROR_SKILL_POOL)
                level = int(skill['iSkillLv'])
                group = int(skill['iSkillGroup'])
                existing = next((entry for entry in learned
                                 if int(definitions[entry['skill_id']]['iSkillGroup']) == group), None)
                if existing is not None:
                    current = definitions[existing['skill_id']]
                    if int(current['iNextSkillID']) != skill_id:
                        return rejected(ERROR_LEVEL_CAP if existing['skill_id'] == skill_id else ERROR_SKILL_GROUP)
                    if level > existing['max_level']:
                        return rejected(ERROR_LEVEL_CAP)
                    learned[learned.index(existing)] = {'skill_id': skill_id, 'max_level': existing['max_level']}
                else:
                    if level != 1:
                        return rejected(ERROR_SKILL_GROUP)
                    if len(learned) >= pet['max_common_skills']:
                        return rejected(ERROR_SKILL_COUNT)
                    index = pool['mCommSkillArray'].index(pool_skill_id)
                    learned.append({'skill_id': skill_id, 'max_level': pool['mCommSkillMaxLvArray'][index]})
                item_id = int(skill.get('iLearnCostItemID', 0))
                amount = int(skill['iLearnCostItemCnt'])
                debit = None
                if amount:
                    if not item_id:
                        raise ValueError('Pet skill item cost is missing its template')
                    book = min((item for item in store.state.items if type(item) is NormalItem
                                and item.template_id == item_id and item.subtype == 0
                                and item.count >= amount and (not item.expire_time or item.expire_time > now)),
                               key=lambda item: (not bool(item.flags & 1), item.position), default=None)
                    if book is None:
                        return rejected(ERROR_MISSING_BOOK)
                    debit = dict(container=book.container, slot=book.position, uid=book.guid,
                                 template_id=item_id, expected_amount=book.count,
                                 expected_flags=book.flags, amount=amount)
                money = int(skill.get('iLearnCostMoney', 0))
                costs = {'silver_total': money} if money else None
                return self.pets._commit(state, operation, command, inner,
                                         packets=[reply, info_sync(pet)],
                                         consumes=[] if debit is None else [debit], costs=costs)
        except (ValueError, OSError) as error:
            host.emit('identity_pet_learn_rejected', pet=rid, skill=skill_id, reason=str(error))
            return rejected(ERROR_INVALID_REQUEST)
