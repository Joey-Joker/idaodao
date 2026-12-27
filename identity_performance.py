"""Read-only original performance resources/capabilities, no reward policy.

The exact2123001 C++ entry is an audited exception to an empty Add/PreCast/
Logic classification. This module does not alter shared effects routing.
"""
from pathlib import Path
from functools import lru_cache
from copy import deepcopy
import hashlib,json,re,math,xml.etree.ElementTree as ET
import identity_performance_protocol as protocol

ROOT=Path(__file__).resolve().parent/'static/identity'
SPECIAL_SKILL_ENTRIES={2123001:{'kind':'native_music_mode_request',
    'compare_va':'0x1a78c3a','gate_va':'0x3780d50','sender_va':'0x3780cf0',
    'opcode':0x4fa7,'pattern':1,'requires_native_tool':{'container':7,'position':3,'native_slot':890},
    'semantics':'Open original music UI through original special-skill path; no passive stats or reward'}}
SUPPORTED_ACTIVITY_ATTRS=frozenset(('ITAE_FREE_PLAY_MUSIC',))
SEEN_LIMIT=512

class PerformanceRuleError(ValueError):pass

@lru_cache(maxsize=1)
def _identity_catalog():
    from identity_catalog import IdentityCatalog
    return IdentityCatalog()

def _table(filename):
    path=ROOT/'resource_tables'/filename
    raw=path.read_bytes()
    return ET.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw)),{'file':str(path),'sha256':hashlib.sha256(raw).hexdigest()}

@lru_cache(maxsize=1)
def catalog():
    tree,source=_table('Anonymous.MusicTable_1165816057.xml');songs={}
    for element in tree.iter('Musics'):
        if 'ID' not in element.attrib:continue
        row=dict(element.attrib);row['prelude']=[[s.attrib['Type'] for s in phrase.iter('Syllables') if 'Type' in s.attrib] for phrase in element.iter('Prelude') if not phrase.attrib]
        key=int(row['ID'])
        if key in songs:raise ValueError('duplicate original music ID')
        songs[key]=row
    config=next(tree.iter('MusicTable'))
    keys={k:[dict(e.attrib) for e in tree.iter(k) if 'ID' in e.attrib] for k in ('mNormalKeyConfig','mFreeKeyConfig')}
    return {'source':source,'configuration':dict(config.attrib),'songs':songs,'keys':keys,'runtime_equivalence_verified':False,
        'tool_domain':{'container':7,'position':3,'native_slot':890},
        'unproved':['server proficiency gain timing','Quyi cost domain','server buff lifetime/targets','note enum integer mapping']}

def capabilities(core,identity_catalog=None):
    """Project actual selected talent effects, never learn/grant extra music."""
    from identity_catalog import IdentityCatalog
    from identity_core import validate_core
    result={'music_ids':[],'native_special_skill_entries':[],'free_play_effects':[],
        'instruments_from_talents':[],'creation_craft_skills':[]}
    c=identity_catalog or _identity_catalog();validate_core(core,c)
    if not core:return result
    music=set();special=set()
    for identity in core['identities']:
        if identity['identity_state']!=2:continue
        for node in identity['talents']:
            original=c.talents[(identity['identity_id'],node['talent_id'],node['talent_level'])]
            for effect in c.effects(original):
                kind=effect['type']
                if kind=='ITE_LEARN_MUSIC':
                    song=effect['param1']
                    if song not in catalog()['songs']:raise ValueError('learned music absent from original catalog')
                    music.add(song)
                elif kind=='ITE_LEARN_SKILL' and effect['param1'] in SPECIAL_SKILL_ENTRIES:special.add(effect['param1'])
                elif kind=='ITAE_FREE_PLAY_MUSIC':result['free_play_effects'].append({'identity_id':identity['identity_id'],'talent_id':node['talent_id'],'talent_level':node['talent_level'],'original':deepcopy(effect['original'])})
                elif kind=='ITE_ADD_ITEM' and effect['param1'] in (4023001,4024001):result['instruments_from_talents'].append(effect['param1'])
                elif kind=='ITE_LEARN_CRAFT_SKILL' and effect['param1']==1:result['creation_craft_skills'].append(deepcopy(effect))
    result['music_ids']=sorted(music)
    result['native_special_skill_entries']=[{'skill_id':key,**deepcopy(SPECIAL_SKILL_ENTRIES[key])} for key in sorted(special)]
    return result

