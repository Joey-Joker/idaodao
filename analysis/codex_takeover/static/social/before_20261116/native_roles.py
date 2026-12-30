"""Own local role list/create/select using native client selection and models."""
import struct,time
from pathlib import Path
from build_create_role_probe import Reader,records_from_file,grouping
from native_role_protocol import (read_actor_info,decode_create_request,decode_enter_request,
    build_login_response,build_create_response,build_enter_response)
from native_role_store import load_roles,save_roles

def wire_role(role):
    return dict(role,name=role['name'].encode('utf-8'),model=bytes.fromhex(role['model']))

class Roles:
    def __init__(self,candidate,store,emit,activate,supports,decorate,*,appearance=None,autoselect_actor=None,recover=None):
        self.emit,self.activate,self.supports,self.decorate=emit,activate,supports,decorate
        self.appearance=appearance
        self.autoselect_actor=autoselect_actor
        self.recover=recover
        self.store=Path(store);records=records_from_file(Path(candidate))
        self.scene_packets=[p for _,_,p in grouping(records)[0x320][0]]
        from native_career_speed_owner import fill_missing_back_speed
        self.scene_packets=[fill_missing_back_speed(packet) for packet in self.scene_packets]
        self.uid=None
        self.roles=load_roles(self.store)
        if self.roles is None:
            old=next(p for m,d,p in records if m==0x303 and not d)
            r=Reader(old[16:-8]);role=read_actor_info(r);r.end()
            role=dict(role,name=role['name'].decode('utf-8'),model=role['model'].hex())
            self.roles=[role];save_roles(self.store,self.roles)

    def _wire_role(self,role):
        result=wire_role(role)
        if self.appearance is not None:
            avatar=self.appearance(role)
            from role_appearance_protocol import EMPTY_AVATAR
            if avatar is not None and avatar!=EMPTY_AVATAR:result['avatar']=avatar
        return result

    def role_list(self,*,returning=False):
        if self.recover is not None:self.recover(self.roles)
        from native_autoselect_selection import wire_order
        auto=None if returning else self.autoselect_actor
        roles=wire_order(self.roles,auto)
        self.emit('local_role_list',careers=[r['career'] for r in roles],count=len(roles),
                  autoselect_actor=auto,returning=returning)
        return build_login_response(self.uid,[self._wire_role(r) for r in roles],int(time.time()))

    def handle_request(self,mid,inner):
        if mid==0x2e4:
            if len(inner)<36 or struct.unpack_from('>II',inner)!=(len(inner),0x2e4) or struct.unpack_from('>I',inner,24)[0]!=0x2e4:raise ValueError('invalid login request envelope')
            self.uid=struct.unpack_from('>I',inner,28)[0]
            return [self.role_list()]
        if mid==0x2f8:
            req=decode_create_request(inner)
            if req['uid']!=self.uid or not self.supports(req['career']):raise ValueError('unsupported local role career/owner')
            name=req['name'].decode('utf-8')
            if len(self.roles)>=10 or any(r['name']==name for r in self.roles):raise ValueError('local role list full or name already exists')
            rid=max([0x10000034fa031]+[r['actor_id'] for r in self.roles])+1
            role=dict(actor_id=rid,name=name,model=req['model'].hex(),career=req['career'],level=1,
                      map_id=10001,map_x=269200,map_y=362800,create_time=int(time.time()),newbie_flag=0)
            response=build_create_response(self._wire_role(role),req['tail'])
            self.activate(role,self.uid)  # Validate profile before committing or acknowledging.
            save_roles(self.store,[*self.roles,role]);self.roles.append(role)
            self.emit('local_role_created',actor=rid,career=role['career'],name=name)
            return [response]
        if mid==0x320:
            req=decode_enter_request(inner)
            if self.recover is not None:self.recover(self.roles)
            role=next((r for r in self.roles if r['actor_id']==req['actor_id']),None)
            if role is None or req['uid']!=self.uid:raise ValueError('selected role does not belong to local session')
            self.activate(role,self.uid)
            packets=[build_enter_response(self.uid,role['actor_id'],req['tail']) if int.from_bytes(p[4:8],'big')==0x32b else p for p in self.scene_packets]
            self.emit('local_role_selected',actor=role['actor_id'],career=role['career'])
            return self.decorate(mid,packets)
        return None
