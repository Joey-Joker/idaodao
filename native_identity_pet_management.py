"""Owned PET rename/release, one existing identity transaction per change.

Rename is temporarily free by an explicit offline policy. The original server
fee remains UNRESOLVED; no claim of original free renaming is made. Native UI
already confirms live release/dead burial before sending the same delete tag.
"""
import identity_pet_management_protocol as wire
import identity_hunting_pet_protocol as pet_wire

POLICY='offline-pet-management-free-rename-unrecovered-original-fee-v1'
POLICY_METADATA=dict(policy=POLICY,rename_price=0,original_rename_fee='unresolved',
                     native_name_max_utf8_bytes=31,original_delete_lock_rules='unresolved')


class Management:
    def __init__(self,pets):
        self.pets=pets;self.h=pets.h;self.c=pets.c

    def _reply(self,command,*,error=0):
        method=wire.rename_reply if command['action']=='rename_pet'else wire.delete_reply
        return method(command['rid'],error=error)

    def _current(self,command,state):
        """Never replay a saved old name, birth, deletion or follow animation."""
        row=state['owned'].get(str(command['rid']))
        if row is None:
            return [self._reply(command,error=wire.ERROR_NOT_EXIST),pet_wire.pet_bag(state['owned'].values())]
        packets=[self._reply(command)]
        if command['action']=='rename_pet':packets.append(wire.info_sync(row))
        return [*packets,pet_wire.pet_bag(state['owned'].values())]

    def handle_request(self,mid,inner):
        if mid!=0x48db or not isinstance(inner,(bytes,bytearray))or len(inner)<29 or inner[28]not in(2,5):return None
        if int.from_bytes(inner[16:24],'big')!=self.h.mall.actor:return []
        try:command=wire.decode_request(inner,self.h.mall.actor)
        except(ValueError,TypeError,KeyError)as error:
            self.h.emit('identity_pet_management_rejected',phase='protocol',reason=str(error));return []
        try:
            # This checks the PLAYER's living loaded owner scope. Dead pets
            # still use the original burial action; do not infer a pet gate.
            self.pets._scope();state=self.pets.state
            operation='pet_management_'+command['action']
            old=self.h.tx.previous(operation,command,inner)
            if old is not None:return self._current(command,state)
            key=str(command['rid']);row=state['owned'].get(key)
            if row is None:return self._current(command,state)
            stages=();propagation_state=None
            if command['action']=='rename_pet':
                if row['name']==command['name']:return self._current(command,state)
                row['name']=command['name']
                packets=[wire.rename_reply(row['rid']),wire.info_sync(row),pet_wire.pet_bag(state['owned'].values())]
            else:
                packets=[]
                if state['following']and state['following']['rid']==row['rid']:
                    packets,state,_=self.pets._advance()
                    row=state['owned'][key]
                    from achievement_progress import pet_life_stages
                    stages=pet_life_stages(self.pets._identity(state))
                if state['following']and state['following']['rid']==row['rid']:
                    # Drop the complete cost anchor in the SAME persisted
                    # proposal. No visual cancel can escape a failed commit.
                    state['following']={}
                    packets.append(pet_wire.skill_reply(row['rid'],90041,self.h.mall.actor))
                del state['owned'][key];del state['origins'][key]
                propagation=self.pets.propagation;pending=propagation.state
                generations=[generation for generation,ticket in pending['tickets'].items()
                             if ticket['status']=='pending'and any(parent['rid']==command['rid']for parent in ticket['parents'])]
                if generations:
                    propagation_state=propagation.cancel_pending(pending,generations,operation,inner,propagation._now())
                # Cage receipts intentionally survive release, preventing old
                # adoption requests from resurrecting the released generation.
                packets.extend([wire.delete_reply(row['rid']),wire.delete_notify(row['rid']),pet_wire.pet_bag(state['owned'].values())])
            result=self.pets._commit(state,operation,command,inner,packets=packets,pet_life_stages=stages,propagation_state=propagation_state)
            self.h.emit('identity_pet_managed',action=command['action'],pet=key,policy=POLICY,
                        original_rename_fee='unresolved',charged=0)
            return result
        except OSError as error:
            self.h.emit('identity_pet_management_io_failure',action=command['action'],reason=str(error),policy=POLICY)
        except(ValueError,TypeError,KeyError)as error:
            self.h.emit('identity_pet_management_rejected',action=command['action'],phase='scope_or_commit',reason=str(error))
        # No success/sync/cancel packets after a failed transaction. These are
        # exact original errors; do not borrow the breeding-system-busy error.
        code=wire.ERROR_CANNOT_SET_NAME if command['action']=='rename_pet'else wire.ERROR_INVALID_REQUEST
        return [self._reply(command,error=code)]