def original_song(music_id):
    if type(music_id) is not int or music_id not in catalog()['songs']:raise ValueError('unknown original music ID')
    return deepcopy(catalog()['songs'][music_id])

def owned_music(core,stored_rows):
    """Original4FAB filtered to real learned talents, preserving earned data.

    Newly learned entries start at0; this does not confer full proficiency or
    bypass the original1000-proficiency automatic-play gate. Parent persists
    resulting learned rows only on a real learning/proficiency transaction.
    """
    rows={}
    for row in stored_rows:
        if type(row) is not dict or set(row)!=set(protocol.MUSIC_FIELDS):raise PerformanceRuleError('music_progress_fields')
        # Exact generated row codec also validates native numeric widths.
        protocol.sync_music(row)
        if row['id'] in rows or row['id'] not in catalog()['songs'] or any(v<0 for v in row.values()):raise PerformanceRuleError('music_progress_duplicate_id_or_negative')
        rows[row['id']]=deepcopy(row)
    owned=capabilities(core)['music_ids']
    filtered=[rows.get(key,dict(id=key,proficiency=0,last_played_time=0,next_play_time=0)) for key in owned]
    return {'rows':filtered,'packets':[protocol.all_music(filtered)]}

def initial_state():
    """Ephemeral per-connection state. Do not persist input-frame traffic."""
    return {'scope':None,'pattern':0,'round':0,'seen':[],'held':[],'last_update':0}

def validate_state(state):
    if type(state) is not dict or set(state)!=set(initial_state()):raise PerformanceRuleError('music_state_shape')
    if type(state['pattern']) is not int or state['pattern'] not in (0,1,2):raise PerformanceRuleError('music_state_pattern')
    if type(state['round']) is not int or state['round']<0:raise PerformanceRuleError('music_state_round')
    if not isinstance(state['last_update'],(int,float)) or isinstance(state['last_update'],bool) or not math.isfinite(state['last_update']) or state['last_update']<0:raise PerformanceRuleError('music_state_timestamp')
    if type(state['seen']) is not list or len(state['seen'])>SEEN_LIMIT or any(type(x) is not str or re.fullmatch('[a-f0-9]{64}',x) is None for x in state['seen']) or len(set(state['seen']))!=len(state['seen']):raise PerformanceRuleError('music_state_replay_window')
    if type(state['held']) is not list or len(state['held'])>128 or any(type(x) is not int or not -2**31<=x<2**31 for x in state['held']) or len(set(state['held']))!=len(state['held']):raise PerformanceRuleError('music_state_held_keys')
    scope=state['scope']
    if scope is not None:
        if type(scope) is not dict or set(scope)!={'actor','scene','template_id','guid'}:raise PerformanceRuleError('music_state_scope')
        if type(scope['actor']) is not int or not 0<scope['actor']<2**64 or type(scope['template_id']) is not int or scope['template_id']<=0:raise PerformanceRuleError('music_state_actor_tool')
        if type(scope['scene']) is not str or not 0<len(scope['scene'])<=128 or type(scope['guid']) is not str or len(scope['guid'])>64:raise PerformanceRuleError('music_state_scene_guid')
    elif state['pattern'] or state['held'] or state['seen']:raise PerformanceRuleError('music_state_without_scope')
    if state['pattern']==0 and (state['held'] or state['seen']):raise PerformanceRuleError('music_inactive_replay_state')

