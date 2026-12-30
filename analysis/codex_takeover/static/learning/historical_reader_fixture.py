"""Test-only immutable historical metadata, never a live reader override.

The original Fusion producer changed after5aa was normally stopped. Pure
supplied-memory tests use the successful capture's fixed metadata, while a
separate test verifies production loaders reject the changed current source.
"""
from pathlib import Path
import hashlib,json
from static.learning import joint_condition_reader as joint
from static.learning import common_cast_dependency_reader as common
REAL_JOINT_LOAD=joint.load_manifest
REAL_COMMON_LOAD=common.load_request


def joint_manifest():
    raw=(joint.HERE/'joint_condition_manifest.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=joint.MANIFEST_SHA256:raise ValueError('Historical fixture manifest SHA')
    return json.loads(raw)


def common_request():
    raw=(common.HERE/'common_cast_dependency_manifest.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=common.MANIFEST_SHA256:raise ValueError('Historical fixture common manifest SHA')
    request=json.loads(raw);ref=request['source'];blob=(common.CORE/ref['path']).read_bytes()
    if len(blob)!=ref['bytes']or hashlib.sha256(blob).hexdigest()!=ref['sha256']:raise ValueError('Historical fixture successful capture SHA')
    source=json.loads(blob)
    if source['session']!=common.SOURCE_SESSION or not source['capture_complete']or not source['conditions']['stable']:raise ValueError('Historical complete source required')
    return request,source
