"""Own local role list/create/delete/select using native client selection and models."""
import struct,time
from contextlib import nullcontext
from pathlib import Path
from build_create_role_probe import Reader,records_from_file,grouping
from native_role_protocol import (read_actor_info,decode_create_request,decode_enter_request,
    DELETE_ROLE,RESTORE_ROLE,DELETE_RESULT,DELAY_DELETE_RESULT,RESTORE_RESULT,
    decode_delete_request,build_delete_response,
    build_login_response,build_create_response,build_enter_response,build_server_identity)
from native_role_store import DELETE_TIMES,MAX_ROLES,load_role_store,load_roles,save_roles

# RoleRuntimeCfgTable: delay deletion from level 30, protect after recovery.
DELAY_LEVEL,DELAY_SECONDS,PROTECT_SECONDS,MAX_PENDING=30,604800,43200,5
REJECTED=-120008

def wire_role(role):
    return dict(role,name=role['name'].encode('utf-8'),model=bytes.fromhex(role['model']))

class Roles:
    def __init__(self,candidate,store,emit,activate,supports,decorate,*,appearance=None,social=None,autoselect_actor=None,recover=None,ownership=nullcontext):
        self.emit,self.activate,self.supports,self.decorate=emit,activate,supports,decorate
        self.appearance=appearance
        self.social=social
        self.autoselect_actor=autoselect_actor
        self.recover=recover
        self.ownership=ownership
        self.entered=False
        self.store=Path(store);records=records_from_file(Path(candidate))
        self.scene_packets=[p for _,_,p in grouping(records)[0x320][0]]
        from native_career_speed_owner import fill_missing_back_speed
        self.scene_packets=[fill_missing_back_speed(packet) for packet in self.scene_packets]
        self.uid=None
        from native_role_rename import RoleRename
        self.rename=RoleRename(self.store,emit)
        from native_role_face import RoleFace
        self.face=RoleFace(self.store,emit)
        self.roles=load_roles(self.store)
        if self.roles is None:
            old=next(p for m,d,p in records if m==0x303 and not d)
            r=Reader(old[16:-8]);role=read_actor_info(r);r.end()
            role=dict(role,name=role['name'].decode('utf-8'),model=role['model'].hex())
            self.roles=[role];save_roles(self.store,self.roles)

    def _wire_role(self,role):
        result=wire_role(role)
        if self.social is not None:result.update(self.social(role))
        if self.appearance is not None:
            avatar=self.appearance(role)
            from role_appearance_protocol import EMPTY_AVATAR
            if avatar is not None and avatar!=EMPTY_AVATAR:result['avatar']=avatar
        return result

    def role_list(self,*,returning=False):
        self._refresh_edits()
        if self.recover is not None:self.recover(self.roles)
        from native_autoselect_selection import wire_order
        auto=None if returning else self.autoselect_actor
        if auto is None:
            roles=sorted(self.roles,key=lambda r:r.get('last_login',0),reverse=True)
        else:
            roles=wire_order(self.roles,auto)
        self.emit('local_role_list',careers=[r['career'] for r in roles],count=len(roles),
                  autoselect_actor=auto,returning=returning)
        response=build_login_response(self.uid,[self._wire_role(r) for r in roles],int(time.time()))
        if returning:self.entered=False
        return response

    def _refresh_edits(self):
        from native_purchase_store import purchase_save_guard
        with purchase_save_guard:
            saved,last=load_role_store(self.store)
            if saved is None:raise ValueError('Missing local role store')
            now=int(time.time())
            current=[r for r in saved if 'delete_at' not in r or r['delete_at']>now]
            changed=len(current)!=len(saved)
            for row in current:
                if 'delete_protect_until' in row and row['delete_protect_until']<=now:
                    del row['delete_protect_until'];changed=True
            if changed:save_roles(self.store,current)
            # Keep live role references, but take membership and order from disk.
            previous={r['actor_id']:r for r in self.roles}
            for i,row in enumerate(current):
                role=previous.get(row['actor_id'])
                if role is not None:
                    for key in DELETE_TIMES:role.pop(key,None)
                    role.update(row);current[i]=role
            self.roles=current
            return last

    def _delete(self,mid,inner):
        from native_purchase_store import purchase_save_guard
        from native_raid_team import TeamRejected
        req=decode_delete_request(mid,inner)
        actor,tail=req['actor_id'],req['tail']
        restore=mid==RESTORE_ROLE
        def reject(reason):
            self.emit('local_role_delete_rejected',actor=actor,reason=reason)
            reply=RESTORE_RESULT if restore else DELETE_RESULT
            return [build_delete_response(reply,actor,tail,result=REJECTED)]

        displayed=next((r for r in self.roles if r['actor_id']==actor),None)
        if self.entered or req['uid']!=self.uid or displayed is None:return reject('selection')
        try:
            with self.ownership(actor):
                if not restore and self.social and self.social(displayed).get('family_duty')==1:
                    return reject('family_leader')
                with purchase_save_guard:
                    self._refresh_edits()
                    role=next((r for r in self.roles if r['actor_id']==actor),None)
                    if role is None:return reject('missing')
                    now=int(time.time())
                    updated=dict(role)
                    if restore:
                        if role.get('delete_at',0)<=now:return reject('not_pending')
                        del updated['delete_at']
                        updated['delete_protect_until']=deadline=now+PROTECT_SECONDS
                        reply=RESTORE_RESULT
                    elif 'delete_protect_until' in role:return reject('protected')
                    elif 'delete_at' in role:
                        return [build_delete_response(DELAY_DELETE_RESULT,actor,tail,deadline=role['delete_at'])]
                    elif role['level']>=DELAY_LEVEL:
                        if sum('delete_at' in r for r in self.roles)>=MAX_PENDING:return reject('pending_limit')
                        updated['delete_at']=deadline=now+DELAY_SECONDS
                        reply=DELAY_DELETE_RESULT
                    else:
                        reply,deadline=DELETE_RESULT,0
                    response=build_delete_response(reply,actor,tail,deadline=deadline)
                    if reply==DELETE_RESULT:proposed=[r for r in self.roles if r is not role]
                    else:proposed=[updated if r is role else r for r in self.roles]
                    save_roles(self.store,proposed)
                    self.roles=proposed
                    if actor==self.autoselect_actor:self.autoselect_actor=None
        except TeamRejected:return reject('online')
        except OSError as error:return reject(str(error))
        self.rename.clear()
        self.emit('local_role_restored' if restore else 'local_role_deleted' if not deadline else 'local_role_delete_pending',
                  actor=actor,deadline=deadline)
        return [response]

    def handle_request(self,mid,inner):
        if mid==0x2e4:
            if len(inner)<36 or struct.unpack_from('>II',inner)!=(len(inner),0x2e4) or struct.unpack_from('>I',inner,24)[0]!=0x2e4:raise ValueError('invalid login request envelope')
            self.uid=struct.unpack_from('>I',inner,28)[0]
            self.rename.clear()
            return [self.role_list()]
        if mid in (DELETE_ROLE,RESTORE_ROLE):return self._delete(mid,inner)
        if mid==0x2f8:
            self.rename.clear();last=self._refresh_edits()
            req=decode_create_request(inner)
            if req['uid']!=self.uid or not self.supports(req['career']):raise ValueError('unsupported local role career/owner')
            name=req['name'].decode('utf-8')
            if len(self.roles)>=MAX_ROLES or any(r['name']==name for r in self.roles):raise ValueError('local role list full or name already exists')
            rid=max(0x10000034fa031,last)+1
            role=dict(actor_id=rid,name=name,model=req['model'].hex(),career=req['career'],level=1,
                      map_id=10001,map_x=269200,map_y=362800,create_time=int(time.time()),newbie_flag=0,
                      shengyuan_eligible=True)
            if req['career']==11:
                from story_opening import SNOW_START
                role.update(map_id=SNOW_START['map_id'],map_x=SNOW_START['x'],map_y=SNOW_START['y'])
            response=build_create_response(self._wire_role(role),req['tail'])
            from native_purchase_store import purchase_save_guard
            with self.ownership(rid):
                self.activate(role,self.uid)  # Validate profile before committing or acknowledging.
                with purchase_save_guard:
                    # Activation can take time. Merge against the latest selection list.
                    if self._refresh_edits()>=rid:raise ValueError('Local role RID already allocated')
                    save_roles(self.store,[*self.roles,role]);self.roles.append(role)
            self.emit('local_role_created',actor=rid,career=role['career'],name=name)
            return [response]
        if mid==0x320:
            req=decode_enter_request(inner)
            if not self.rename.has_reservation(req['actor_id']):
                self.rename.clear()
            with self.ownership(req['actor_id']):
                self._refresh_edits()
                if self.recover is not None:self.recover(self.roles)
                role=next((r for r in self.roles if r['actor_id']==req['actor_id']),None)
                if role is None or req['uid']!=self.uid:raise ValueError('selected role does not belong to local session')
                if 'delete_at' in role:return [build_enter_response(self.uid,role['actor_id'],req['tail'],REJECTED)]
                self.activate(role,self.uid)
                self.entered=True
                try:
                    from native_purchase_store import purchase_save_guard
                    with purchase_save_guard:
                        latest=max((r.get('last_login',0) for r in self.roles),default=0)
                        stamp=max(int(time.time()),latest+1)
                        updated=[dict(r,last_login=stamp) if r['actor_id']==role['actor_id'] else r for r in self.roles]
                        save_roles(self.store,updated)
                        self.roles=updated
                        role['last_login']=stamp
                except OSError:
                    pass
            packets=[build_enter_response(self.uid,role['actor_id'],req['tail']) if int.from_bytes(p[4:8],'big')==0x32b else p for p in self.scene_packets]
            packets.append(build_server_identity())
            self.emit('local_role_selected',actor=role['actor_id'],career=role['career'])
            return self.decorate(mid,packets)
        return None