def _now(now):
    if not isinstance(now,(int,float)) or isinstance(now,bool) or not math.isfinite(now) or now<0:raise PerformanceRuleError('music_timestamp')
    return now

def _context(context):
    """Only coordinator-built context; never accept this dict from a wire body."""
    if not context:raise PerformanceRuleError('music_no_scene')
    actor=context.get('actor');scene=context.get('scene')
    if type(actor) is not int or not 0<actor<2**64 or type(scene) is not str or not 0<len(scene)<=128:raise PerformanceRuleError('music_actor_scene')
    if context.get('dead') is not False:raise PerformanceRuleError('music_actor_dead_or_unknown')
    tool=context.get('tool')
    if not isinstance(tool,dict) or tool.get('container')!=7 or tool.get('position')!=3:raise PerformanceRuleError('music_no_native_instrument')
    tid=tool.get('template_id')
    if type(tid) is not int or tid<=0:raise PerformanceRuleError('music_instrument_template')
    # Current39-row owned-RPM catalog and captured vector referents, not a
    # template prefix or a caller-supplied "verified" boolean.
    import identity_tools
    try:original=identity_tools.row(tid)['equipment']
    except ValueError as error:raise PerformanceRuleError('music_unverified_original_tool') from error
    actions=original.get('characteristics')
    if not isinstance(actions,list) or any(type(v) is not int for v in actions) or 3 not in original['positions']:raise PerformanceRuleError('music_original_tool_actions')
    if tool.get('actions')!=actions:raise PerformanceRuleError('music_context_tool_actions_mismatch')
    instrument=1 if 11 in actions else 2 if 12 in actions else 0
    if not instrument:raise PerformanceRuleError('music_tool_is_not_instrument')
    if not context.get('core'):raise PerformanceRuleError('music_identity_not_initialized')
    ability=capabilities(context['core'])
    if 2123001 not in {r['skill_id'] for r in ability['native_special_skill_entries']}:raise PerformanceRuleError('music_original_entry_not_learned')
    free=any(int(e['original'].get('iAttrEffect'+str(i)+'Param1','0'))>0 for e in ability['free_play_effects'] for i in range(1,6) if e['original'].get('enAttrEffect'+str(i))=='ITAE_FREE_PLAY_MUSIC')
    scope={'actor':actor,'scene':scene,'template_id':tid,'guid':str(tool.get('guid',''))}
    if len(scope['guid'])>64:raise PerformanceRuleError('music_tool_guid')
    return scope,instrument,ability,free

def _result(state,packets=(),diagnostics=(),**extra):
    validate_state(state)
    return {'progress':state,'packets':list(packets),'effects':[],'grants':[],'costs':{},
        'diagnostics':list(diagnostics),'state_is_ephemeral':True,**extra}

def _stop(state,now,reason):
    old=deepcopy(state);packets=[]
    if old['scope'] is not None and old['pattern']:
        actor=old['scope']['actor']
        # Release every outstanding note. The real UI sender24C5BC0 uses
        # iInputs=-1/iTime0 as its clear-all key-up event.
        packets.append(protocol.free_sync({'actor':actor,'down':[],'up':[(-1,0)]}))
        packets.append(protocol.stop_sync(actor,0))
        packets.append(protocol.mode_result(0))
    result=initial_state();result['round']=old['round'];result['last_update']=_now(now)
    return _result(result,packets,[{'event':'music_stopped','reason':reason,'old_scope':old['scope']}])

def reconcile(context,state,now):
    """Call before activity commands and on scene/role/death/tool transitions."""
    state=deepcopy(state or initial_state());validate_state(state);_now(now)
    if state['scope'] is None:return _result(state)
    try:scope,_,_,free=_context(context)
    except (ValueError,KeyError,TypeError):return _stop(state,now,'context_revoked')
    if scope!=state['scope']:return _stop(state,now,'scene_role_or_tool_changed')
    if state['pattern']==2 and not free:return _stop(state,now,'free_play_talent_revoked')
    return _result(state)

