"""Per-connection native role selection and isolated career gameplay handlers."""
from pathlib import Path
from collections import deque
from time import time
import copy
import uuid
from career_profiles import load_profiles
from career_transfer_protocol import DUAL_CAREER_REQUESTS, START_REQ as CONFIRM_CAREER_TRANSFER
from native_roles import Roles
from native_role_face import CHANGE_GENDER, RESET as RESET_FACE, reject_gender_change
from native_appearance_unlock import QUERY as APPEARANCE_UNLOCK_QUERY, UNLOCK as APPEARANCE_UNLOCK
from native_role_protocol import RENAME_PRELOCK,RENAME_CONFIRM,role_used_name
from role_scene import build_role_scene
from native_movement_state import MovementState
from native_map_exploration import initial as map_exploration_initial
from native_sailing_quests import chart_ports
from native_tongxin_protocol import QUERY as TONGXIN_QUERY, handle_query as tongxin_query
from native_jinlan_protocol import data_sync as jinlan_data_sync
import housing_legacy_protocol
import housing_legacy_scene
import housing_legacy_permissions
import housing_legacy_bookshelf
from housing_legacy_bath import REQUESTS as LEGACY_BATH_REQUESTS
from housing_placement_protocol import LEGACY_EDIT
import housing_construction
import qinglong_activity_protocol
import tianji_activity_protocol
import native_flower_gifts

