"""Approved offline-original-table pet breeding quote, no production mutation.

The client supplies original gates and raw probability fields. Percentage units,
draw order,50:50 parent fallback, averaged purity and self actor/actor provenance
are explicit local policy. Actual skill rolls occur when the cage is adopted
from the offspring's original pool; no parent's learned skills are inherited.
"""
import copy
import hashlib
import re
import identity_pet_propagation_catalog as definitions
import identity_pet_cage_catalog as cages
import identity_pet_cage_extension as extension
import identity_hunting_pet_catalog as pets

POLICY = 'offline-original-table-pet-propagation-v1'


def _draw(token, label, maximum=100):
    return int.from_bytes(hashlib.sha256((token+':'+label).encode('ascii')).digest(),'big') % maximum


def quote_breed(owned,male_rid,female_rid,*,now,self_propagation,
                free_bag_slots,silver_balance,token,actor):
    if type(token) is not str or re.fullmatch(r'(?:[0-9a-f]{32}|[0-9a-f]{64}|id_[0-9a-f]{64})',token) is None:
        raise ValueError('frozen server pet breeding token required')
    if type(actor) is not int or not 1 <= actor < 2**64:
        raise ValueError('owner actor U64')
    quote = definitions.qualify_pair(owned,male_rid,female_rid,now=now,
        self_propagation=self_propagation,free_bag_slots=free_bag_slots,silver_balance=silver_balance)
    parents = [owned[str(male_rid)],owned[str(female_rid)]]
    for parent in parents:
        if type(parent.get('purity_value')) is not int or not 0 <= parent['purity_value'] < 2**31:
            raise ValueError('original parent nonnegative I32 purity')
    row = quote['definition']['row']
    for key in ('iTwinsProb','iNewChildProb'):
        if not 0 <= row[key] <= 100:
            raise ValueError('offline percentage policy requires original0..100 field')
    count = 2 if _draw(token,'twins') < row['iTwinsProb'] else 1
    grants = []
    outputs = []
    provenance = []
    for index in range(count):
        new = bool(row['iNewChildPetID']) and _draw(token,f'child{index}:new') < row['iNewChildProb']
        parent_index = None if new else _draw(token,f'child{index}:parent',2)
        pid = row['iNewChildPetID'] if new else parents[parent_index]['type_id']
        resource = pets.row(pid)['original']
        cage = cages.for_pet(pid)
        minimum = int(resource['iPurityMin'])
        average = (parents[0]['purity_value']+parents[1]['purity_value'])//2
        # Original table has no iPurityMax. Use only its proved lower bound and
        # wireI32 overflow bound; never label INT_MAX an original gameplay max.
        purity = max(minimum,average)
        if not 0 <= purity < 2**31:
            raise ValueError('offspring purity I32 bounds')
        pet_pro = extension.validate_item(cage['template_id'],dict(invitor_actor=actor,acceptor_actor=actor,purity_value=purity))
        grants.append(dict(template_id=cage['template_id'],amount=1,flags=1,pet_pro=pet_pro))
        outputs.append(dict(item_id=cage['template_id'],purity_value=purity))
        provenance.append(dict(index=index,pet_id=pid,new_child=new,parent_index=parent_index,
            original_min_purity=minimum,max_purity=None,wire_max_purity=2**31-1,
            purity_policy='parent-mean-floor-with-original-minimum-only',
            skill_policy='offspring-original-pool-on-adoption-no-parent-skill-inheritance'))
    after = copy.deepcopy(owned)
    for rid in (male_rid,female_rid):
        after[str(rid)]['propagate_count'] += 1
    return dict(expected_owned=copy.deepcopy(owned),owned_after=after,costs={'silver':quote['definition']['amount']},cage_grants=grants,
        outputs=outputs,policy=POLICY,provenance=dict(token=token,actor=str(actor),at=now,
        original_pair_row=row['Id'],matched_original_pair=quote['definition']['matched'],
        source_sha256=definitions.SOURCE_SHA256,probability_units='offline-percent',
        order='twins-once-then-independent-child-new-then-parent-fallback',
        actor_pair_policy='offline-self-owner-in-both-original-actor-fields',
        parents=[dict(rid=str(p['rid']),type_id=p['type_id'],propagate_count_before=p['propagate_count'],
                      propagate_count_after=p['propagate_count']+1,purity_value=p['purity_value'])for p in parents],
        children=provenance))