def quote(context,state,command,now):
    """Pure free-performance adapter; no proficiency, buff or currency rewards.

    Mode1 opens the real normal panel but actual score/prelude playback remains
    unimplemented and is explicitly refused. Mode2 needs original free-play
    talent. Replay prevention is a bounded512-frame same-round hash window,
    not an invented interpretation of native iTime (its units are unproved).
    """
    previous=deepcopy(state or initial_state());validate_state(previous);_now(now)
    action=command.get('action')
    if action=='music_stop' or action=='music_mode' and type(command.get('pattern')) is int and command['pattern']==0:
        # Native client SwitchMusicModeRsp(0x4fa8, pattern=0) calls MusicWindow::SetVisible(false)
        # (0x24c4780), which unconditionally sends 0x4fa7(pattern=0) and resets character pose.
        # Only emit stop/mode_result(0) when actually leaving an active performance mode; echoing
        # 0x4fa8(0) when already inactive causes an infinite 25Hz ping-pong storm and pose twitching.
        return _stop(previous,now,'requested_exit' if action=='music_mode' else 'requested_stop')
    checked=reconcile(context,previous,now)
    if checked['packets']:
        # A frame queued in an old map cannot reopen its revoked session.
        if action not in ('music_mode','music_stop'):return checked
    current=checked['progress'];scope,instrument,ability,free=_context(context)
    if action=='music_mode':
        pattern=command.get('pattern')
        if type(pattern) is not int or pattern not in (0,1,2):raise PerformanceRuleError('music_pattern')
        if pattern==2 and not free:raise PerformanceRuleError('music_free_play_talent_not_learned')
        if current['scope']==scope and current['pattern']==pattern:
            return _result(current,[protocol.mode_result(pattern)],['idempotent_mode_retry'])
        packets=list(checked['packets'])
        if current['pattern']:
            packets+=_stop(current,now,'switch_pattern')['packets']
        current={'scope':scope,'pattern':pattern,'round':current['round']+1,'seen':[],'held':[],'last_update':now}
        packets.append(protocol.mode_result(pattern))
        # All-music is filtered to the actual selected talents. Initial0
        # proficiency is deliberately not emitted here: owner supplies its
        # persisted original learned-song records separately through4FAB.
        return _result(current,packets,[{'event':'music_mode','instrument':instrument}],owned_music_ids=ability['music_ids'])
    if action=='music_stop':
        return _stop(current,now,'requested_stop')
    if action!='music_free':raise PerformanceRuleError('original_score_or_group_play_not_implemented')
    if current['scope']!=scope or current['pattern']!=2 or not free:raise PerformanceRuleError('music_free_mode_not_active')
    frame=command.get('frame')
    if not isinstance(frame,dict) or frame.get('actor')!=scope['actor']:raise PerformanceRuleError('music_frame_scope')
    packet=protocol.free_sync(frame) # Original native bounds validated here.
    if command.get('listener_count',0) not in (0,1,2,3,4,5,6,7,8):raise PerformanceRuleError('music_listener_count')
    # No unvalidated listener IDs cause a cross-unit broadcast in local mode.
    # Parent sends the returned own-actor packet on this connection only.
    fingerprint=hashlib.sha256(packet).hexdigest()
    if fingerprint in current['seen']:return _result(current,diagnostics=['duplicate_free_frame_ignored'])
    current['seen']=(current['seen']+[fingerprint])[-SEEN_LIMIT:]
    held=set(current['held'])
    for key,_ in frame['down']:held.add(key)
    for key,_ in frame['up']:
        if key==-1:held.clear()
        else:held.discard(key)
    if len(held)>128:raise PerformanceRuleError('music_held_key_budget')
    current['held']=sorted(held);current['last_update']=now
    return _result(current,[packet],[{'event':'music_free_frame','down':len(frame['down']),'up':len(frame['up'])}])
