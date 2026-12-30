"""One precomposed image namespace/outbox proposal per original transaction."""
import copy
from native_career_state_patch import compose
from native_career_image_owner import NS,Prepared,_store

def combine(owner,parts):
 parts=[p for p in parts if p is not None]
 if not parts:return None
 if len(parts)==1:return parts[0]
 first=parts[0];targets={};jobs={};packets=[];handled=[];deferred=[]
 for p in parts:
  if type(p)is not Prepared or p.owner is not owner:raise ValueError('Same actual image owner proposals required')
  owner.validate(p)
  if p.before!=first.before or p.store_identity is not first.store_identity or _store(p.after_store_state)!=_store(first.after_store_state)or p.source is not first.source or p.receipt is not None:raise ValueError('Image proposals do not share one original source/Store boundary')
  for t in p.targets:
   old=targets.get(t.actor)
   if old is not None and(old.node is not t.node or old.generation!=t.generation or old.before!=t.before):raise ValueError('Image producers disagree about actual subject snapshot')
   targets[t.actor]=t
  for g in p.jobs:
   if g.token in jobs and jobs[g.token]is not g:raise ValueError('Image producers disagree about original ground source')
   jobs[g.token]=g
  packets.extend(p.packets);handled.extend(p.handled_actions);deferred.extend(p.unexecuted_deferred)
 after=compose({NS:first.before},[{NS:p.after}for p in parts])[NS]
 # compose checks each exact before/after path,including outbox conflicts.
 # One resulting plan owns all jobs;sequential full-branch installers would
 # otherwise prune a sibling producer's still-pending ground request.
 return owner._plan('combined',after,first.state,source=first.source,draft=first.after_store_state,
     targets=targets.values(),jobs=jobs.values(),packets=packets,handled=handled,deferred=deferred)

def prepare(image_owner,commit,*,initial=None):
 """Main supplies its already-prepared minimal creation request if present."""
 from native_career_phase_bridge import Commit as PhaseCommit
 from native_career_cast_bridge import Commit as CastCommit
 import native_career_image_follow as follow
 import native_career_image_damage as damage
 parts=[initial]
 if type(commit)is PhaseCommit:
  # Mirror-hit follow must not chase the real subject in place of the actual
  # image. That source-specific image-target geometry remains explicit defer.
  if damage.TOKEN not in commit.phase.facts:parts.append(follow.prepare(image_owner,commit))
  elif damage.quoted_hit(commit.phase)is not None:parts.append(damage.prepare_commit(image_owner,commit))
 if initial is None and type(commit)is CastCommit:parts.append(follow.prepare_original_retreat(image_owner,commit))
 return combine(image_owner,parts)
