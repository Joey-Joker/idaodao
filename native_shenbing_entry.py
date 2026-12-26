"""Detached God decorators for the existing career Entry owner.

This adapter grants no new casts and owns no clocks, costs or persistence.
Call profile_decorators after all non-God decorator sources have composed;
call row_overlay after Knack's row overlay, before the existing Entry planner.
110 is dispatched by the separate local targeting adapter, never a scalar.
"""
import copy
try:
    from td_native_rs import clone_plain as _rs_clone_plain
except ImportError:
    _rs_clone_plain = None
from native_shenbing_advanced import (owned_decorators, resources,
    decorate_entry_row, DAMAGE_IDS, matches, POLICY as ADVANCED_POLICY)

POLICY='offline-owned-shenbing-entry-composition-v1'


def profile_decorators(profile,progress):
    """Full current-level union, retaining every other system's owned IDs.

    Reprojection removes only this adapter's previously recorded God source.
    Ownership collisions with another source are retained explicitly in base.
    Normal production composition should always pass a fresh growth profile.
    """
    if type(profile)is not dict:raise ValueError('Fresh composed profile required')
    out=_rs_clone_plain(profile) if _rs_clone_plain is not None else copy.deepcopy(profile)
    previous=out.pop('_shenbing_entry',None)
    base=tuple(out.get('deco_ids',()))
    if previous is not None:
        if previous.get('policy')!=POLICY or tuple(previous.get('union',()))!=base:
            raise ValueError('Shenbing decorator source union changed without fresh composition')
        base=tuple(previous['base'])
    own=tuple(owned_decorators(progress))
    known={int(k)for k in resources()}
    if not set(own)<=known:raise ValueError('Unreviewed Shenbing decorator resource')
    union=tuple(owned_decorators(progress,base=base))
    out['deco_ids']=list(union)
    out['_shenbing_entry']=dict(policy=POLICY,base=list(base),owned=list(own),union=list(union))
    return out


def owned_ids(profile):
    meta=profile.get('_shenbing_entry')
    if meta is None:return ()
    if(meta.get('policy')!=POLICY or tuple(meta.get('union',()))!=tuple(profile.get('deco_ids',()))
       or not set(meta.get('owned',()))<=set(profile.get('deco_ids',()))):
        raise ValueError('Shenbing decorator composition identity changed')
    return tuple(meta['owned'])


def row_overlay(profile,row):
    """One original God overlay over a current Knack-derived Entry row.

    Repeated queries are idempotent. A changed God selection requires a fresh
    undecorated row; it cannot retain earlier rank callbacks or multipliers.
    Null captured callbacks are explicitly preserved. Their missing server
    behavior is supplied only by dedicated source-bound/local runtime paths.
    """
    own=owned_ids(profile)
    ids=tuple(i for i in own if resources()[str(i)]['effect_kind']!='penetration_without_client_dispatch')
    old=row.get('_shenbing_semantics')
    if old is not None:
        tag=row.get('_shenbing_entry_overlay')
        if old.get('policy')!=ADVANCED_POLICY or tag!=dict(policy=POLICY,owned=list(ids)):
            raise ValueError('Fresh original Entry row required after Shenbing selection change')
        return copy.deepcopy(row)
    if not ids:return copy.deepcopy(row)
    words=row.get('words',())
    group=row.get('group_at8',words[2] if len(words)>2 else 0)
    if type(group)is not int or group<1:return copy.deepcopy(row)
    out=decorate_entry_row(row,ids,allow_original_empty=True)
    out['_shenbing_entry_overlay']=dict(policy=POLICY,owned=list(ids))
    return out


def attach_active(controller):
    """Add only proven learned Peacock roots and their non-castable closure."""
    from native_shenbing_active import entry_resources
    extra=entry_resources(controller.profile)
    controller.rows.update(copy.deepcopy(extra['rows']))
    controller.data['entries'].update(copy.deepcopy(extra['entries']))
    controller.data['rows']=controller.rows
    return frozenset(extra['entries'])


def damage_row_overlay(profile,row):
    """Numeric original coefficients for ordinary,non-Entry damage catalogs.

    Profile rows stay fresh. Entry phases replace their damage node using the
    already overlaid stage row;they must not multiply this catalog node again.
    """
    ids=tuple(i for i in owned_ids(profile)if i in DAMAGE_IDS)
    if not ids:return row
    words=row.get('words',())
    if len(words)<15:return row
    group=row.get('group_at8',words[2])
    if type(group)is not int or group<1:return row
    if not any(matches(resources()[str(i)],group,words[11:15])for i in ids):return row
    if row.get('_shenbing_semantics'):raise ValueError('Fresh profile damage row required')
    return decorate_entry_row(row,ids)
