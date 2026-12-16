"""Ordinary-profile release gate,enabled in the unified source candidate.

The final reviewed release changes this source constant before its freeze.
No mutable environment switch or hot reload can silently enable a session.
Explicit cold-test profile booleans retain their existing isolated meaning.
"""
import copy

ENABLED=True

def project(profile):
 key='_description_semantics_enabled'
 if key in profile:
  if type(profile[key])is not bool:raise ValueError('Explicit career description boolean required')
  return profile
 if not ENABLED:return profile
 out=copy.deepcopy(profile);out[key]=True;return out
