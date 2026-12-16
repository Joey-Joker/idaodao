/* Prepared read-only diagnostic. Not loaded by startup. Exact own RID/full-SN association only. */
(function () {
  'use strict';
  const cfg = __ANIMATION_DIAGNOSTIC_CONFIG__;
  const state = { installed: false, armed: false, records: 0, errors: 0,
    epoch: 0, instances: new Map(), phaseBindings: new Map(), phaseObservations: 0, failure: null };
  const handles = [];
  let base = null;
  const pc = va => base.add(va - cfg.image_base);
  const finite = n => typeof n === 'number' && Number.isFinite(n);
  function readable(p, n) {
    if (!p || p.isNull() || n < 1 || n > 4096) return false;
    const r = Process.findRangeByAddress(p);
    return !!r && r.protection.indexOf('r') >= 0 && p.compare(r.base) >= 0 && p.add(n).compare(r.base.add(r.size)) <= 0;
  }
  function read(p, kind) {
    const n = kind === 'pointer' ? 8 : kind === 'byte' ? 1 : kind === 'u16' ? 2 : 4;
    if (!readable(p, n)) return null;
    if (kind === 'pointer') return p.readPointer();
    if (kind === 'byte') return p.readU8();
    if (kind === 'u16') return p.readU16();
    const value = kind === 'float' ? p.readFloat() : p.readS32();
    return finite(value) ? value : null;
  }
  function hex(p) { return p && !p.isNull() ? p.toString() : null; }
  function error(where, exception) {
    if (state.errors >= cfg.max_errors) return;
    state.errors++;
    try { send({ event: 'animation_rate_read_error', epoch: state.epoch, where,
      message: String(exception).slice(0, 180), actor: null, root: null, flow: null }); } catch (_) {}
  }
  function admit(kind, instance) {
    if (!state.installed || !state.armed || state.records >= cfg.max_records) return false;
    const key = kind + ':' + instance.toString();
    if (!state.instances.has(key)) {
      if (state.instances.size >= cfg.max_instances) return false;
      state.instances.set(key, 0);
    }
    const count = state.instances.get(key);
    if (count >= cfg.max_per_instance) return false;
    state.instances.set(key, count + 1); state.records++;
    return true;
  }
  function emit(kind, instance, context, values) {
    if (!admit(kind.indexOf('receiver_') === 0 ? 'receiver' : kind === 'descriptor_consumed' ? 'descriptor' : 'behavior', instance)) return;
    try {
      send(Object.assign({ event: 'native_animation_rate', kind, epoch: state.epoch,
        sequence: state.records, wall_ms: Date.now(), thread_id: context.threadId,
        instance: instance.toString(), actor: null, root: null, flow: null,
        original_behavior_pointer: null,
        correlation: 'root/flow only from original consumed descriptor by exact own Actor/full SN/current context; no timestamp attribution',
        server_paid_authority_verified: false,
        native_rate_restored: false, read_only: true }, values()));
    } catch (e) { error(kind, e); }
  }
  function curve(p) {
    const begin = read(p.add(0xa0), 'pointer'), end = read(p.add(0xa8), 'pointer');
    const index = read(p.add(0x150), 'int'), time = read(p.add(0x1c), 'float');
    const result = { index, negative_time_1c: time, curve_pointer: hex(begin), points: [], complete: false };
    if (!begin || !end || begin.isNull() || end.compare(begin) < 0 || end.compare(begin.add(2048)) > 0) return result;
    const bytes = end.sub(begin).toInt32();
    if (bytes < 0 || bytes % 8 || bytes > 2048) return result;
    result.count = bytes / 8;
    const count = Math.min(result.count, cfg.max_curve_points);
    if (count && !readable(begin, count * 8)) return result;
    for (let i = 0; i < count; i++) {
      result.points.push({ time: read(begin.add(i * 8), 'float'), scale: read(begin.add(i * 8 + 4), 'float') });
    }
    result.complete = count === result.count;
    return result;
  }
  function ownActor(rid, receiver) {
    const unknown = { actor: null, actor_root: null, actor_identity_verified: false,
      actor_identity_origin: 'unknown: current world/self/RID/availability must all match' };
    try {
      const world = read(pc(0x6ee5058), 'pointer');
      if (!world || world.isNull()) return unknown;
      const actor = read(world.add(0x130), 'pointer');
      if (!actor || actor.isNull() || (receiver && !actor.equals(receiver))) return unknown;
      const vt = read(actor, 'pointer'), sub = read(actor.add(0x20), 'pointer');
      if (!vt || !vt.equals(pc(0x54aee18)) || !sub || !sub.equals(pc(0x54af540))) return unknown;
      const getter = read(sub.add(0xb0), 'pointer');
      if (!getter || !getter.equals(pc(0x1ab6100)) || read(actor.add(0xe91), 'byte') !== 0) return unknown;
      const actualRID = read(actor.add(0x508), 'pointer');
      if (!actualRID || actualRID.isNull() || (rid && !actualRID.equals(rid))) return unknown;
      // Stable exact identity within this sample; no lookup call or timestamp join.
      const world2 = read(pc(0x6ee5058), 'pointer'), actor2 = read(world.add(0x130), 'pointer');
      const rid2 = read(actor.add(0x508), 'pointer');
      if (!world2 || !world2.equals(world) || !actor2 || !actor2.equals(actor) || !rid2 || !rid2.equals(actualRID)
          || !read(actor, 'pointer').equals(vt) || !read(actor.add(0x20), 'pointer').equals(sub)
          || read(actor.add(0xe91), 'byte') !== 0) return unknown;
      return { actor: actualRID.toString(), actor_root: actor.toString(), actor_identity_verified: true,
        actor_identity_origin: 'guarded world+130 complete ManPlayer; original +20 virtual+B0 getter is root+508; exact RID equality; stable reread' };
    } catch (_) { return unknown; }
  }
  function originalContext(p, rid, identity, suppliedSN) {
    const unknown = { original_behavior_id: null, original_behavior_context: null,
      original_context_identity_verified: false, context_sn_is_protocol_flow: false,
      original_context_origin: 'unknown; requires exact original u64 SN lookup and stable current own Actor' };
    if (!identity.actor_identity_verified) return unknown;
    try {
      const world = read(pc(0x6ee5058), 'pointer'), actor = world && read(world.add(0x130), 'pointer');
      if (!actor || actor.toString() !== identity.actor_root) return unknown;
      const manager = actor.add(0x20), buckets = read(manager.add(0x28), 'pointer');
      const count = read(manager.add(0x30), 'int'), sn = suppliedSN || read(p.add(0x10), 'pointer');
      if (!buckets || buckets.isNull() || !Number.isInteger(count) || count < 1 || count > 65536 || !sn || sn.isNull()) return unknown;
      const index = Number(BigInt(sn.toString()) % BigInt(count));
      let node = read(buckets.add(index * 8), 'pointer');
      const seen = new Set();
      for (let n = 0; n < 64 && node && !node.isNull(); n++) {
        if (seen.has(node.toString())) return unknown;
        seen.add(node.toString());
        const key = read(node, 'pointer');
        if (!key) return unknown;
        if (key.equals(sn)) {
          const value = read(node.add(8), 'pointer');
          if (!value || value.isNull()) return unknown;
          const behavior = read(value.add(0x0c), 'int'), level = read(value.add(0x10), 'int');
          if (!Number.isInteger(behavior) || behavior <= 0 || !Number.isInteger(level) || level < 0) return unknown;
          const stable = ownActor(rid, actor);
          if (!stable.actor_identity_verified || (p && !read(p.add(0x10), 'pointer').equals(sn))
              || !read(manager.add(0x28), 'pointer').equals(buckets) || read(manager.add(0x30), 'int') !== count
              || !read(node, 'pointer').equals(sn) || !read(node.add(8), 'pointer').equals(value)
              || read(value.add(0x0c), 'int') !== behavior || read(value.add(0x10), 'int') !== level) return unknown;
          return { original_behavior_id: behavior, original_behavior_level: level,
            original_behavior_context: value.toString(), original_context_identity_verified: true,
            context_sn_is_protocol_flow: false,
            original_context_origin: 'original370fae0 exact full-u64 SN map lookup; context+0c assigned descriptor+94 at371195fb and used by3711106; stable reread. Root and protocol flow remain unknown.' };
        }
        node = read(node.add(0x10), 'pointer');
      }
      return unknown;
    } catch (_) { return unknown; }
  }
  function phaseIdentity(s) {
    const unknown = { root: null, flow: null, original_descriptor_association_verified: false,
      server_paid_authority_verified: false };
    if (!s.actor_identity_verified || !s.original_context_identity_verified || !s.context_sn_10) return unknown;
    const b = state.phaseBindings.get(s.actor + ':' + s.context_sn_10);
    if (!b || b.ambiguous || b.actor_root !== s.actor_root || b.context !== s.original_behavior_context || b.behavior !== s.original_behavior_id) return unknown;
    const world = read(pc(0x6ee5058), 'pointer');
    if (!world || world.toString() !== b.world) return unknown;
    return { root: b.skill, flow: b.flow, original_descriptor_association_verified: true,
      root_field_semantics: 'original decoded BC packet skill/request ID; not an independently verified learned/paid permission',
      flow_field_semantics: 'original descriptor90 request flow from decoded packet215; not truncated context SN',
      descriptor_behavior_id: b.behavior, descriptor_consumer: pc(0x3718c10).toString(),
      server_paid_authority_verified: false };
  }
  function descriptorValues(packet, desc) {
    const rid = read(desc.add(0x18), 'pointer'), wireRID = read(packet.add(4), 'pointer');
    const sn = read(desc.add(0xb0), 'pointer'), skill = read(desc.add(0x88), 'int');
    const flow = read(desc.add(0x90), 'u16'), behavior = read(desc.add(0x94), 'int');
    const packetSkill = read(packet, 'int'), packetFlow = read(packet.add(0x215), 'u16');
    const routine = read(packet.add(0x217), 'u16');
    if (!rid || !wireRID || !rid.equals(wireRID) || !sn || sn.isNull() || !Number.isInteger(skill) || skill <= 0
        || skill !== packetSkill || !Number.isInteger(flow) || flow !== packetFlow || !Number.isInteger(behavior) || behavior <= 0
        || !Number.isInteger(routine)) return null;
    const identity = ownActor(rid, null), world = read(pc(0x6ee5058), 'pointer');
    if (!identity.actor_identity_verified || !world) return null;
    return { rid, sn, skill, flow, behavior, routine, identity, world: world.toString() };
  }
  function consumedDescriptor(packet, desc, before) {
    const after = descriptorValues(packet, desc);
    if (!after || after.identity.actor_root !== before.identity.actor_root || after.world !== before.world
        || !after.rid.equals(before.rid) || !after.sn.equals(before.sn) || after.skill !== before.skill
        || after.flow !== before.flow || after.behavior !== before.behavior || after.routine !== before.routine) return {
      root: null, flow: null, original_descriptor_association_verified: false,
      association_reason: 'original descriptor/packet/Actor changed during original consumer' };
    const context = originalContext(null, after.rid, after.identity, after.sn);
    const value = Object.assign({ context_sn_10: after.sn.toString() }, after.identity, context);
    if (!context.original_context_identity_verified || context.original_behavior_id !== after.behavior) return Object.assign(value,
      { root: null, flow: null, original_descriptor_association_verified: false, association_reason: 'original matching context was not established' });
    const key = after.rid.toString() + ':' + after.sn.toString(), old = state.phaseBindings.get(key);
    if (old && (old.ambiguous || old.skill !== after.skill || old.flow !== after.flow || old.actor_root !== after.identity.actor_root
        || old.world !== after.world || old.context !== context.original_behavior_context)) {
      state.phaseBindings.set(key, { ambiguous: true });
      return Object.assign(value, { root: null, flow: null, original_descriptor_association_verified: false,
        association_reason: 'same exact Actor/SN has conflicting original request/context; no association until explicit sampler reset' });
    }
    if (!old && state.phaseBindings.size >= cfg.max_instances) return Object.assign(value,
      { root: null, flow: null, original_descriptor_association_verified: false, association_reason: 'bounded descriptor ledger full' });
    state.phaseBindings.set(key, Object.freeze({ skill: after.skill, flow: after.flow, behavior: after.behavior,
      actor_root: after.identity.actor_root, world: after.world, context: context.original_behavior_context }));
    return Object.assign(value, phaseIdentity(value), { original_packet_routine: after.routine,
      association_reason: 'original consumer completed; exact full-u64 SN/context/behavior/current own Actor proof, no clock join' });
  }
  function snapshot(p) {
    const vt = read(p, 'pointer');
    const getter = vt ? read(vt.add(0xb0), 'pointer') : null;
    const knownClass = !!vt && vt.equals(pc(0x5656a00));
    const rid = read(p.add(8), 'pointer'), sn = read(p.add(0x10), 'pointer');
    const copyVT = knownClass ? read(p.add(0x50), 'pointer') : null;
    const copyKnown = !!copyVT && copyVT.equals(pc(0x5380140));
    const identity = knownClass ? ownActor(rid, null) : { actor: null, actor_identity_verified: false };
    const value = Object.assign({ runtime_actor_rid_08: knownClass ? hex(rid) : null,
      raw_owner_key_08: hex(rid), raw_behavior_key_10: hex(sn),
      context_sn_10: knownClass ? hex(sn) : null, context_sn_is_protocol_flow: false,
      runtime_class: knownClass ? 'CSkillAnimBehavior' : null,
      definition_copy: copyKnown ? p.add(0x50).toString() : null,
      definition_local_signature_u16: copyKnown ? read(p.add(0x58), 'u16') : null,
      definition_signature_is_fullskill_behavior_id: false,
      raw_keys_are_actor_or_original_definition: false,
      slots: [read(p.add(0x30), 'float'), read(p.add(0x34), 'float')],
      product_38: read(p.add(0x38), 'float'), base_getter: hex(getter),
      matched_original_product_getter: !!getter && getter.equals(pc(0x18de920)), curve: curve(p) },
      identity, originalContext(p, rid, identity));
    return Object.assign(value, phaseIdentity(value));
  }
  function derived(s, kind) {
    if (!s.matched_original_product_getter || !finite(s.product_38)) return null;
    let factor = null;
    if (kind === 'graph_after_curve' && Number.isInteger(s.curve.index) && s.curve.index >= 0 && s.curve.index < s.curve.points.length) {
      factor = s.curve.points[s.curve.index].scale;
    } else if (kind === 'graph_after_slot' && s.curve.complete && finite(s.curve.negative_time_1c)) {
      let left = -s.curve.negative_time_1c; factor = 1;
      for (const point of s.curve.points) {
        if (!finite(point.time)) return null;
        left = Math.fround(left - point.time); // Original subss uses f32 at every curve boundary.
        if (left <= 0) { factor = point.scale; break; }
      }
    }
    if (!finite(factor)) return null;
    if (factor <= 0) factor = 1;
    const value = Math.fround(Math.fround(s.product_38) * Math.fround(factor));
    return finite(value) ? value : null;
  }
  function attach(va, callbacks) {
    const guarded = {};
    for (const name of Object.keys(callbacks)) guarded[name] = function () {
      try { callbacks[name].apply(this, arguments); } catch (e) { error(name, e); }
    };
    handles.push(Interceptor.attach(pc(va), guarded));
  }
  function status() {
    return { installed: state.installed, armed: state.armed, records: state.records,
      errors: state.errors, epoch: state.epoch, instances: state.instances.size,
      failure: state.failure, max_records: cfg.max_records,
      max_instances: cfg.max_instances, max_per_instance: cfg.max_per_instance,
      max_curve_points: cfg.max_curve_points, phase_bindings: state.phaseBindings.size,
      phase_observations: state.phaseObservations,
      actor_correlation: 'exact guarded own RID; original request tuple only by full-SN/current-context descriptor association',
      server_paid_authority_verified: false, native_rate_restored: false };
  }
  const api = {
    animationratestatus: status,
    animationratearm: function () {
      if (state.installed) {
        state.epoch++; state.records = 0; state.errors = 0; state.instances.clear();
        state.phaseBindings.clear(); state.phaseObservations = 0; state.armed = true;
      }
      return status();
    },
    animationratedisarm: function () { state.armed = false; return status(); }
  };
  try {
    if (Process.arch !== 'x64') throw new Error('Original x64 client required');
    const module = Process.getModuleByName(cfg.module);
    if (module.size !== cfg.module_size) throw new Error('Original module image size mismatch');
    base = module.base;
    for (const guard of cfg.guards) {
      const address = pc(guard.va), expected = guard.bytes;
      if (!readable(address, expected.length)) throw new Error('Unreadable byte guard: ' + guard.name);
      const actual = new Uint8Array(address.readByteArray(expected.length));
      if (actual.length !== expected.length || expected.some((b, i) => b !== actual[i])) throw new Error('Byte guard mismatch: ' + guard.name);
    }
    for (const name of Object.keys(api)) if (Object.prototype.hasOwnProperty.call(rpc.exports, name)) throw new Error('Diagnostic RPC name already owned');
    attach(0x3718c10, {
      onEnter: function (args) {
        this.phaseBefore = null;
        if (!state.installed || !state.armed || state.records >= cfg.max_records || state.phaseObservations >= cfg.max_instances) return;
        state.phaseObservations++;
        if (!this.returnAddress || !this.returnAddress.equals(pc(0x3718340))) return;
        this.phasePacket = args[0]; this.phaseDesc = args[1];
        this.phaseBefore = descriptorValues(this.phasePacket, this.phaseDesc);
      },
      onLeave: function (_) {
        if (this.phaseBefore) emit('descriptor_consumed', this.phaseDesc, this,
          () => consumedDescriptor(this.phasePacket, this.phaseDesc, this.phaseBefore));
      }
    });
    attach(0x29fd760, {
      onEnter: function (args) {
        this.rateInstance = args[0];
        emit('curve_enter', this.rateInstance, this, () => snapshot(this.rateInstance));
      },
      onLeave: function (_) {
        emit('curve_leave', this.rateInstance, this, () => snapshot(this.rateInstance));
      }
    });
    attach(0x29fdd10, {
      onEnter: function (args) {
        this.rateInstance = args[0]; this.rateSlot = args[1].toInt32();
        emit('slot_enter', this.rateInstance, this, () => Object.assign(snapshot(this.rateInstance),
          { requested_slot: this.rateSlot, input_float_observed: null, input_float_reason: 'No audited XMM2 reader; original post-call slots are recorded instead' }));
      },
      onLeave: function (_) {
        emit('slot_leave', this.rateInstance, this, () => Object.assign(snapshot(this.rateInstance), { requested_slot: this.rateSlot }));
      }
    });
    for (const item of [{ va: 0x29fd8b2, kind: 'graph_after_curve', receiver: 'rdi' }, { va: 0x29fde10, kind: 'graph_after_slot', receiver: 'r14' }]) {
      attach(item.va, { onEnter: function () {
        const instance = this.context.rsi, receiver = this.context[item.receiver];
        emit(item.kind, instance, this, () => {
          const value = snapshot(instance);
          const rid = read(instance.add(8), 'pointer');
          const identity = value.runtime_class ? ownActor(rid, receiver) : { actor: null, actor_identity_verified: false };
          const result = Object.assign(value, { graph_receiver_actor: hex(receiver), graph_call_completed_at: pc(item.va).toString(),
            graph_value_observed: null, graph_value_derived: derived(value, item.kind),
            graph_value_origin: 'derived only if actual vtable+B0 equals original guarded product getter;not direct XMM2 observation',
            receiver_cached_5c8: read(receiver.add(0x5c8), 'float'), receiver_cache_is_current_curve_graph_value: false },
            identity, originalContext(instance, rid, identity));
          return Object.assign(result, phaseIdentity(result));
        });
      } });
    }
    attach(0x1a8f150, {
      onEnter: function (args) {
        this.rateReceiver = args[0];
        emit('receiver_cache_enter', this.rateReceiver, this, () => Object.assign(
          { receiver_cached_5c8: read(this.rateReceiver.add(0x5c8), 'float') }, ownActor(null, this.rateReceiver)));
      },
      onLeave: function (_) {
        emit('receiver_cache_leave', this.rateReceiver, this, () => Object.assign(
          { receiver_cached_5c8: read(this.rateReceiver.add(0x5c8), 'float') }, ownActor(null, this.rateReceiver)));
      }
    });
    state.installed = true;
  } catch (e) {
    state.failure = String(e).slice(0, 180); state.armed = false;
    for (const handle of handles) { try { handle.detach(); } catch (_) {} }
    state.installed = false;
  }
  if (!Object.keys(api).some(name => Object.prototype.hasOwnProperty.call(rpc.exports, name))) rpc.exports = Object.assign({}, rpc.exports, api);
})();