def create_career_handlers(candidate,emit,*,terrain=None,autoselect_actor=None,team_registry=None,youyu_casts=None,player_combat=None,partner_record_projection=None):
    from native_gameplay import Skills,Items,HERE
    from native_shenbing_ground import GroundCast
    from native_shenbing_dabei import DabeifuCast
    from native_fashion_summons import FashionSummons
    from native_wenxin_tree import WenxinTrees
    from native_starlight_summons import StarlightSummons
    from native_white_egret_summons import WhiteEgretSummons
    from native_fashion_spatial_cast import SpatialCast
    profiles=load_profiles()
    level_profiles={1:profiles}
    class Coordinator:
        def __init__(self):
            self.connection=None;self.puppet_runtime=None;self.sister_runtime=None
            self.shared_npc=None;self._shared_npc_requests=deque()
            self.fashion_youyu=None
            self.player_combat=None;self._player_requests=deque()
            self._youyu_requests=deque()
            self._next_response=None
            from native_dungeon_runtime import expanded_enabled
            self.expanded=expanded_enabled(HERE)
            self.clear_role()
            self.roles=Roles(candidate,HERE/'offline_roles.json',emit,self.activate,lambda c:c in profiles,self.decorate,
                             appearance=self.role_appearance,social=self.role_social_fields,
                             autoselect_actor=autoselect_actor,recover=self.recover_role_levels)
        def role_social_fields(self,role):
            from native_social import role_fields
            return role_fields(HERE,role)
        def confirm_career_transfer(self,inner):
            from actor_experience_rewards import recovery_policies
            from career_transfer_protocol import decode_request,start_result
            from career_transfer_rules import TRANSFER_REJECTED,confirmation_issue
            from native_role_store import load_roles
            from native_system_chat import build_system_chat
            from role_appearance_protocol import EMPTY_AVATAR
            from role_appearance_store import load_state

            try:command=decode_request(CONFIRM_CAREER_TRANSFER,inner)
            except ValueError:return []
            owner=int.from_bytes(inner[16:24],'big')
            if (command.uid!=self.roles.uid or owner not in (0,command.actor_id)
                or self.role is not None and self.role['actor_id']!=command.actor_id):
                return []
            now=int(time())
            try:
                role=next((row for row in load_roles(self.roles.store) or () if row['actor_id']==command.actor_id),None)
                if role is None:return []
                if self.role is None:
                    state=load_state(HERE,role,policies=recovery_policies(self.expanded))
                else:
                    store=self.active[2].store
                    now=int(store.wall_clock())
                    store.assert_current_save()
                    state=store.state
                result,message=confirmation_issue(role,state,command,now) or (
                    TRANSFER_REJECTED,'完整转职与转回尚未接通，丹药未消耗。')
            except OSError:
                result,message=TRANSFER_REJECTED,'暂时无法读取转职角色存档，丹药未消耗。'
            except ValueError as error:
                result,message=TRANSFER_REJECTED,str(error)
            return [start_result(command.actor_id,command.career,EMPTY_AVATAR,result),
                    build_system_chat(message,server_time=now)]
        def recover_role_levels(self,roles):
            from actor_experience_rewards import recover_roles,recovery_policies
            recover_roles(HERE,roles,recovery_policies(self.expanded))
        def clear_role(self):
            self._close_shared_npc('role_cleared')
            self._close_youyu('role_cleared')
            self.active=[];self.role=None;self.uid=None;self.power4_paused=True
            self.calendar=None;self.welfare=None;self.membership=None;self.monthly_welfare=None;self.festival=None
            self.partners=None
            self.children=None
            self.family=None;self.alliance=None;self.social=None;self.social_names=None;self.family_wine=None;self.family_brewing=None;self.family_drunk=None
            self.experience=None
            self.world_experience=None
            self.session_nonce=uuid.uuid4().hex
            self.sister_owner=None;self.profile=None;self.base_profile=None
            self.puppet_bridge=None;self.puppet_owner=None;self._career_puppet_owner=None
            self.instance_id=0;self.instances=None;self.yanwu=None;self.dungeon=None;self.world_mobs=None;self.identity=None
            self.mana_restore=None;self.skill_facts=None
            self.portal=None
            self.team=None;self.team_cleanup=[]
            self.scene_cleanup=[]
            self.fashion=None
            self.timed_appearance=None
            self.flower_gifts=None
            self.housing=None
            self.shenbing_ground=GroundCast(self,terrain,emit)
            self.shenbing_dabei=DabeifuCast(self,terrain,emit)
            self.fashion_summons=FashionSummons(self,terrain,emit)
            self.wenxin_trees=WenxinTrees(self,terrain,emit)
            self.starlight_summons=StarlightSummons(self,terrain,emit)
            self.white_egret_summons=WhiteEgretSummons(self,terrain,emit)
            self.fashion_spatial=SpatialCast(self,terrain,emit)
            self.movement=None;self.shadow=None;self.scene_ready=False;self.gm=None;self.npcs=None;self.npc_shops=None;self.gifts=None;self.key_boxes=None;self.bag_expansion=None;self.discard=None;self.market=None;self.shenbing=None;self.cultivation=None;self.travel=None;self.skill_books=None;self.fitting_lottery=None;self.fashion_encore=None
        def return_to_role_list(self,inner):
            from native_role_protocol import decode_logout_request
            try:request=decode_logout_request(inner)
            except ValueError:return []
            if (not self.role or request['reason']!=2 or request['actor_id']!=self.role['actor_id']
                or request['uid']!=self.uid or request['uid']!=self.roles.uid):return []
            reply=self.roles.role_list(returning=True)
            battle_cleanup=self.instances.close_family_battle_event() if self.instances else []
            furniture_cleanup=self.housing.interaction.clear() if self.housing else []
            connection=self.connection
            self._close_youyu('logout')
            if self.world_mobs:self.world_mobs.reset()
            self.close(release_connection=False)
            self.puppet_runtime=None;self.sister_runtime=None
            if terrain:terrain.deactivate()
            self.clear_role()
            if connection is not None:self.bind_connection(connection)
            emit('local_role_returned',actor=request['actor_id'])
            return [*battle_cleanup,*furniture_cleanup,reply]
        def bind_connection(self,connection):
            self.connection=connection
            terrain_binder=getattr(terrain,'bind_connection',None)
            if terrain_binder is not None:terrain_binder(connection)
            if self.puppet_runtime:self.puppet_runtime.close()
            from native_career_puppet_runtime import PuppetRuntime
            self.puppet_runtime=PuppetRuntime(self,connection,emit)
            if self.sister_runtime:self.sister_runtime.close()
            from native_career_sister_runtime import SisterRuntime
            self.sister_owner=None;self.sister_runtime=SisterRuntime(self,connection,emit)
        def send_owned_response(self,connection,packet):
            from native_longshou_party import send_owned_response as shared_npc_send
            if shared_npc_send(self,connection,packet):return True
            from native_player_combat_transfer import Packet as PlayerTransferPacket
            from native_player_combat_relation import Packet as PlayerRelationPacket
            if type(packet)in(PlayerTransferPacket,PlayerRelationPacket):
                if self.player_combat is not None:self.player_combat.send(connection,packet)
                return True
            from fashion_youyu_delivery import Packet as YouyuPacket
            from fashion_youyu_peers import Packet as YouyuPeerPacket
            from fashion_youyu_group_cleanup import Packet as YouyuCleanupPacket
            from fashion_follow_motion import Packet as FashionFollowPacket
            if type(packet)is YouyuCleanupPacket:
                if self.fashion_youyu is not None:self.fashion_youyu.send_owned_response(connection,packet)
                return True
            if type(packet)in(YouyuPacket,YouyuPeerPacket,FashionFollowPacket):
                if self.fashion_youyu is not None:self.fashion_youyu.send_owned_response(connection,packet)
                return True
            from fashion_mahjong import TilePacket
            if type(packet)is TilePacket:
                team=self.fashion_summons._online_team()
                if team is not None and packet.lease is team.lease:
                    team.registry.mahjong_tiles.send(team.lease,connection,packet)
                return True
            from fashion_ruxi import AudiencePacket
            if type(packet)is AudiencePacket:
                team=self.fashion_summons._online_team()
                if (team is not None and packet.lease is team.lease
                        and self.fashion_summons._scope()==packet.view.scope):
                    team.registry.ruxi_audience.send(team.lease,connection,packet)
                return True
            from fashion_zhuoji import ChickenPacket
            if type(packet)is ChickenPacket:
                team=self.fashion_summons._online_team()
                if team is not None and self.fashion_summons._scope()==packet.view.scope:
                    team.registry.zhuoji.send(team.lease,connection,packet)
                return True
            from fashion_xiangsi_trees import Packet as SummonViewPacket
            if type(packet)is SummonViewPacket:
                team=self.fashion_summons._online_team()
                if (team is not None and team.lease is packet.lease
                        and self.fashion_summons._scope()==packet.view.scope
                        and packet.delivery in (team.registry.xiangsi,team.registry.star_stacks,team.registry.peanuts,
                                                team.registry.rest_summons,team.registry.cannon_views,team.registry.wenxin_views)):
                    packet.delivery.send(team.lease,connection,packet)
                return True
            from native_career_image_transfer import send_owned_response as remote_image_send
            if remote_image_send(self,connection,packet):return True
            from native_career_image_team import send_owned_response as image_team_send
            if image_team_send(self,connection,packet):return True
            from native_yihua_return_owner import send_owned_response as yihua_return_send
            if yihua_return_send(self,connection,packet):return True
            from native_changsheng_shadow_owner import send_owned_response as cs_shadow_send
            if cs_shadow_send(self,connection,packet):return True
            from native_taibai_return_owner import send_owned_response as taibai_return_send
            if taibai_return_send(self,connection,packet):return True
            from native_career_image_profile import send_owned_response as image_profile_send
            if image_profile_send(self,connection,packet):return True
            from native_career_image_transport import send_owned_response as image_history_send
            if image_history_send(self,connection,packet):return True
            from native_career_sister_transport import send_owned as sister_send_owned
            if sister_send_owned(self,connection,packet):return True
            if self.puppet_runtime and self.puppet_runtime.send_owned_response(connection,packet):return True
            if self.sister_runtime and self.sister_runtime.send_owned_response(connection,packet):return True
            from native_career_entity_runtime import send_owned_response
            return send_owned_response(self,connection,packet)
        def response_sent(self,connection,packet):
            if self.fashion_youyu is not None:self.fashion_youyu.response_sent(connection,packet)
        def bind_next_response(self,callback):
            self._next_response=callback
        def _puppet_enabled(self):
            return bool(self.role and self.role.get('career')==4 and self.profile.get('_description_semantics_enabled')is True)
        def power4_scope(self):
            if (self.power4_paused or not self.scene_ready or not self.role or not self.npcs or
                len(self.active)<3 or terrain is None):return None
            state=self.active[2].store.state
            if state.powers[0][0]<=0 or state.travel.get('pending')is not None:return None
            actor=self.role['actor_id'];scene=self.npcs.scene;mid=self.npcs.map_id
            if not terrain.player_sample(scene,actor,mid):return None
            ctx=state.travel.get('instance')
            if ctx and (ctx.get('map_id')!=mid or ctx.get('phase')not in('active','complete')):return None
            return dict(actor=actor,scene=scene,map_id=mid,instance=ctx['id']if ctx else 0)
        def role_appearance(self,role):
            from role_appearance_store import load_state
            from role_fashion_projection import project_role_appearance
            from role_appearance_protocol import encode_avatar
            try:
                state=load_state(HERE,role)
                projection=project_role_appearance(role,state)
                if projection is None:return None
                equipment=projection['equipment']
                avatar=encode_avatar(equipment,ext_count=7 if any(equipment[44:]) else 0,
                    dyes=projection['equip_dyes'],tie_dyes=projection['equip_tie_dyes'])
                emit('role_appearance_synced',actor=role['actor_id'],active_set=projection['active_set'],
                     fashions=projection['selected'],caveats=projection['render_caveats'])
                return avatar
            except ValueError as error:
                # One invalid/expired outfit must not hide every other role.
                # Preserve the wardrobe and identity/model; use its base view.
                emit('role_appearance_unavailable',actor=role['actor_id'],error=str(error))
                return None
        def activate(self,role,uid):
            self._close_youyu('role_selection')
            if self.housing:self.scene_cleanup.extend(self.housing.interaction.clear())
            if self.family_drunk:self.scene_cleanup.extend(self.family_drunk.sync_free_war_ward(leaving=True))
            self.recover_role_levels([role])
            self.scene_cleanup.extend(self.fashion_summons.clear())
            self.scene_cleanup.extend(self.wenxin_trees.clear())
            self.scene_cleanup.extend(self.starlight_summons.clear())
            self.scene_cleanup.extend(self.white_egret_summons.clear())
            self.fashion_spatial.clear()
            from native_raid_team import RaidTeam
            if type(self.team)is RaidTeam:self.team.clear_effects()
            if self.sister_runtime:self.sister_runtime.close()
            self.sister_owner=None
            if self.connection is not None:
                from native_career_sister_runtime import SisterRuntime
                self.sister_runtime=SisterRuntime(self,self.connection,emit)
            from native_career_entity_runtime import reset as reset_entities
            reset_entities(self)
            if self.puppet_runtime:self.puppet_runtime.invalidate('role_selection')
            from native_buff_extra_categories import ExtraCategories
            from native_shared_buff_resources import bind_extra_categories
            category_capture=HERE/'static/combat/extra_buff_categories_bound.json'
            if category_capture.exists():bind_extra_categories(ExtraCategories(category_capture))
            self.power4_paused=True
            if self.mana_restore:self.mana_restore.reset()
            if len(self.active)>1:self.active[1].reset_power4()
            if self.identity:self.team_cleanup.extend(self.identity.close())
            if self.instances:self.team_cleanup.extend(self.instances.close_family_battle_event())
            if self.travel:self.travel.pause_instance()
            if self.dungeon:self.dungeon.cancel_intro('role_change')
            if self.world_mobs:self.world_mobs.reset()
            if terrain and hasattr(terrain,'clear_instance_ui'):terrain.clear_instance_ui()
            if (self.role==role and self.uid==uid and self.profile['level']==role['level']
                and not (self.travel and self.active[2].store.state.travel.get('instance'))):
                self.scene_ready=False
                self.scene_cleanup.extend(self.timed_appearance.leave_scene())
                if self.shadow:self.shadow.reset()
                if self.cultivation:self.cultivation.begin_client_login()
                loc=self.travel.location if self.travel else dict(x=role['map_x'],y=role['map_y'],z=0,layer=0)
                self.movement=MovementState(role['actor_id'],(loc['x'],loc['y'],loc['z'],loc['layer']))
                self.active[0].movement=self.movement
                if self.active[0].entry_skills:self.scene_cleanup.extend(self.active[0].entry_skills.clear())
                self.active[0].clear_wudu_state()
                self.active[0].seen.clear();self.active[0].pending=[]
                if self.dungeon:self.dungeon.reset()
                if self.npcs:self.npcs.reset()
                return
            if self.portal:self.portal.close();self.portal=None
            level=role['level']
            self.instance_id=0
            if level not in level_profiles:level_profiles[level]=load_profiles(level)
            self.base_profile=dict(level_profiles[level][role['career']],
                _role_gender=int.from_bytes(bytes.fromhex(role['model'])[:4],'big'))
            profile=self.base_profile;self.profile=profile
            self.movement=MovementState(role['actor_id'],(role['map_x'],role['map_y'],0,0))
            from native_zhenwu_shadow import CareerPuppet,PRESENTATION_SLOTS
            self.shadow=CareerPuppet(role,emit) if role['career'] in PRESENTATION_SLOTS else None
            self.scene_ready=False
            from native_world_npcs import WorldNpcs
            self.npcs=WorldNpcs(role,terrain,emit,expanded=self.expanded)
            self.active=[Skills(candidate,emit,profile=profile,actor=role['actor_id'],movement=self.movement),
                         Items(role['actor_id'],emit,profile=profile)]
            self.active[0].bind_power_effect(self.active[1].bag.effect_handler)
            from native_mall import attach_mall
            if self.expanded:
                from native_mall import Mall
                from native_mall_catalog import MallCatalog
                from native_all_dungeon_rewards import item_policies
                mall_catalog=MallCatalog();mall_catalog.policies=item_policies(mall_catalog.policies)
                self.active.append(Mall(self.active[1],self.session_nonce,emit,catalog=mall_catalog,role=role))
            else:self.active.append(attach_mall(self.active[1],self.session_nonce,emit,role=role))
            store = self.active[2].store
            def compose_wardrobe_profile(state):
                return self.compose_live_profile(state, fashion_now=store.wall_clock())
            profile=compose_wardrobe_profile(store.state)
            self.profile=profile;self.active[0].update_profile(profile)
            # 新角色会话的定力沿最终属性初始化，包含已学铁血征尘。
            self.active[1].bag.effect_handler.powers[3]=(profile['powers'][3],profile['powers'][3])
            from progression_state import align_powers
            align_powers(self.active[2],profile,emit)
            self.active[1].bind_power4(self.active[2].store,self.power4_scope,
                                      profile_provider=lambda:self.profile)
            from native_shenbing import Shenbing
            self.shenbing=Shenbing(self.active[2],role,self.session_nonce,emit,
                                  prepare_profile=self.prepare_shenbing_profile,
                                  post_commit=self.sync_shenbing_profile)
            from native_cultivation import Cultivation
            from cultivation_adapters import adapters
            from native_growth_profile import lingshi_power,lingshi_item_power
            from native_fusion import adapter as fusion_adapter
            systems=adapters(role)
            systems['fusion']=fusion_adapter(role,profile_provider=lambda:self.profile,
                                             hotbar_provider=self.fusion_hotbar_payload)
            self.cultivation=Cultivation(self.active[2],role,self.session_nonce,emit,
                adapters=systems,prepare_profile=self.prepare_cultivation_profile,
                post_commit=self.sync_shenbing_profile,
                lingshi_power=lambda ids:lingshi_power(self.base_profile,ids),
                lingshi_item_power=lambda tid,ext:lingshi_item_power(self.base_profile,tid,ext))
            from native_fashion import Fashion
            from native_fashion_mount import prepare as prepare_mount_change
            self.fashion=Fashion(self.active[2],role,emit,
                prepare_effects=lambda state:prepare_mount_change(self,state),
                gongli_provider=lambda:self.profile['_ratings']['gongli'],
                post_commit=lambda:self.sync_shenbing_profile(compose_wardrobe_profile(store.state))
                    if self.profile.get('_literal_book_skills')else[])
            self.active.append(self.fashion)
            from native_achievements import Achievements
            self.achievements=Achievements(self,emit)
            from native_npc_shops import NpcShops
            self.npc_shops=NpcShops(self.npcs,self.active[2],self.session_nonce,emit,role=role)
            from housing_furniture import HousingFurniture,SUMERU_ROOM_MAP
            self.housing=HousingFurniture(self.active[2],self.session_nonce,emit,
                is_sumeru=lambda:self.travel.location['map_id']==SUMERU_ROOM_MAP)
            from native_gifts import Gifts
            from native_timed_appearance import TimedAppearance
            self.timed_appearance=TimedAppearance(self)
            self.flower_gifts=native_flower_gifts.FlowerGifts(self,self.active[2])
            self.gifts=Gifts(self.active[2],role,self.session_nonce,emit,
                island_profit_limit=lambda:self.profile['fight'][117]//1000,
                child_profile_hooks=(self.prepare_identity_profile,self.sync_shenbing_profile),
                timed_appearance=self.timed_appearance,housing=self.housing,
                lingshi_item_power=self.cultivation.lingshi_item_power)
            self.gifts.repair_legacy_lingshi_rewards()
            from native_key_boxes import KeyBoxes
            self.key_boxes=KeyBoxes(self.active[2],role,self.session_nonce,emit)
            from native_skill_books import SkillBooks
            self.skill_books=SkillBooks(self.active[2],role,self.session_nonce,emit,
                prepare_profile=compose_wardrobe_profile,
                post_commit=self.sync_shenbing_profile,profile_provider=lambda:self.profile)
            from native_bag_expansion import BagExpansion
            self.bag_expansion=BagExpansion(self.active[2],role,self.session_nonce,emit)
            from native_inventory_discard import Discard
            self.discard=Discard(self.active[2],self.session_nonce,emit)
            from native_market import Market
            self.market=Market(self.active[2],self.session_nonce,emit,role=role,npcs=self.npcs)
            from native_fitting_lottery import FittingLottery
            self.fitting_lottery=FittingLottery(self.active[2],self.session_nonce,emit,
                                                lingshi_item_power=self.cultivation.lingshi_item_power)
            from native_welfare import Welfare
            from actor_experience_rewards import ExperienceRewards
            self.experience=ExperienceRewards(self,emit)
            from native_world_experience import WorldExperience
            self.world_experience=WorldExperience(self,emit)
            self.welfare=Welfare(self.active[2],role,self.session_nonce,emit,experience=self.experience)
            from native_membership import Membership
            self.membership=Membership(self.active[2],self.session_nonce,emit,coordinator=self)
            from native_monthly_welfare import MonthlyWelfare
            self.monthly_welfare=MonthlyWelfare(self.active[2],self.session_nonce,emit)
            from native_festival_welfare import Festival
            self.festival=Festival(self.active[2],emit)
            from native_fashion_encore import FashionEncore
            self.fashion_encore=FashionEncore(self.active[2],self.session_nonce,emit,lingshi=self.fitting_lottery)
            from native_activity_calendar import ActivityCalendar
            from native_weekly_calendar import WeeklyCalendar
            from native_daily_calendar import DailyCalendar
            from native_force_calendar import ForceCalendar
            from native_actor_activity import ActorActivity
            from native_force_quick import ForceQuick
            from native_renown import Renown
            from native_force_ordinary import ForceOrdinary
            self.calendar=ActivityCalendar(HERE,role['actor_id'],emit,
                weekly=WeeklyCalendar(self.active[2],role,self.session_nonce,emit,experience=self.experience),
                daily=DailyCalendar(self,self.active[2],role,self.session_nonce,emit,experience=self.experience),
                force=ForceCalendar(self.active[2],role,emit),
                activity=ActorActivity(self.active[2],role,emit),
                force_quick=ForceQuick(self,self.active[2],role,self.session_nonce,emit),
                renown=Renown(self.active[2]))
            self.calendar.force_ordinary=ForceOrdinary(self,self.calendar.force_quick,emit)
            from story_opening import StoryOpening, SNOW_START
            self.calendar.story=self.calendar.force_quick.story=StoryOpening(self.calendar.force_quick)
            if role['career']==9:
                from story_yihua import remedy_option
                self.npcs.deer_remedy_option=lambda:remedy_option(self.active[2].store.state)
            self.npcs.bind_story(role['career'],lambda: self.active[2].store.state.story_opening.get('quest'),
                                 lambda: self.active[2].store.state.story_opening['bits'],
                                 lambda: self.active[2].store.state.story_opening.get('wanxiang'))
            from native_alliance import NativeAlliance
            from native_family import FamilyService
            from native_social import NativeSocial
            self.social=NativeSocial(self.active[2],role,emit,team_registry=team_registry)
            self.alliance=NativeAlliance(role['actor_id'],role,self.social,emit)
            from native_social_names import NativeSocialNames
            self.social_names=NativeSocialNames(role['actor_id'],role,HERE,emit)
            self.role,self.uid=role,uid
            from native_children import NativeChildren
            self.children=NativeChildren(self.active[2],role,emit,prepare_profile=self.prepare_identity_profile,
                                         post_commit=self.sync_shenbing_profile)
            from native_partners import NativePartners
            project_record=(lambda partner_id,progression:
                partner_record_projection(self,partner_id,progression)) if partner_record_projection else None
            self.partners=NativePartners(self.active[2],role,emit,project_record)
            from native_shenbing_combat import bind as bind_shenbing_combat
            from native_shenbing_passive_entry import bind as bind_shenbing_passives
            bind_shenbing_combat(self)
            bind_shenbing_passives(self.active[0].entry_skills,self.active[2].store,session_nonce=self.session_nonce)
            from native_identity import Identity,enabled as identity_enabled
            self.identity=Identity(self,emit,terrain=terrain) if identity_enabled(HERE) else None
            if self.identity:
                self.npc_shops.extra_stocks=self.identity.supplies.stocks
                from identity_contract_services import merge_world_catalog
                self.npcs.catalog=merge_world_catalog(self.npcs.catalog)
                from identity_assassination_services import merge_world_catalog as merge_assassination
                self.npcs.catalog=merge_assassination(self.npcs.catalog)
                from identity_merchant_services import merge_world_catalog as merge_merchants
                self.npcs.catalog=merge_merchants(self.npcs.catalog)
            from native_travel import Travel
            from build_scene_probe import decode_scene
            template=next(p for p in self.roles.scene_packets if int.from_bytes(p[4:8],'big')==0x3fd)
            old=decode_scene(template)
            initial=dict(map_id=role['map_id'],x=role['map_x'],y=role['map_y'],z=old['z'],layer=old['layer'],direction=old['direction'])
            if role['career']==11 and role['map_id'] in (10001,13950):
                initial=SNOW_START.copy()
            self.travel=Travel(self.active[2],role,self.session_nonce,emit,self.transfer_scene,initial,terrain=terrain)
            self.instance_id=self.travel.restored_instance_id
            from native_instances import Instances
            from native_dungeon_runtime import enabled as dungeon_enabled
            from story_dungeon import StoryDungeon as DungeonRuntime
            gameplay=dungeon_enabled(HERE)
            admission=None
            if self.expanded:
                from native_all_instance_admission import AllInstanceAdmission
                admission=AllInstanceAdmission()
            self.instances=Instances(self.active[2],role,self.travel,self.npcs,self.session_nonce,emit,
                inspection=(HERE/'instance_entry_probe.flag').exists(),team_provider=lambda:self.team,gameplay=gameplay,
                admission_catalog=admission,expanded=self.expanded,social=self.social,
                manor_profile_refresh=self.refresh_manor_profile,farm_rating=lambda:self.profile['_ratings']['zhanli'])
            self.family=FamilyService(role['actor_id'],emit,self.social,enter_home=self.instances.enter_family_home,
                                      enter_activity=self.instances.enter_haihe,team_provider=lambda:self.team,
                                      manor_imprint_prepare=self.prepare_manor_imprint_profile,
                                      manor_imprint_install=self.install_manor_imprint_profile,
                                      resource_npc=self.npcs.family_resource_npc,
                                      current_map=lambda: self.npcs.map_id if self.scene_ready else None)
            self.npcs.bind_family_warehouse()
            self.npcs.bind_family_resource_donation()
            self.npcs.bind_family_foresters()
            self.npcs.bind_family_union_official()
            self.npcs.bind_feitian_guides()
            self.npcs.bind_haihe_boat(lambda: self.world_mobs is not None and self.world_mobs.haihe_cleared())
            self.npcs.bind_league_coaches()
            from native_family import active_home, formal_home_member
            self.npcs.bind_family_transport(lambda: active_home(self), lambda: formal_home_member(self))
            from native_ship_refit import haihe_access
            self.npcs.haihe_shipyard_access=lambda:haihe_access(self)
            from native_family_field import FamilyFieldWork, ManorFieldWork
            self.family.field_work=FamilyFieldWork(self,self.social,self.calendar.force_quick)
            self.family.manor_work=ManorFieldWork(self,self.social,self.calendar.force_quick)
            from native_family_wine import FamilyWine
            self.family_wine=FamilyWine(self,self.active[2],role,self.session_nonce,emit)
            self.npcs.bind_family_wine(self.family_wine)
            from native_family_brewing import FamilyBrewing
            self.family_brewing=FamilyBrewing(self,self.active[2],role,emit)
            from native_family_drunk import FamilyDrunk
            self.family_drunk=FamilyDrunk(self,self.active[2],role,emit,lingshi=self.fitting_lottery)
            self.family_drunk.recover_login()
            from native_yanwu import Yanwu
            self.yanwu=Yanwu(self,emit)
            if self.expanded:
                from native_all_dungeon_content import content,supported_maps
                from native_all_dungeon_rewards import reward_quote
                import native_all_dungeon_attacks
                from native_dungeon_intros import enabled as intros_enabled
                self.dungeon=DungeonRuntime(self,terrain,emit,content_provider=content,reward_provider=reward_quote,
                    supported_maps=supported_maps(),attack_provider=native_all_dungeon_attacks,introductions=intros_enabled(HERE))
            else:self.dungeon=DungeonRuntime(self,terrain,emit) if gameplay else None
            from native_dungeon_healing import received
            self.active[1].bag.effect_handler.received_heal=lambda amount:received(self.dungeon,amount)
            from native_world_mob_runtime import WorldMobRuntime,enabled as world_mobs_enabled
            self.world_mobs=WorldMobRuntime(self,terrain,emit) if world_mobs_enabled(HERE) else None
            if (self.world_mobs or self.identity) and self.dungeon is None:
                self.active[0].entry_skills.bind_authority(self.public_entry_authority)
            from native_skill_facts import SkillFacts
            from native_mana_restore import ManaRestore
            import time
            self.skill_facts=SkillFacts(self,terrain,emit,clock=time.monotonic)
            def mana_blocked(scope,now):
                e=self.active[0].entry_skills
                from native_common_skills import mana_restore_blocked
                powers=dict(self.active[1].bag.effect_handler.powers);powers.update(self.active[2].store.state.powers)
                return mana_restore_blocked(e,e.fresh_state(scope),dict(scope=scope,powers=powers,battle=False),now)
            self.mana_restore=ManaRestore(self.active[2].store,self.active[1].bag.effect_handler,
                lambda:self.profile,self.power4_scope,mana_blocked,emit,clock=time.monotonic)
            if self.dungeon:
                self.dungeon.recover_disconnected_death()
                self.instances.before_leave=self.dungeon.before_leave
            from native_raid_team import RaidTeam
            from native_solo_team import SoloTeam
            if self.team is not None and self.team.actor!=role['actor_id']:
                self.team_cleanup.extend(self.team.detach());self.team=None
            if self.team is None:
                if team_registry is not None and self.connection is not None:
                    from native_career_team_effects import snapshot as team_effect_snapshot
                    self.team=RaidTeam(team_registry,self,emit,effects=lambda:team_effect_snapshot(self,terrain))
                else:self.team=SoloTeam(role,self.session_nonce,self.team_member,emit)
            self.active[2].rally_available=type(self.team)is RaidTeam
            if self.active[2].rally_available:
                self.team.registry.bind_social_store(self.team.lease,self.active[2].store)
                self.npcs.tongxin_entry=lambda:self.team.registry.tongxin_ceremony.can_enter(self.team)
            if self.expanded:
                from native_dungeon_portal import Portal
                self.portal=Portal(self,self.instances.catalog,content,self.instances.enter_offline,
                    self.instances.leave_offline,emit,
                    native_ready=lambda scene,actor,mid:bool(terrain and terrain.player_sample(scene,actor,mid)),
                    defeat_callback=self.dungeon.debug_defeat,preview_callback=self.dungeon.debug_preview,
                    cast_callback=self.dungeon.debug_cast)
                emit('offline_dungeon_portal_started',actor=role['actor_id'],url=self.portal.url,maps=65,
                    attributes='original_hp_attack_defense_no_scaling')
            loc=self.travel.location
            self.movement=MovementState(role['actor_id'],(loc['x'],loc['y'],loc['z'],loc['layer']))
            self.active[0].movement=self.movement
            from gm_core import LiveGM
            try:self.gm=LiveGM(self.active[2],role,profile,emit,coordinator=self)
            except Exception as error:
                self.gm=None;emit('gm_bridge_error',error=str(error))
            self.scene_cleanup.extend(self.cultivation.expire_items())
            emit('career_initialized',career=role['career'],actor=role['actor_id'],
                 skills=profile['skills'],main_slots=profile['main_slots'],equipment=profile['equipment'])
        def public_entry_authority(self,action,proposal):
            if action in('snapshot','commit'):
                from native_entry_owned_authority import dispatch_owned_entry_authority,NOT_OWNED
                owned=dispatch_owned_entry_authority(self,action,proposal)
                if owned is not NOT_OWNED:return owned
            if self.world_mobs and self.world_mobs.active():
                from native_entry_world import authority
                return authority(self.world_mobs,action,proposal)
            raise ValueError('当前野外技能场景尚未就绪')
        def team_member(self):
            role=self.role;state=self.active[2].store.state;location=dict(self.travel.location)
            reader=getattr(terrain,'player_sample',None)
            sample=reader(self.npcs.scene,role['actor_id'],location['map_id']) if reader else None
            if sample:location.update(zip(('x','y','z','layer'),sample['position']))
            hp,max_hp=state.powers[0];mp,max_mp=state.powers[1]
            dingli,max_dingli=self.active[1].bag.effect_handler.powers.get(3,(0,0))
            ratings=self.profile['_ratings'];context=self.instances.context
            relation=state.social['tongxin']
            return dict(actor=role['actor_id'],name=role['name'],level=role['level'],career=role['career'],
                gender=int.from_bytes(bytes.fromhex(role['model'])[:4],'big'),map_id=location['map_id'],
                family_id=state.social['family_id'],
                tongxin=(relation['partner'],relation['id']) if relation is not None else None,
                jinlan=tuple((gid,tuple(sorted(group['members']))) for gid,group in state.social['jinlan'].items()),
                x=location['x'],y=location['y'],layer=location['layer'],instance=context['id'] if context else 0,
                instance_opened_at=context['created'] if context and context['phase']=='active' else 0,
                hp=hp,max_hp=max_hp,mp=mp,max_mp=max_mp,dingli=dingli,max_dingli=max_dingli,
                gongli=ratings['gongli'],zhanli=ratings['zhanli'])
        def compose_live_profile(self,state,**options):
            from native_growth_profile import compose_profile
            from family_manor_imprints import active_selection
            from family_tech import active_command_battle
            now=self.active[2].store.wall_clock()
            selected=active_selection(state,now)
            ranks=self.profile.get('_manor_commander_ranks',()) if active_command_battle(state,now) else ()
            return compose_profile(self.base_profile,state,manor_imprints=selected,manor_commander=ranks,**options)
        def updated_manor_profile(self,state,*,actors=None):
            from family_manor_imprints import active_selection
            from native_growth_profile import compose_profile
            from native_social import manor_commander_ranks

            mall=self.active[2]
            now=mall.store.wall_clock()
            selected=active_selection(state,now)
            ranks=manor_commander_ranks(mall.store.path.parent,mall.role,state,now,actors=actors)
            if (selected==self.profile.get('_manor_imprint_selection',())
                    and ranks==self.profile.get('_manor_commander_ranks',())):
                return None
            return compose_profile(self.base_profile,state,manor_imprints=selected,
                                   manor_commander=ranks,fashion_now=now)
        def prepare_manor_imprint_profile(self,draft):
            from progression_state import clamped_powers

            profile=self.updated_manor_profile(draft)
            if profile is not None:
                draft.powers=clamped_powers(draft.powers,profile)
            return profile
        def refresh_manor_profile(self,actors):
            from progression_state import clamped_powers

            store=self.active[2].store
            profile=self.updated_manor_profile(store.state,actors=actors)
            if profile is None:
                return []
            powers=clamped_powers(store.state.powers,profile)
            if powers!=store.state.powers:
                draft=copy.deepcopy(store.state)
                draft.powers=powers
                store._commit(draft)
            return self.install_manor_imprint_profile(profile)
        def manor_speed_packet(self,profile):
            from native_career_speed_owner import manor_baseline

            baseline=next(packet for packet in self.roles.scene_packets
                          if len(packet)>22 and packet[4:8]==b'\x00\x00\x0d\xa3' and packet[22]==11)
            return manor_baseline(baseline,profile,self.role['actor_id'])
        def install_manor_imprint_profile(self,profile):
            self.active[2]._restore()
            packets=self.sync_shenbing_profile(profile)
            self.active[1].profile=profile
            entry=self.active[0].entry_skills
            cleanup=[]
            if entry is not None:
                cleanup,entry._career_cleanup=entry._career_cleanup,[]
            return [*cleanup,*packets,self.manor_speed_packet(profile)]
        def prepare_shenbing_profile(self,progress):
            from progression_state import scaled_powers
            profile=self.compose_live_profile(self.active[2].store.state,shenbing=progress)
            return profile,scaled_powers(self.active[2].store.state.powers,profile)
        def prepare_cultivation_profile(self,progress,*,equipped=None,xinfa_fragments=None):
            from progression_state import scaled_powers
            profile=self.compose_live_profile(self.active[2].store.state,cultivation=progress,equipped=equipped,xinfa_fragments=xinfa_fragments)
            return profile,scaled_powers(self.active[2].store.state.powers,profile)
        def prepare_identity_profile(self,state):
            from progression_state import scaled_powers
            profile=self.compose_live_profile(state)
            return profile,scaled_powers(self.active[2].store.state.powers,profile)
        def prepare_music_profile(self,state,*,now_ms):
            from progression_state import clamped_powers
            profile=self.compose_live_profile(state,music_now_ms=now_ms)
            return profile,clamped_powers(self.active[2].store.state.powers,profile)
        def sync_shenbing_profile(self,profile):
            from build_full_attr_cache_probe import build_cache_sync
            changed=(self.profile.get('_fusion',{}).get('effective_serial',0)!=
                     profile.get('_fusion',{}).get('effective_serial',0))
            cleanup=[]
            if changed:
                self._close_youyu('fusion_selection')
                skills=self.active[0];skills._cancel_pending();skills.seen.clear()
                cleanup.extend(skills.clear_wudu_state())
                if skills.entry_skills:skills.entry_skills.reset()
                if skills.gaibang_xp:skills.gaibang_xp.cancel('fusion_selection')
                if skills.zhenwu_window:
                    cleanup.extend(skills.zhenwu_window.clear_window());skills.zhenwu_window.driver_tail=None
                if self.dungeon:self.dungeon._cancel_followups('fusion_selection')
                if self.world_mobs:self.world_mobs.landings.clear()
            self.profile=profile;self.active[0].update_profile(profile)
            # 在线属性变更只同步上限并截断超额，保留当前定力及破定状态。
            effect=self.active[1].bag.effect_handler;maximum=profile['powers'][3]
            effect.powers[3]=(min(effect.powers[3][0],maximum),maximum)
            if self.gm:self.gm.profile=profile
            from native_ratings import sync
            from deco_protocol import build_deco_sync
            from native_career_description_wire import ids_for_sync
            result=[*cleanup,build_cache_sync(profile.get('primary_cache',profile['primary']),profile['fight']),
                    self.active[0].learn_packet,self.active[1].bag.effect_handler.sync(),*sync(profile),
                    build_deco_sync(self.role['actor_id'],ids_for_sync(profile))]
            if self.scene_ready:
                from gongli_achievements import refresh_packets as gongli_refresh
                result.extend(gongli_refresh(self.active[2].store.state.gongli_achievements,profile['_ratings']['gongli']))
            if changed:
                payload=self.fusion_hotbar_payload()
                if payload is not None:
                    from skill_protocol import response
                    result.append(response(0x343,payload))
            result.extend(self.shenbing_ground.sync_cooldown())
            result.extend(self.fashion_summons.sync_cooldown())
            result.extend(self.starlight_summons.sync_cooldown())
            result.extend(self.white_egret_summons.sync_cooldown())
            result.extend(self.shenbing_dabei.sync_cooldown())
            return result
        def fusion_hotbar_payload(self):
            if not self.role or len(self.active)<3:return None
            template=HERE/'skills_bar_candidate.343.bin'
            if not template.exists():return None
            packet,_=self.active[0].skillbar.restore(template.read_bytes(),self.profile['main_slots'])
            return self.fusion_shortcuts([packet])[0][12:]
        def fusion_shortcuts(self,packets):
            if not self.role or len(self.active)<3:return packets
            from native_fusion import project_hotbar
            from skill_protocol import response
            state=self.active[2].store.state.cultivation['fusion']
            return [response(0x343,project_hotbar(p[12:],state,career=self.role['career'],level=self.role['level']))
                    if int.from_bytes(p[4:8],'big')==0x343 else p for p in packets]
        def transfer_scene(self,location,*,prepare,instance_id=0):
            if prepare:
                packets=self.decorate(0x320,list(self.roles.scene_packets),location_override=location,instance_override=instance_id,prepare=True)
                return [p for p in packets if int.from_bytes(p[4:8],'big')!=0x32b]
            if self.housing:
                self.scene_cleanup.extend(self.housing.interaction.clear())
                self.housing.bath.clear()
            if self.dungeon:self.scene_cleanup.extend(self.dungeon.cancel_intro('transfer'))
            if self.calendar:self.scene_cleanup.extend(self.calendar.story.swamp_wake.cancel())
            if self.family_brewing:self.scene_cleanup.extend(self.family_brewing.close_scene())
            if self.family:
                for work in self.family.field_runtimes():self.scene_cleanup.extend(work.close_scene())
            if self.family_drunk:
                self.scene_cleanup.extend(self.family_drunk.close_scene())
                self.scene_cleanup.extend(self.family_drunk.sync_free_war_ward(leaving=True))
            self.scene_cleanup.extend(self.team_cleanup);self.team_cleanup=[]
            if self.shared_npc is not None and self.shared_npc.instance!=instance_id:self._close_shared_npc('scene_transfer')
            self._close_youyu('scene_transfer')
            self.scene_cleanup.extend(self.fashion_summons.clear())
            self.scene_cleanup.extend(self.wenxin_trees.clear())
            self.scene_ready=False
            self.scene_cleanup.extend(self.timed_appearance.leave_scene())
            self.scene_cleanup.extend(self.starlight_summons.clear())
            self.scene_cleanup.extend(self.white_egret_summons.clear())
            self.fashion_spatial.clear()
            from native_raid_team import RaidTeam
            if type(self.team)is RaidTeam:self.team.clear_effects(location=location,instance=instance_id)
            if self.shadow:self.shadow.reset()
            if self.active[0].entry_skills:
                self.scene_cleanup.extend(self.active[0].entry_skills.clear())
            if self.puppet_runtime:self.puppet_runtime.invalidate('world_transfer')
            from native_career_entity_runtime import reset as reset_entities
            reset_entities(self)
            self.instance_id=instance_id
            if self.identity:self.scene_cleanup.extend(self.identity.close())
            self.movement=MovementState(self.role['actor_id'],(location['x'],location['y'],location['z'],location['layer']))
            self.active[0].movement=self.movement;self.active[0].pending=[];self.active[0].seen.clear()
            self.active[0].clear_wudu_state()
            if self.dungeon:
                self.scene_cleanup.extend(self.dungeon.barrier.clear('transfer'))
                self.dungeon.reset()
            if self.world_mobs:self.scene_cleanup.extend(self.world_mobs.reset())
            if self.npcs:self.npcs.reset()
            if terrain:terrain.deactivate()
            return []
        def decorate(self,mid,packets,*,location_override=None,instance_override=None,prepare=False):
            if self.role is None:raise ValueError('role was not selected')
            lessons=self.children.poll_lessons()if mid==0x320 and not prepare else []
            role=self.role;profile=self.profile
            packets=[build_role_scene(p,uid=self.uid,actor=role['actor_id'],name=role['name'],
                    model=bytes.fromhex(role['model']),career=role['career'],primary=profile['primary'],
                    fight=profile['fight'],powers=profile['powers'],level=role['level'],
                    location=location_override or (self.travel.location if self.travel else None),
                    instance_id=self.instance_id if instance_override is None else instance_override,
                    used_name=role_used_name(role)) if int.from_bytes(p[4:8],'big')==0x3fd else p for p in packets]
            from native_career_speed_owner import manor_baseline
            packets=[manor_baseline(p,{} if prepare else profile,role['actor_id'])
                     if int.from_bytes(p[4:8],'big')==0xda3 and len(p)==32
                     and p[20]==1 and p[22]==11 else p for p in packets]
            for h in self.active:
                packets=h.decorate_replies(mid,packets,prepare=True)if prepare and h is self.active[1]else h.decorate_replies(mid,packets)
            packets=self.fusion_shortcuts(packets)
            if mid==0x320 and not prepare and self.partners is not None:
                partner_sync=self.partners.initial()
                if partner_sync is not None:packets.append(partner_sync)
            if mid==0x320 and not prepare:
                packets.extend(lessons)
                packets.append(self.children.initial())
                packets.append(self.housing.snapshot())
                from native_medal_challenges import initial as medal_challenge_sync
                packets.append(medal_challenge_sync(self.active[2].store))
            if mid==0x320 and 'primary_cache' in profile:
                from build_full_attr_cache_probe import build_cache_sync
                cache=build_cache_sync(profile['primary_cache'],profile['fight'])
                packets=[cache if int.from_bytes(p[4:8],'big')==0x515 else p for p in packets]
                from native_ratings import sync
                packets.extend(sync(profile))
                from deco_protocol import build_deco_sync
                from native_career_description_wire import ids_for_sync
                packets.append(build_deco_sync(role['actor_id'],ids_for_sync(profile)))
            if mid==0x320 and self.team_cleanup and not prepare:
                packets=[*self.team_cleanup,*packets];self.team_cleanup=[]
            return packets
        def _with_scene_cleanup(self,packets):
            cleanup=self.scene_cleanup;self.scene_cleanup=[]
            return [*cleanup,*packets]
        def handle_request(self,mid,inner):
            if mid==CONFIRM_CAREER_TRANSFER:return self.confirm_career_transfer(inner)
            if self.shared_npc is not None and self.shared_npc.blocked:
                return self._defer_shared_npc_request(mid,inner)
            if self.player_combat is not None and self.player_combat.blocked:
                if mid==0x2dd:return self.return_to_role_list(inner)
                return self._defer_player_request(mid,inner)
            if youyu_casts is not None:youyu_casts.bind_session(self)
            if player_combat is not None:player_combat.bind_session(self)
            if self.player_combat is not None:
                if self._player_requests:return self._defer_player_request(mid,inner)
                claimed=self.player_combat.request(mid,inner)
                if claimed is not None:return claimed
            return self._handle_youyu_request(mid,inner)
        def _defer_player_request(self,mid,inner):
            from native_raid_team import MAX_OUTBOX
            if len(self._player_requests)>=MAX_OUTBOX:raise ValueError('Player combat deferred request queue full')
            self._player_requests.append((mid,inner))
            return []
        def _handle_youyu_request(self,mid,inner):
            owner=self.fashion_youyu
            if owner is None:return self._dispatch_request(mid,inner)
            with owner.tx.manager.registry.lock:
                claimed=owner.handle_request(mid,inner)
                if claimed is not None:return claimed
                if mid==0x2dd:return self.return_to_role_list(inner)
                if self._youyu_requests or not owner.can_dispatch:
                    from native_raid_team import MAX_OUTBOX
                    if len(self._youyu_requests)>=MAX_OUTBOX:raise ValueError('Youyu deferred request queue full')
                    self._youyu_requests.append((mid,inner))
                    return []
                owner.tx._begin_gameplay()
            try:return owner.dispatch(self._complete_request,mid,inner)
            finally:
                with owner.tx.manager.registry.lock:owner.tx._end_gameplay()
        def _complete_request(self,mid,inner):
            if self.shared_npc is not None and self.shared_npc.blocked:
                return self._defer_shared_npc_request(mid,inner)
            packets=self._dispatch_request(mid,inner)
            if packets is None and self._next_response is not None:return self._next_response(inner)
            return packets
        def _defer_shared_npc_request(self,mid,inner):
            from native_raid_team import MAX_OUTBOX
            if len(self._shared_npc_requests)>=MAX_OUTBOX:raise ValueError('共享谢晋请求队列已满')
            self._shared_npc_requests.append((mid,inner));return []
        def _dispatch_request(self,mid,inner):
            from native_career_daquying_request import dispatch as dispatch_daquying_recast
            from native_player_combat_heguang import dispatch as dispatch_native_heguang
            from native_player_combat_weiming import dispatch as dispatch_native_weiming
            def zhenwu_native(mid,raw):
                return dispatch_native_heguang(self,mid,raw,
                    lambda mid,raw:dispatch_native_weiming(self,mid,raw,self._dispatch_resolved_request))
            return dispatch_daquying_recast(self,mid,inner,zhenwu_native)
        def _dispatch_resolved_request(self,mid,inner):
            from native_player_combat_control import cast_request as controlled_cast_request
            controlled=controlled_cast_request(self,mid,inner)
            if controlled is not None:return controlled
            from actor_experience_rewards import ExperienceDeliveryError
            try:
                level_updates=self.flower_gifts.sync_inventory() if self.flower_gifts else []
                if self.experience:level_updates.extend(self.experience.recover())
                if self.world_experience and self.scene_ready:level_updates.extend(self.world_experience.settle())
            except (ExperienceDeliveryError,ValueError,OSError) as error:
                from native_system_chat import build_system_chat
                return [build_system_chat(str(error),server_time=int(self.active[2].store.wall_clock()))]
            if self.cultivation:self.scene_cleanup.extend(self.cultivation.expire_items())
            if self.fashion and self.scene_ready:self.scene_cleanup.extend(self.fashion.expire())
            from native_career_bianfu_request import dispatch as dispatch_bianfu_recast
            packets=self.shenbing_dabei.handle(mid,inner)
            if packets is None:packets=self.shenbing_ground.handle(mid,inner)
            if packets is None:packets=self.wenxin_trees.handle(mid,inner)
            if packets is None and self.housing and self.travel:
                packets=self.housing.interaction.handle_request(mid,inner,self.travel)
            if packets is None:packets=self.fashion_summons.handle(mid,inner)
            if packets is None:packets=self.starlight_summons.handle(mid,inner)
            if packets is None and mid==0x151a and self.instances:
                from native_sailing_access import ROUTES, enter_port
                if int.from_bytes(inner[36:40], 'big') in ROUTES:
                    packets=enter_port(self,inner)
            if packets is None:packets=self.white_egret_summons.handle(mid,inner)
            if packets is None:packets=self.fashion_spatial.handle(mid,inner)
            if packets is None:
                world=self.world_mobs
                if mid==0x172 and world and world.xiaoye_scope is not None:
                    with self.social.lock:
                        level_updates.extend(world.sync_xiaoye(world.clock(),force=True))
                        packets=dispatch_bianfu_recast(self,mid,inner,self._handle_request)
                else:
                    packets=dispatch_bianfu_recast(self,mid,inner,self._handle_request)
            if self.player_combat is not None and self.player_combat.blocked:
                return self._with_scene_cleanup([*level_updates,*(packets or())])
            if packets is not None and self.market and any(int.from_bytes(p[4:8],'big')==0x37dd and p[12]==7 for p in packets):
                from fitting_lottery_shop_protocol import build_personal_limits
                #32D71F0 replaces the whole native table; a reply from one
                # shop must retain all other supported shops' current counts.
                limits=build_personal_limits([*self.market.limit_rows(),*self.fitting_lottery.shop.limit_rows(),
                    *self.fashion_encore.shop.limit_rows()])
                merged=[];sent=False
                for packet in packets:
                    if int.from_bytes(packet[4:8],'big')==0x37dd and packet[12]==7:
                        if not sent:merged.append(limits);sent=True
                    else:merged.append(packet)
                packets=merged
            if self.calendar and packets:
                packets=[*self.calendar.observe_casts(packets),*packets]
            if self.family_brewing and packets:
                packets=[*self.family_brewing.observe_casts(packets),*packets]
            if self.family and packets:
                for work in self.family.field_runtimes():
                    packets=[*work.observe_casts(packets),*packets]
            progress_updates=[]
            if self.world_experience and self.scene_ready:
                try:progress_updates=self.world_experience.settle()
                except (ExperienceDeliveryError,ValueError,OSError) as error:
                    from native_system_chat import build_system_chat
                    progress_updates=[build_system_chat('击杀已保存，阅历等待结算：'+str(error),server_time=int(self.active[2].store.wall_clock()))]
            if packets is not None or level_updates:
                return self._with_scene_cleanup([*level_updates,*(packets if packets is not None else []),*progress_updates])
            if progress_updates:return self._with_scene_cleanup(progress_updates)
            return None
        def _handle_request(self,mid,inner,*,spatial=None):
            if self.active:
                from achievement_events import observe_request
                with observe_request(self.active[2].store,mid,inner):
                    return self._handle_gameplay_request(mid,inner,spatial=spatial)
            return self._handle_gameplay_request(mid,inner,spatial=spatial)
        def _handle_gameplay_request(self,mid,inner,*,spatial=None):
            cast_args=dict(spatial=spatial)if spatial is not None else{}
            if self.active and mid in (0x1d6d,0x1d77,0x1d6f,0x1d75):
                return self.achievements.handle(mid,inner)
            if mid==0x172 and self.active:
                from literal_skill_books import normalize_self_request
                inner=normalize_self_request(self.active[0].entry_skills,inner)
            if mid==0x2dd:return self.return_to_role_list(inner)
            if mid in (RENAME_PRELOCK,RENAME_CONFIRM):
                return self.roles.rename.handle(mid,inner,self.role,self.uid,self.active[2] if self.role else None)
            if mid==RESET_FACE:
                return self.roles.face.handle(inner,self.role,self.active[2]) if self.role else []
            if mid in (APPEARANCE_UNLOCK, APPEARANCE_UNLOCK_QUERY):
                from native_appearance_unlock import handle as handle_appearance_unlock
                return handle_appearance_unlock(mid,inner,self.role,self.active[2]) if self.role else []
            if mid==CHANGE_GENDER:
                return reject_gender_change(inner,self.role,self.active[2]) if self.role else []
            if mid in qinglong_activity_protocol.REQUESTS and self.roles.uid is not None:
                now = int(self.active[2].store.wall_clock()) if self.role is not None else 0
                return qinglong_activity_protocol.handle_closed(mid,inner,self.role,now=now)
            if mid in tianji_activity_protocol.REQUESTS:
                if self.role is None:
                    return []
                return tianji_activity_protocol.handle_ended(mid,inner,self.role,self.active[2])
            if mid in native_flower_gifts.REQUESTS:
                return self.flower_gifts.handle(mid,inner) if self.flower_gifts else []
            if mid in DUAL_CAREER_REQUESTS:
                from career_transfer_protocol import decode_dual_career_request, dual_career_result
                from career_transfer_rules import TRANSFER_REJECTED, YANWU_USE_NOTICE
                from native_system_chat import build_system_chat
                if self.role is None or int.from_bytes(inner[16:24], 'big') != self.role['actor_id']:
                    return []
                try:
                    actor, *_ = decode_dual_career_request(mid, inner)
                except ValueError:
                    return []
                if actor != self.role['actor_id']:
                    return []
                return [
                    dual_career_result(mid, TRANSFER_REJECTED),
                    build_system_chat(YANWU_USE_NOTICE, server_time=int(self.active[2].store.wall_clock())),
                ]
            if mid==0x7081 and self.role is not None:
                from native_head_print import set_display
                return set_display(self.active[2].store,inner)
            if mid==0x70ac and self.role is not None:
                from native_avatar_frame import set_display
                return set_display(self.active[2].store,inner)
            if mid==0x70b0 and self.role is not None:
                from native_avatar_frame import set_background
                return set_background(self.active[2].store,inner)
            if mid==0x6ca5 and self.role is not None:
                from housing_wallpaper import get_owned
                return get_owned(self.active[2].store,inner)
            if mid==0x6f8d and self.role is not None:
                from native_ship_refit import refit
                return refit(self,inner)
            if mid==0x6fa5 and self.instances:
                from native_ship_refit import exit_yard
                return exit_yard(self,inner)
            if mid in (0x6f87,0x6f91) and self.instances:
                from native_ship_owner import handle as ship_owner_request
                return ship_owner_request(self,mid,inner)
            if mid in (0x6c37,0x6ca7) and self.role is not None:
                from housing_wallpaper import legacy_house_request
                return legacy_house_request(self.active[2],mid,inner,scene_map=housing_legacy_scene.public_map(self))
            if mid in housing_legacy_protocol.REQUESTS and self.role is not None:
                return housing_legacy_protocol.handle(self.active[2],mid,inner,world=self.npcs,identity=self.identity,
                                                      scene_map=housing_legacy_scene.public_map(self))
            if mid in LEGACY_EDIT and self.role is not None:
                from housing_legacy_furnishings import handle as legacy_furnishings
                return legacy_furnishings(self,housing_legacy_scene.public_map(self),mid,inner)
            if mid in housing_legacy_permissions.REQUESTS and self.role is not None:
                return housing_legacy_permissions.handle(self,mid,inner)
            if self.housing and mid in (housing_legacy_bookshelf.BOOKS, housing_legacy_bookshelf.ATTRIBUTES,
                                         housing_legacy_bookshelf.QUERY, housing_legacy_bookshelf.EXEC):
                result = housing_legacy_bookshelf.handle(self,mid,inner)
                if result is not None:
                    return result
            if mid in LEGACY_BATH_REQUESTS and self.housing:
                return self.housing.bath.handle(self,mid,inner)
            if mid in housing_legacy_scene.REQUESTS and self.role is not None:
                result=housing_legacy_scene.handle(self,mid,inner)
                if result is not None:return result
            if mid in (0x7ef7,0x7ef9) and self.role is not None:
                from native_medals import handle_request as handle_medal_request
                return handle_medal_request(self.active[2],mid,inner)
            if mid in (0x200c,0x2010) and self.role is not None:
                from native_medal_challenges import handle_request as handle_medal_challenge_request
                return handle_medal_challenge_request(self.active[2],mid,inner)
            if mid==0x3e80 and self.gifts:
                # The reward can reuse the consumed gift's slot before a retry arrives.
                result=self.gifts.replay_request(inner)
                if result is not None:return result
                from native_recovery_medicine import handle as recovery_medicine
                result=recovery_medicine(self,inner)
                if result is not None:return result
                from native_ship_parts import handle as ship_part_request
                result=ship_part_request(self,inner)
                if result is not None:return result
                from native_cold_firework import use_owned as use_cold_firework
                result=use_cold_firework(self,inner)
                if result is not None:return result
                from native_rally_service import use_owned as use_rally_order
                result=use_rally_order(self,inner)
                if result is not None:return result
            if mid==0x4f11 and self.role is not None:
                from native_rally_service import accept as accept_rally
                return accept_rally(self,inner)
            if mid in (0x78b7,0x78b9) and self.role is not None:
                from career_transfer_protocol import INFO_QUERY,check_result,decode_request,transfer_info
                from career_transfer_rules import qualification_issue,timing_issue
                from native_system_chat import build_system_chat
                actor=self.role['actor_id']
                if int.from_bytes(inner[16:24],'big')!=actor:return []
                decode_request(mid,inner)
                store=self.active[2].store
                if mid==INFO_QUERY:
                    previous=store.state.career_transfer
                    if not previous:return [transfer_info(-1,0,-1)]
                    if previous['returning']:return [transfer_info(-1,previous['at'],-1)]
                    origin=previous['before']
                    return [transfer_info(origin['career'],previous['at'],int(origin['model'][:8],16))]
                now=int(store.wall_clock())
                error,message=timing_issue(store.state,now) or qualification_issue(self.role,store.state,now) or (
                    -120008,'完整转职与转回尚未接通，丹药未消耗。')
                return [check_result(actor,error),build_system_chat(message,server_time=now)]
            if self.children is not None:
                result=self.children.handle_request(mid,inner)
                if result is not None:return result
            if self.partners is not None:
                result=self.partners.handle_request(mid,inner)
                if result is not None:return result
            if mid==0x2e4:
                self.power4_paused=True
                if len(self.active)>1:self.active[1].reset_power4()
            if mid == TONGXIN_QUERY and self.role is not None:
                return tongxin_query(self.active[2].store, inner)
            if self.team:
                result=self.team.handle_request(mid,inner)
                if result is not None:return result
            if mid==0x1bc and self.role is not None:
                from native_ratings import show_query
                return show_query(inner,self.role['actor_id'],self.profile)
            if mid==0xbe6 and self.role is not None:
                from actor_detail_protocol import decode_request,build
                from island_profit_state import detail as island_profit_detail
                from native_sailing_investment import source as investment_source, total as investment_total
                try:decode_request(inner,self.role['actor_id'])
                except ValueError as exc:
                    emit('actor_detail_unsupported',reason=str(exc))
                    return []
                emit('actor_detail_reply',actor=self.role['actor_id'],career=self.role['career'])
                store=self.active[2].store
                investment=investment_total(store.state.sailing_investment)
                return [build(self.role['actor_id'],dict(self.role,**self.role_social_fields(self.role)),
                    island_profit=island_profit_detail(store.state.island_profit,store.wall_clock()),
                    island_investment=((investment_source()['port']['id'],investment),) if investment else ()),
                        *([self.identity.vitality_packet()] if self.identity else [])]
            if self.movement is not None and mid in (0x4,0xc):
                if int.from_bytes(inner[16:24],'big')==10:return []
                from native_player_combat_control import movement_request as player_control_movement
                blocked=player_control_movement(self,mid,inner)
                if blocked is not None:return blocked
                if self.dungeon is not None:
                    blocked=self.dungeon.document_control.movement_request(mid,inner)
                    if blocked is not None:return blocked
                from native_tianxiang_follow_motion import movement_request as liufeng_movement
                blocked=liufeng_movement(self,mid,inner)
                if blocked is not None:return blocked
                if self.movement.observe(mid,inner):
                    if self.identity:self.identity.city.observe_activity(mid,inner)
                    if self.travel:self.travel.observe(self.movement)
                    if self.housing:self.housing.bath.observe(self)
                    if self._puppet_enabled():
                        packets=self.puppet_runtime.on_ground_sample() if self.scene_ready and self.puppet_runtime else []
                    else:
                        # A count-zero move carries no new position. After D47,
                        # initialize only from a point reported in this scene.
                        sampled=mid==0xc or int.from_bytes(inner[28:32],'big',signed=True)>0
                        packets=self.shadow.on_ground_sample(self.movement) if self.shadow and self.scene_ready and sampled else []
                    if mid==0xc and self.skill_facts:packets.extend(self.skill_facts.stop())
                    if self.npcs:packets.extend(self.npcs.observe_movement(self.movement))
                    if self.calendar:packets.extend(self.calendar.observe_movement(self.movement))
                    if self.dungeon and self.dungeon.scene_collection and self.movement.moving:
                        packets.extend(self.dungeon.scene_collection.cancel())
                    if self.movement.moving and self.calendar:
                        for collector in self.calendar.collectors:
                            packets.extend(collector.cancel())
                    if self.family_brewing:packets.extend(self.family_brewing.observe_movement(self.movement))
                    if self.family:
                        for work in self.family.field_runtimes():packets.extend(work.observe_movement(self.movement))
                    return packets
            if mid==0xd47 and self.role is not None:
                from skill_protocol import request_body
                body=request_body(mid,inner)
                if len(body)!=12:raise ValueError('unexpected map-load-finish body')
                if int.from_bytes(inner[16:24],'big')!=self.role['actor_id']:return []
                if self.travel and not self.travel.accepts_load(int.from_bytes(body[:4],'big')):
                    emit('travel_stale_map_finish',map_id=int.from_bytes(body[:4],'big'))
                    return []
                if self.instances:
                    canceled=self.instances.return_if_family_membership_lost()
                    if canceled is not None:return canceled
                    canceled=self.instances.expire_feitian(before_load=True)
                    if canceled is not None:return canceled
                    canceled=self.instances.poll_xiaoye(before_load=True)
                    if canceled is not None:return canceled
                    canceled=self.instances.poll_league(before_load=True)
                    if canceled is not None:return canceled
                    canceled=self.instances.poll_manor(before_load=True)
                    if canceled is not None:return canceled
                if self.family_drunk:
                    if self.family_drunk.stage_party_load(inner):return []
                    canceled=self.family_drunk.cancel_closed_visit()
                    if canceled is not None:return canceled
            if self.identity and mid in(0x4e2f,0xcab,0x5079)and(self.identity.city_scene()or self.identity.city.owns_exit_receipt(mid,inner)):
                result=self.identity.city.handle_request(mid,inner)
                if result is not None:return result
            if self.travel:
                from housing_land_teleport import REQUESTS as legacy_land_teleport, handle as handle_land_teleport
                if mid in legacy_land_teleport:
                    return handle_land_teleport(self,mid,inner)
                result=self.housing.room_request(mid,inner,self.travel)
                if result is not None:return result
                result=self.travel.handle_request(mid,inner)
                if result is not None:return result
            if self.yanwu:
                result=self.yanwu.handle_request(mid,inner)
                if result is not None:return result
            if mid==0x151a:
                from native_ship_refit import YARDS, enter_yard
                if self.instances and int.from_bytes(inner[36:40], 'big') in YARDS:
                    return enter_yard(self,inner)
                from story_hangzhou_mist import HangzhouMist, CONTINUE
                if int.from_bytes(inner[36:40], 'big')==CONTINUE:
                    from npc_protocol import decode_npc_function_request, build_npc_function_response
                    req = decode_npc_function_request(inner, self.active[2].actor)
                    dungeon = self.dungeon
                    if dungeon and dungeon.active() and isinstance(dungeon.school_event,HangzhouMist):
                        return dungeon.school_event.choose(req)
                    return [build_npc_function_response(req['npc'],CONTINUE,error=-1)]
                from story_hangzhou_cloud import HangzhouCloud, MENUS
                if int.from_bytes(inner[36:40], 'big') in MENUS:
                    from npc_protocol import decode_npc_function_request, build_npc_function_response
                    req = decode_npc_function_request(inner, self.active[2].actor)
                    dungeon = self.dungeon
                    if dungeon and dungeon.active() and isinstance(dungeon.school_event,HangzhouCloud):
                        return dungeon.school_event.choose(req)
                    return [build_npc_function_response(req['npc'],req['function_id'],error=-1)]
                from story_hangzhou_stealth import HangzhouStealth, LOCK_CONFIRM
                if int.from_bytes(inner[36:40], 'big') == LOCK_CONFIRM:
                    from npc_protocol import decode_npc_function_request, build_npc_function_response
                    req = decode_npc_function_request(inner, self.active[2].actor)
                    dungeon = self.dungeon
                    if dungeon and dungeon.active() and isinstance(dungeon.school_event,HangzhouStealth):
                        return dungeon.school_event.choose_lock(req)
                    return [build_npc_function_response(req['npc'],LOCK_CONFIRM,error=-1)]
                from story_kaifeng_tianbo import HISTORY_LEAF, TianboInquiry
                if int.from_bytes(inner[36:40], 'big') == HISTORY_LEAF:
                    from npc_protocol import decode_npc_function_request, build_npc_function_response
                    req = decode_npc_function_request(inner, self.active[2].actor)
                    dungeon = self.dungeon
                    if dungeon and dungeon.active() and isinstance(dungeon.school_event, TianboInquiry):
                        return dungeon.school_event.choose(req)
                    return [build_npc_function_response(req['npc'], HISTORY_LEAF, error=-1)]
                from story_jinghua import JinghuaStory,QUESTION_FUNCTIONS
                if int.from_bytes(inner[36:40],'big') in QUESTION_FUNCTIONS:
                    from npc_protocol import decode_npc_function_request,build_npc_function_response
                    req=decode_npc_function_request(inner,self.active[2].actor)
                    dungeon=self.dungeon
                    if dungeon and isinstance(dungeon.school_event,JinghuaStory) and dungeon.active():
                        return dungeon.school_event.choose(req)
                    return [build_npc_function_response(req['npc'],req['function_id'],error=-1)]
            if self.instances:
                result=self.instances.handle_request(mid,inner)
                if result is not None:return result
            if self.npcs:
                result=self.npcs.handle_request(mid,inner)
                if result is not None:
                    if self.identity and mid==0xcdc:self.identity.merchant.remember_interaction()
                    return result
            if self.social_names:
                result=self.social_names.handle_request(mid,inner)
                if result is not None:return result
            if self.family:
                previous_weekly = self.active[2].store.state.weekly_calendar
                result=self.family.handle_request(mid,inner)
                if result is not None:
                    if result and mid in (0x2521,0x2530):
                        from actor_detail_protocol import build_social_state
                        result.append(build_social_state(self.role['actor_id'],self.role_social_fields(self.role)))
                        if mid==0x2530:
                            runtimes=self.family.field_runtimes()
                            for work in runtimes:result.extend(work.close_scene())
                            if runtimes:result.append(runtimes[0].snapshot())
                    if mid in (0x25c9,0x2566) and self.calendar and previous_weekly!=self.active[2].store.state.weekly_calendar:
                        result.extend(self.calendar.weekly.packets(self.active[2].store.state.weekly_calendar))
                    return result
            if mid in (0xbce,0x17c) and self.dungeon and self.dungeon.scene_collection:
                result=self.dungeon.scene_collection.handle(mid,inner)
                if result is not None:return result
            if mid in (0xbce,0x17c) and self.calendar:
                for collector in self.calendar.collectors:
                    result=collector.handle(mid,inner)
                    if result is not None:return result
            if mid==0x3e80 and self.calendar:
                stage=self.active[2].store.state.story_opening.get('quest')
                if stage==9122:
                    result=self.calendar.force_quick.story.use_disguise(inner)
                    if result is not None:return result
                elif stage in (10814,10828,14535,14547,14581,14572,20414,20432,20455,20460,20473):
                    result=self.calendar.force_quick.story.use_quest_item(inner)
                    if result is not None:return result
                elif stage in (31244,35064,35098,35099):
                    from story_yihua import feed_deer
                    result=feed_deer(self,inner)
                    if result is not None:return result
                if stage==12704:
                    from story_blood_tower_rescue import use_medicine
                    result=use_medicine(self,inner)
                    if result is not None:return result
                from story_fanghua_items import read_story_item,send_letter
                result=send_letter(self.calendar.force_quick.story,inner)
                if result is not None:return result
                result=read_story_item(self,inner)
                if result is not None:return result
            if self.family_brewing:
                result=self.family_brewing.handle_request(mid,inner)
                if result is not None:return result
            if self.family_drunk:
                result=self.family_drunk.handle_request(mid,inner)
                if result is not None:return result
            if self.alliance:
                previous_social=self.active[2].store.state.social
                result=self.alliance.handle_request(mid,inner)
                if result is not None:
                    if previous_social['alliance_id']!=self.active[2].store.state.social['alliance_id']:
                        from actor_detail_protocol import build_social_state
                        result.append(build_social_state(self.role['actor_id'],self.role_social_fields(self.role)))
                    return result
            if self.calendar:
                result=self.calendar.handle_request(mid,inner)
                if result is not None:return result
            if self.welfare:
                previous_weekly=self.active[2].store.state.weekly_calendar
                result=self.welfare.handle_request(mid,inner)
                if result is not None:
                    if self.calendar and previous_weekly!=self.active[2].store.state.weekly_calendar:
                        result.extend(self.calendar.weekly.packets(self.active[2].store.state.weekly_calendar))
                    return result
            if self.membership:
                result=self.membership.handle_request(mid,inner)
                if result is not None:return result
            if self.monthly_welfare:
                result=self.monthly_welfare.handle_request(mid,inner)
                if result is not None:return result
            if self.festival:
                result=self.festival.handle_request(mid,inner)
                if result is not None:return result
            if self.market:
                if self.identity:
                    result=self.identity.pet_shop.handle_request(mid,inner)
                    if result is not None:return result
                result=self.fashion_encore.handle_request(mid,inner)
                if result is not None:
                    if mid==0x37de and inner[28]==7:
                        return [*result,*self.fitting_lottery.handle_request(mid,inner)]
                    return result
                result=self.fitting_lottery.handle_request(mid,inner)
                if result is not None:return result
                previous_weekly=self.active[2].store.state.weekly_calendar
                result=self.market.handle_request(mid,inner)
                if result is not None:
                    if self.calendar and previous_weekly!=self.active[2].store.state.weekly_calendar:
                        result.extend(self.calendar.weekly.packets(self.active[2].store.state.weekly_calendar))
                    return result
            if self.npc_shops:
                if self.identity:
                    result=self.identity.supplies.handle_request(mid,inner)
                    if result is not None:return result
                previous_weekly=self.active[2].store.state.weekly_calendar
                result=self.npc_shops.handle_request(mid,inner)
                if result is not None:
                    if self.calendar and previous_weekly!=self.active[2].store.state.weekly_calendar:
                        result.extend(self.calendar.weekly.packets(self.active[2].store.state.weekly_calendar))
                    return result
            result=self.roles.handle_request(mid,inner)
            if result is not None:return result
            if self.bag_expansion:
                result=self.bag_expansion.handle_request(mid,inner)
                if result is not None:return result
            if self.discard:
                result=self.discard.handle_request(mid,inner)
                if result is not None:return result
            if self.identity:
                if mid==0x172:self.identity.city.observe_activity(mid,inner)
                result=self.identity.handle_request(mid,inner)
                if result is not None:return result
            if mid==0x48f and self.fashion:
                from native_hair_palette import snapshot
                from skill_protocol import request_body
                store=self.active[2].store
                if int.from_bytes(inner[16:24],'big')!=store.actor:return []
                if len(request_body(mid,inner))!=1:raise ValueError('Invalid palette data request')
                return [snapshot(store.state)]
            if self.fashion:
                result=self.fashion.handle_legacy_material(mid,inner)
                if result is not None:return result
            if self.cultivation:
                result=self.cultivation.handle_request(mid,inner)
                if result is not None:return result
            if self.skill_books:
                result=self.skill_books.handle_request(mid,inner)
                if result is not None:return result
            if self.family_wine:
                result=self.family_wine.handle_request(mid,inner)
                if result is not None:return result
            if self.housing:
                if mid==0x7289:
                    from housing_template_books import query as villa_template_query
                    return villa_template_query(self.active[2].store,inner)
                result=self.housing.handle_request(mid,inner)
                if result is not None:return result
            if mid==0x3e80 and self.social is not None:
                from family_contribution_item import handle
                result=handle(self,mid,inner)
                if result is not None:return result
            if self.gifts:
                result=self.gifts.handle_request(mid,inner)
                if result is not None:return result
            if self.key_boxes:
                result=self.key_boxes.handle_request(mid,inner)
                if result is not None:return result
            if self.shenbing:
                result=self.shenbing.handle_request(mid,inner)
                if result is not None:return result
            if mid==0x172 and self.skill_facts:
                deferred=self.skill_facts.defer_cloud_body(inner)
                if deferred is not None:return deferred
            owned=self.identity.owned_combat(mid,inner) if self.identity else None
            if owned:
                preflight=owned.preflight(mid,inner)
                if preflight is not None:return preflight
                from native_entry_owned_authority import owned_entry_request,OwnedEntryRejected
                try:
                    with owned_entry_request(self,owned,inner):
                        result=self.active[0].handle_request(mid,inner,**cast_args)
                except OwnedEntryRejected as error:
                    from skill_protocol import decode_cast_request
                    from skill_support import build_cast_failure
                    request=decode_cast_request(inner)
                    emit('owned_entry_request_rejected',spell=request['spell_id'],flow=request['request_flow'],reason=str(error))
                    return [build_cast_failure(request['spell_id'],request['request_flow'])]
                return owned.accepted(result or [])
            if self.world_mobs:
                preflight=self.world_mobs.preflight(mid,inner)
                if preflight is not None:return preflight
            if self.dungeon:
                preflight=self.dungeon.preflight(mid,inner)
                if preflight is not None:return preflight
            if mid==0x172 and self.profile and (self.profile['id']==5 or self.profile.get('_description_semantics_enabled')is True):
                skills=self.active[0];entry=skills.entry_skills
                spell=int.from_bytes(inner[32:36],'big')
                if entry and (entry.handles(spell)or spell in entry.description_dedicated):
                    pose=(self.world_mobs.basic_attack_pose if self.world_mobs and self.world_mobs.active()
                          else self.dungeon.wudu_entry_pose if self.dungeon and self.dungeon.active() else None)
                    if pose:
                        with pose():
                            result=skills.handle_request(mid,inner,**cast_args)
                            if result is not None:return self.accepted_combat(result)
            for h in self.active:
                result=h.handle_request(mid,inner,**cast_args)if h is self.active[0]else h.handle_request(mid,inner)
                if result is not None:
                    if mid==0x3a6b and h is self.active[2]:result=[*result,self.membership.info(self.active[2].store.state.membership)]
                    if mid==0xd47 and len(self.active)>3:
                        self.scene_ready=True;self.power4_paused=False
                        packets=[*result,self.active[3].initial()]
                        packets.extend(self.fashion.initial_titles())
                        from native_head_print import initial as head_print_sync
                        from native_avatar_frame import initial as avatar_frame_sync
                        store=self.active[2].store
                        from fashion_dual_idle import sync as dual_idle_sync
                        from fashion_idle_slots import initial as initial_idle_slots
                        packets.append(dual_idle_sync(store,self.role['actor_id']))
                        packets.extend(initial_idle_slots(store,self.role['actor_id']))
                        packets.extend(head_print_sync(store.state,store.wall_clock()))
                        packets.extend(avatar_frame_sync(store.state,store.wall_clock()))
                        from native_photo_weather import sync as photo_weather_sync
                        packets.append(photo_weather_sync(store.state))
                        packets.extend(self.timed_appearance.sync())
                        packets.extend((self.fashion_encore.scores(),self.fashion_encore.initial()))
                        packets.extend(self.calendar.initial())
                        packets.extend(self.alliance.initial())
                        packets.extend(self.family.initial())
                        packets.append(self.family.social_view.update(self.role['actor_id']))
                        packets.append(jinlan_data_sync(store.state.social['jinlan']))
                        from native_raid_team import RaidTeam
                        if type(self.team) is RaidTeam:
                            packets.extend(self.team.registry.personal_friends.sync(self.team.lease,self.roles.roles,initial=True))
                        packets.extend(self.welfare.initial())
                        packets.append(self.membership.initial())
                        packets.append(self.monthly_welfare.initial())
                        packets.extend(self.festival.initial())
                        packets.extend(map_exploration_initial(chart_ports(store.state.sailing_quests)))
                        if self.shenbing:packets.append(self.shenbing.initial())
                        if self.cultivation:
                            packets.extend(self.cultivation.initial(self.fitting_lottery.shop.completed_achievements(),
                                gongli=self.profile['_ratings']['gongli']))
                        if self.identity:packets.extend(self.identity.initial())
                        loaded_map=int.from_bytes(inner[28:32],'big')
                        private_city=self.identity and self.identity.city_scene(loaded_map)
                        # City uses its own scenery. WorldNpcs has no public
                        # catalog for it; a repeated load ACK must not create a
                        # fresh scene UUID and revoke this same owned work.
                        previous_scene=self.npcs.scene
                        if not(private_city and self.npcs.map_id==loaded_map):
                            packets.extend(self.npcs.scene_ready(loaded_map))
                        if self.shadow and not self._puppet_enabled():
                            if self.npcs.scene!=previous_scene:self.shadow.reset()
                        if self.travel:
                            store=self.travel.mall.store
                            pending=store.state.travel['pending']
                            context=store.state.travel['instance']
                            imprint_profile=None
                            if self.profile.get('_manor_imprint_selection') or self.profile.get('_manor_commander_ranks') or (
                                    context and 'manor_match' in context):
                                def prepare_imprint_arrival(draft):
                                    nonlocal imprint_profile
                                    imprint_profile=self.prepare_manor_imprint_profile(draft)
                            else:
                                prepare_imprint_arrival=None
                            arrived=self.travel.loaded(loaded_map,self.npcs.scene,on_instance_loaded=lambda draft:
                                self.social.record_instance_entry(draft, gongli=self.profile['_ratings']['gongli']),
                                prepare_arrival=prepare_imprint_arrival)
                            if arrived and pending:
                                from native_rally_service import settle as settle_rally
                                settle_rally(self)
                            if arrived and pending:packets.extend(self.housing.room_loaded(loaded_map))
                            if arrived:
                                from native_items import build_update
                                from native_ship_owner import dock_sync
                                from native_ship_refit import YARD_MAPS
                                from native_recovery_medicine import scene_buffs
                                if store.state.ship_parts:packets.append(build_update(store.state.ship_parts))
                                if loaded_map in YARD_MAPS:packets.append(dock_sync(store))
                                packets.extend(scene_buffs(self.travel.mall))
                            if arrived and not pending and prepare_imprint_arrival is not None:
                                draft=copy.deepcopy(store.state)
                                prepare_imprint_arrival(draft)
                                if imprint_profile is not None and draft.powers!=store.state.powers:
                                    store._commit(draft)
                            if imprint_profile is not None:
                                packets.extend(self.install_manor_imprint_profile(imprint_profile))
                            elif (arrived and self.npcs.scene!=previous_scene
                                  and self.profile.get('_manor_imprint_speed')):
                                packets.append(self.manor_speed_packet(self.profile))
                            story=self.travel.mall.store.state.story_opening
                            if arrived and pending and story and pending['token']==self.calendar.force_quick.story.transfer_token(story):
                                import quest_protocol
                                arrival=(loaded_map,story['quest'],pending['teleport_id'])
                                presentation={(10010,5414,1031):5414,(10046,16201,1046):2701,
                                              (10034,25261,2013004):25261}.get(arrival)
                                if presentation:
                                    packets.append(quest_protocol.build_result(quest_protocol.ACCEPT_RSP,presentation,0))
                        if self.team:packets.extend(self.team.initial())
                        if self.instances and not private_city:packets.extend(self.instances.scene_loaded(int.from_bytes(inner[28:32],'big')))
                        if self.dungeon and not private_city:packets.extend(self.dungeon.scene_loaded(int.from_bytes(inner[28:32],'big')))
                        # Instance-exit initialization restores neutral camps;
                        # public-map hostility must be applied after that reset.
                        if self.world_mobs:packets.extend(self.world_mobs.scene_loaded(int.from_bytes(inner[28:32],'big')))
                        if self.puppet_runtime:self.puppet_runtime.scene_loaded(loaded_map)
                        if self.sister_runtime:self.sister_runtime.scene_loaded(loaded_map)
                        context=self.instances.context if self.instances else None
                        from native_instance_events import SUPPORTED
                        if self.expanded:
                            from native_all_instance_events import bindings
                            SUPPORTED=bindings()
                        if (terrain and hasattr(terrain,'set_instance_ui') and self.instances and (self.instances.inspection or self.instances.gameplay)
                                and context and context['phase']=='active' and context['map_id'] in SUPPORTED):
                            if self.expanded:terrain.set_instance_ui(self.npcs.scene,self.role['actor_id'],context['id'],context['map_id'],expanded=True)
                            else:terrain.set_instance_ui(self.npcs.scene,self.role['actor_id'],context['id'],context['map_id'])
                        packets.extend([*self.active[2].snapshot_packets(),self.active[2].money(),self.active[1].bag.effect_handler.sync()])
                        packets.extend(self.npcs.observe_movement(self.movement))
                        packets.extend(self.travel.sync_cooldown())
                        from native_rally_service import sync_cooldown as rally_cooldown
                        packets.extend(rally_cooldown(store))
                        packets.extend(self.shenbing_ground.sync_cooldown())
                        packets.extend(self.fashion_summons.sync_cooldown())
                        packets.extend(self.wenxin_trees.sync())
                        packets.extend(self.starlight_summons.sync_cooldown())
                        packets.extend(self.white_egret_summons.sync_cooldown())
                        packets.extend(self.shenbing_dabei.sync_cooldown())
                        return packets
                    return self.accepted_combat(result) if h is self.active[0] else result
            return None
        def accepted_combat(self,packets):
            if self.fashion_youyu is None:return self._accepted_normal_combat(packets)
            from fashion_youyu_delivery import Packet as YouyuPacket
            from fashion_youyu_peers import Packet as YouyuPeerPacket
            packets=self.fashion_youyu.accepted(packets)
            owned=[p for p in packets if type(p)in(YouyuPacket,YouyuPeerPacket)]
            normal=[p for p in packets if type(p)not in(YouyuPacket,YouyuPeerPacket)]
            normal=self._accepted_normal_combat(normal)
            from fashion_stop_skills import publish_prop_stop
            publish_prop_stop(self.fashion_youyu,normal)
            if self.profile['id']==0:
                from native_zhenwu_visual_resources import publish_zhenwu_status
                publish_zhenwu_status(self.fashion_youyu,normal)
            return [*normal,*owned]
        def _accepted_normal_combat(self,packets):
            owned=self.identity.owned_feedback(packets) if self.identity else None
            if owned:return owned.accepted(packets)
            if self.dungeon:packets=self.dungeon.accepted(packets)
            if self.world_mobs:packets=self.world_mobs.accepted(packets)
            if self.shared_npc is not None and self.shared_npc.blocked:return packets
            if self.player_combat is not None and self.player_combat.blocked:return packets
            from native_raid_team import RaidTeam
            if type(self.team)is RaidTeam:self.team.refresh_effects()
            from fashion_spirit_formation import preserve_exit
            from fashion_red_bean_rest import cleanup_finished as cleanup_red_bean
            return preserve_exit(self.fashion_summons,[*packets,*cleanup_red_bean(self.fashion_summons)])
        def next_skill_poll_delay(self):
            if not self.scene_ready or not self.active:return None
            if self.shared_npc is not None and self.shared_npc.blocked:return None
            if self.player_combat is not None and self.player_combat.blocked:return None
            owner=self.fashion_youyu
            if owner is not None and(owner.blocked or owner._reply_iterator is not None):return None
            entry=self.active[0].entry_skills
            delay=entry.next_paid_phase_delay()if entry is not None else None
            child_delay=owner.next_child_poll_delay()if owner is not None else None
            if child_delay is None:return delay
            return child_delay if delay is None else min(delay,child_delay)
        def poll_replies(self):
            return list(self.iter_replies())
        def iter_replies(self):
            if self.shared_npc is not None:
                yield from self.shared_npc.poll()
                if self.shared_npc is not None and self.shared_npc.blocked:return
            while self._shared_npc_requests:
                mid,inner=self._shared_npc_requests.popleft()
                yield from self._complete_request(mid,inner)or()
                if self.shared_npc is not None and self.shared_npc.blocked:return
            if self.player_combat is not None:
                yield from self.player_combat.poll()
                if self.player_combat.blocked:return
            if youyu_casts is not None:youyu_casts.bind_session(self)
            if player_combat is not None:player_combat.bind_session(self)
            while self._player_requests:
                mid,inner=self._player_requests.popleft()
                claimed=self.player_combat.request(mid,inner)if self.player_combat is not None else None
                yield from (claimed if claimed is not None else self._handle_youyu_request(mid,inner))or()
                if self.player_combat is not None and self.player_combat.blocked:return
            owner=self.fashion_youyu
            if owner is None:
                yield from self._iter_replies()
                return
            yield from owner.network_replies()
            if owner.blocked:return
            yield from owner.follow_replies()
            resumed=owner._reply_iterator is not None
            if resumed:
                yield from owner.ordinary_replies(self._iter_replies)
                if self.player_combat is not None and self.player_combat.blocked:return
                if owner._reply_iterator is not None or self.fashion_youyu is not owner:return
            while self._youyu_requests:
                with owner.tx.manager.registry.lock:
                    if not owner.can_dispatch:break
                    owner.tx._begin_gameplay()
                    mid,inner=self._youyu_requests.popleft()
                try:packets=owner.dispatch(self._complete_request,mid,inner)
                finally:
                    with owner.tx.manager.registry.lock:owner.tx._end_gameplay()
                yield from packets or()
                if self.player_combat is not None and self.player_combat.blocked:return
                if self.fashion_youyu is not owner:return
            if self._youyu_requests and owner._deferred_cast is None:return
            with owner.tx.manager.registry.lock:
                scene_dispatch=owner.can_dispatch
                if scene_dispatch:owner.tx._begin_gameplay()
            if scene_dispatch:
                # 场景控制可能在提交后关闭本owner；先交付完整原生批次，
                # 不把它放进关闭时会释放的普通逐包generator。
                try:packets=owner.dispatch(self._scene_control_replies)
                finally:
                    with owner.tx.manager.registry.lock:owner.tx._end_gameplay()
                yield from packets
                if self.fashion_youyu is not owner:return
            if not resumed:yield from owner.ordinary_replies(self._iter_replies)
        def _travel_replies(self):
            if self.travel is None:return []
            from native_raid_team import RaidTeam
            from native_rally_service import settle as settle_rally
            packets=self.travel.poll_replies()
            settle_rally(self)
            if type(self.team)is RaidTeam:packets.extend(self.team.registry.tongxin_ceremony.poll(self.team))
            return packets
        def _scene_control_replies(self):
            if self.experience and self.experience.pending:return []
            if self.world_experience and self.scene_ready and self.world_experience.pending:return []
            packets=[]
            if self.portal:packets.extend(self.portal.poll_replies())
            if self.instances:packets.extend(self.instances.poll_xiaoye() or [])
            if self.instances:packets.extend(self.instances.poll_league() or [])
            if self.instances:packets.extend(self.instances.poll_manor() or [])
            if self.instances:packets.extend(self.instances.poll_family_farm())
            packets.extend(self._travel_replies())
            return self._with_scene_cleanup(packets)
        def _iter_replies(self):
            if self.active and self.scene_ready:yield from self.achievements.sync()
            if self.role:
                yield from self.roles.rename.poll(self.role,self.active[2])
                yield from self.roles.face.poll(self.role,self.active[2])
                if self.housing:yield from self.housing.bath.poll_dresser(self)
            if self.flower_gifts:
                yield from self.flower_gifts.sync_inventory()
            if self.experience:
                yield from self.experience.poll()
                if self.experience.pending:return
            if self.world_experience and self.scene_ready:
                yield from self.world_experience.poll()
                if self.world_experience.pending:return
            if self.children and self.scene_ready:
                yield from self.children.poll_lessons()
            if self.cultivation:self.scene_cleanup.extend(self.cultivation.expire_items())
            if self.fashion and self.scene_ready:self.scene_cleanup.extend(self.fashion.expire())
            if(self.scene_ready and self.shadow and not self.shadow.created
               and not self._puppet_enabled() and terrain is not None):
                sample=terrain.player_sample(self.npcs.scene,self.shadow.owner,self.npcs.map_id)
                if sample:yield from self.shadow.initialize(sample['position'])
            packets=[]
            from native_raid_team import RaidTeam
            if type(self.team)is RaidTeam:
                packets.extend(self.team.poll_replies())
                if self.scene_ready:
                    packets.extend(self.team.registry.personal_friends.sync(self.team.lease,self.roles.roles))
            if self.timed_appearance and self.scene_ready:packets.extend(self.timed_appearance.sync())
            packets.extend(self.shenbing_ground.poll())
            packets.extend(self.fashion_summons.poll())
            packets.extend(self.wenxin_trees.poll())
            packets.extend(self.starlight_summons.poll())
            packets.extend(self.white_egret_summons.poll())
            packets.extend(self.fashion_spatial.poll())
            if self.housing and self.travel:
                packets.extend(self.housing.interaction.poll(self.travel))
                self.housing.bath.observe(self)
            packets.extend(self.shenbing_dabei.poll())
            if self.puppet_runtime:packets.extend(self.puppet_runtime.poll())
            if self.skill_facts:
                packets.extend(self.skill_facts.poll())
                packets.extend(self.skill_facts.resume_cloud_body(self._dispatch_request))
            if self.mana_restore:packets.extend(self.mana_restore.poll())
            if self.fashion_youyu is None:
                if self.portal:packets.extend(self.portal.poll_replies())
                if self.instances:packets.extend(self.instances.poll_xiaoye() or [])
                if self.instances:packets.extend(self.instances.poll_league() or [])
                if self.instances:packets.extend(self.instances.poll_manor() or [])
                packets.extend(self._travel_replies())
            if self.gm and self.scene_ready:packets.extend(self.gm.poll())
            if self.family and self.scene_ready:packets.extend(self.family.poll_replies())
            if self.instances:packets.extend(self.instances.return_if_family_membership_lost() or [])
            if self.instances and self.scene_ready:packets.extend(self.instances.expire_haihe())
            if self.instances:packets.extend(self.instances.expire_feitian() or [])
            if self.family:
                for work in self.family.field_runtimes():packets.extend(work.poll())
            if self.role and self.scene_ready:
                from native_recovery_medicine import poll as poll_recovery_medicine
                packets.extend(poll_recovery_medicine(self))
                packets.extend(housing_construction.poll(self.active[2], scene_map=housing_legacy_scene.public_map(self),
                                                        world=self.npcs))
            if self.family_drunk:
                packets.extend(self.family_drunk.poll())
                if self.scene_ready:packets.extend(self.family_drunk.mailbox.poll_gift_mail())
            if self.family_brewing:packets.extend(self.family_brewing.poll())
            if self.calendar and self.scene_ready:packets.extend(self.calendar.poll_replies())
            if self.identity and self.scene_ready:packets.extend(self.identity.poll_replies())
            for h in self.active:
                if hasattr(h,'poll_replies'):
                    world=self.world_mobs
                    if h is self.active[0] and world and world.xiaoye_scope is not None:
                        with self.social.lock:
                            entry=h.entry_skills
                            timed=h.pending or (entry is not None and (entry.pending is not None
                                                or getattr(entry,'_career_phase_retries',None)))
                            packets.extend(world.sync_xiaoye(world.clock(),force=bool(timed)))
                            due=h.poll_replies()
                            packets.extend(self.accepted_combat(due))
                    else:
                        due=h.poll_replies()
                        packets.extend(self.accepted_combat(due) if h is self.active[0] else due)
                    if(self.player_combat is not None and self.player_combat.blocked or
                       self.shared_npc is not None and self.shared_npc.blocked):
                        yield from self._with_scene_cleanup(packets)
                        return
                    if due and h is self.active[0]:
                        # The skill transaction is committed. Send its result
                        # before running the NPC and encounter ticks.
                        yield from self._with_scene_cleanup(packets)
                        packets=[]
            if self.npcs:packets.extend(self.npcs.poll_replies())
            if self.world_mobs:packets.extend(self.world_mobs.poll_replies())
            if self.dungeon:
                due=self.dungeon.poll_replies();packets.extend(due)
                from native_dungeon_shichenzhou import Shichenzhou
                from native_dungeon_jiaowang import Jiaowang
                if due and type(self.dungeon.document_mechanics)in(Shichenzhou,Jiaowang):
                    # 机关路径已提交；先交付本批次，后续自主单位失败不能吞掉它。
                    yield from self._with_scene_cleanup(packets)
                    packets=[]
            from native_career_entity_runtime import poll_packets as entity_packets
            if self.scene_ready:
                from native_career_image_profile import poll_packets as image_profile_packets
                packets.extend(image_profile_packets(self))
                packets.extend(entity_packets(self))
                if self.sister_runtime:packets.extend(self.sister_runtime.poll())
            if type(self.team)is RaidTeam:self.team.refresh_effects()
            if self.world_experience and self.scene_ready:packets.extend(self.world_experience.poll())
            yield from self._with_scene_cleanup(packets)
        def _close_youyu(self,reason):
            if self.player_combat is not None:
                self.player_combat.close(reason);self.player_combat=None
            self._player_requests.clear()
            if self.fashion_youyu is not None:
                self.fashion_youyu.close(reason)
                self.fashion_youyu=None
            self._youyu_requests.clear()
        def _close_shared_npc(self,reason):
            if self.shared_npc is not None:
                from native_longshou_party_incoming import preclose as preclose_shared_incoming
                preclose_shared_incoming(self.shared_npc)
                from native_longshou_party_combat import preclose as preclose_shared_combat
                preclose_shared_combat(self.shared_npc)
                self.shared_npc.close(reason)
                if self.shared_npc.combat is not None:self.shared_npc.combat.poll()
                self.shared_npc=None
            self._shared_npc_requests.clear()
        def close(self,*,release_connection=True):
            connection=self.connection
            try:
                self.roles.rename.clear()
                self.roles.face.delivery=None
                self._close_shared_npc('disconnect')
                self._close_youyu('disconnect')
                if self.housing:self.housing.interaction.clear()
                self.fashion_summons.clear()
                self.wenxin_trees.clear()
                self.starlight_summons.clear()
                self.white_egret_summons.clear()
                self.fashion_spatial.clear()
                try:
                    if self.travel:self.travel.pause_instance()
                finally:
                    if self.team:self.team.detach();self.team=None
                    if self.sister_runtime:self.sister_runtime.close()
                    self.sister_owner=None
                    from native_career_entity_runtime import reset as reset_entities
                    reset_entities(self)
                    if self.puppet_runtime:self.puppet_runtime.close()
                    self.connection=None
                    self.power4_paused=True
                    if len(self.active)>1:self.active[1].reset_power4()
                    if self.identity:self.identity.close()
                    if self.dungeon:self.dungeon.cancel_intro('disconnect')
                    if self.world_mobs and self.world_mobs.league_cannons is not None:self.world_mobs.league_cannons.close()
                    if self.portal:self.portal.close();self.portal=None
            finally:
                self.connection=None
                terrain_closer=getattr(terrain,'close_connection',None)
                if release_connection and terrain_closer is not None:terrain_closer(connection)
    return [Coordinator()]
