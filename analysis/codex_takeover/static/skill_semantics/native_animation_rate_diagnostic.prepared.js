/* Prepared read-only diagnostic. Not loaded by startup. Exact own RID/full-SN association only. */
(function () {
  'use strict';
  const cfg = {"max_records":128,"max_instances":16,"max_per_instance":16,"max_curve_points":16,"max_errors":8,"module":"WuXia_Client_dx12.exe","module_size":143314944,"image_base":4194304,"guards":[{"name":"curve_vector_offset","va":78003288,"bytes":[72,131,192,80]},{"name":"curve_element_name","va":86156424,"bytes":[115,116,65,110,105,109,97,116,105,111,110,83,112,101,101,100,83,99,97,108,101,0]},{"name":"curve_scale_offset","va":78003875,"bytes":[72,131,193,4]},{"name":"report_state_byte_offset","va":78004632,"bytes":[72,131,193,108]},{"name":"report_state_type_size","va":78004710,"bytes":[65,184,1,0,0,0]},{"name":"global_scale_boolean_offset","va":78004904,"bytes":[72,131,193,109]},{"name":"global_scale_boolean_type_size","va":78004982,"bytes":[65,184,1,0,0,0]},{"name":"graph_key_interner","va":5734316,"bytes":[72,141,21,85,248,240,4]},{"name":"graph_key_global","va":5734328,"bytes":[72,137,5,25,138,48,6]},{"name":"receiver_cached_scale_store","va":27849079,"bytes":[243,15,17,177,200,5,0,0]},{"name":"receiver_apply_control_parameter","va":27849090,"bytes":[255,144,232,1,0,0]},{"name":"curve_float_pair_read","va":44029956,"bytes":[243,68,15,16,68,193,4]},{"name":"curve_times_base_rate","va":44030103,"bytes":[243,65,15,89,192]},{"name":"curve_apply_graph","va":44030124,"bytes":[255,147,232,1,0,0]},{"name":"behavior_scale_slot_store","va":44031265,"bytes":[243,15,17,84,129,48]},{"name":"behavior_product_first","va":44031278,"bytes":[243,15,16,65,48]},{"name":"behavior_product_second","va":44031288,"bytes":[243,15,89,65,52]},{"name":"behavior_product_store","va":44031293,"bytes":[243,15,17,65,56]},{"name":"common_product_getter_candidate","va":26077472,"bytes":[243,15,16,65,56,195]},{"name":"lua_global_sync_table","va":87199680,"bytes":[248,15,89,5,0,0,0,0,0,89,25,2,0,0,0,0]},{"name":"lua_global_sync_integer_store","va":35215774,"bytes":[137,80,4]},{"name":"full_graph_key","va":88635400,"bytes":[67,111,110,116,114,111,108,80,97,114,97,109,101,116,101,114,115,124,65,99,116,105,111,110,83,112,101,101,100,83,99,97,108,101,0]},{"name":"curve_entry","va":44029792,"bytes":[72,137,116,36,16,87,72,131,236,96,72,139,129,168,0,0]},{"name":"slot_entry","va":44031248,"bytes":[72,137,116,36,24,65,86,72,131,236,80,72,99,194,72,139,241]},{"name":"actor_cache_entry","va":27849040,"bytes":[72,137,92,36,8,72,137,116,36,16,87,72,131,236,48]},{"name":"curve_graph_call_and_return","va":44030124,"bytes":[255,147,232,1,0,0,65,15,40,200,72,139]},{"name":"slot_graph_call_and_return","va":44031498,"bytes":[255,147,232,1,0,0,68,15,40,68,36,32]},{"name":"runtime_constructor_owner_and_sn","va":44008064,"bytes":[72,137,81,8,76,137,65,16]},{"name":"skill_animation_constructor_base_call","va":44020424,"bytes":[232,147,207,255,255]},{"name":"skill_animation_constructor_vtable","va":44020436,"bytes":[72,141,5,37,183,197,2,72,137,6]},{"name":"skill_animation_definition_copy","va":44020456,"bytes":[72,141,78,80,72,139,215,232,172,194,242,253]},{"name":"embedded_definition_copy_vtable","va":9598412,"bytes":[72,141,13,109,139,165,4,72,137,8]},{"name":"caller_original_actor_rid","va":57741959,"bytes":[73,139,22,73,139,206,255,146,176,0,0,0,72,139,208]},{"name":"caller_sn_and_animation_definition","va":57742002,"bytes":[76,139,203,77,139,197,72,139,207,232,192,159,46,255]},{"name":"curve_owner_rid_load","va":44029990,"bytes":[72,139,78,8]},{"name":"curve_owner_rid_resolver_call","va":44030000,"bytes":[232,75,255,197,255,72,139,248]},{"name":"self_actor_from_world","va":40229410,"bytes":[72,139,187,48,1,0,0,72,133,255,116,183]},{"name":"self_actor_rid_getter_call","va":40229422,"bytes":[72,139,71,32,72,141,79,32,255,144,176,0,0,0,72,59,232]},{"name":"self_actor_available","va":40229441,"bytes":[68,56,191,145,14,0,0,72,139,247,73,15,69,247]},{"name":"actor_interface_rid_getter","va":28008704,"bytes":[72,139,129,232,4,0,0,195]},{"name":"runtime_definition_signature_copy","va":9662611,"bytes":[15,183,73,8,102,137,72,8]},{"name":"definition_signature_offset","va":77999076,"bytes":[72,131,193,8]},{"name":"definition_signature_name","va":77999110,"bytes":[72,141,21,211,119,124,0]},{"name":"definition_signature_text","va":86156256,"bytes":[109,95,110,83,105,103,110,97,116,117,114,101,0]},{"name":"definition_signature_u16","va":77999154,"bytes":[65,184,2,0,0,0]},{"name":"begin_log_sn_argument","va":44024422,"bytes":[72,139,83,16,72,137,84,36,40,72,139,83,8,72,137,84,36,32]},{"name":"activation_context_sn_argument","va":57741250,"bytes":[76,139,234,76,139,241]},{"name":"activation_context_lookup","va":57741284,"bytes":[73,139,213,73,139,206,232,241,234,255,255]},{"name":"context_behavior_to_original_lookup","va":57741553,"bytes":[65,139,95,16]},{"name":"context_behavior_id_load","va":57741574,"bytes":[65,139,79,12,232,65,122,90,255]},{"name":"phase_descriptor_context_sn","va":57773952,"bytes":[73,139,157,176,0,0,0]},{"name":"phase_context_lookup_by_full_sn","va":57773984,"bytes":[72,139,211,72,139,200,232,53,107,255,255]},{"name":"phase_context_behavior_id_assignment","va":57775611,"bytes":[65,139,133,148,0,0,0,137,67,12]},{"name":"context_map_buckets_count_key","va":57735913,"bytes":[68,139,73,48,76,141,89,32,76,139,81,40,76,139,194]},{"name":"context_map_exact_u64_key_next","va":57735952,"bytes":[76,59,0,116,11,72,139,64,16,72,133,192,117,242]},{"name":"context_map_value_return","va":57736033,"bytes":[72,139,64,8,72,131,196,88,195]},{"name":"skill_animation_rtti","va":106121768,"bytes":[46,63,65,86,67,83,107,105,108,108,65,110,105,109,66,101,104,97,118,105,111,114,64,64,0]},{"name":"begin_original_format","va":90488496,"bytes":[65,110,105,109,97,116,105,111,110,58,32,112,108,97,121,101,114,32,37,108,108,117,32,115,110,32,37,108,108,117,32,98,101,103,105,110,32,98,97,115,101,32,37,100,32,101,120,116,114,97,32,37,100,0]},{"name":"descriptor_consumer_parameters","va":57773072,"bytes":[72,137,84,36,16,72,137,76,36,8]},{"name":"descriptor_consumer_caller_args","va":57770804,"bytes":[72,141,85,128,73,139,206,232,208,8,0,0]},{"name":"descriptor_packet_skill_copy","va":57779900,"bytes":[76,139,249,139,9,137,138,136,0,0,0]},{"name":"descriptor_packet_request_flow_copy","va":57779933,"bytes":[65,15,183,135,21,2,0,0,69,50,201,102,137,135,144,0,0,0]},{"name":"descriptor_packet_actor_copy","va":57780550,"bytes":[73,139,71,4,72,139,207,72,137,71,24]},{"name":"descriptor_actor_used_by_consumer","va":57773120,"bytes":[76,139,122,24,76,137,125,223]},{"name":"descriptor_request_skill_comparison","va":57773241,"bytes":[69,139,149,136,0,0,0,72,139,17,68,57,82,4]},{"name":"descriptor_request_flow_comparison","va":57773257,"bytes":[65,15,183,133,144,0,0,0,102,57,2]},{"name":"request_record_argument_widths","va":57756367,"bytes":[69,15,183,248,68,139,226]},{"name":"request_record_skill_flow_stores","va":57756422,"bytes":[102,68,137,56,68,137,96,4]},{"name":"native_sn_actor_virtual","va":57770626,"bytes":[72,139,1,72,141,85,128,255,144,0,2,0,0]},{"name":"native_sn_local_fallback_counter","va":57770647,"bytes":[72,139,29,178,175,172,3,72,255,195,72,137,29,168,175,172,3]},{"name":"native_sn_descriptor_store","va":57770696,"bytes":[72,137,93,48]},{"name":"descriptor_initializer_parameter_location","va":57770522,"bytes":[72,141,85,128,73,139,206,232,122,36,0,0]},{"name":"decoded_packet_skill_u32","va":62848768,"bytes":[72,139,209,72,139,203,232,197,132,207,255]},{"name":"decoded_packet_actor_u64","va":62848787,"bytes":[72,141,82,4,72,139,203,232,17,133,207,255]},{"name":"decoded_packet_flow_u16","va":62848933,"bytes":[72,141,151,21,2,0,0,72,139,203,232,220,131,207,255]},{"name":"resolver_world_pointer","va":40228760,"bytes":[72,139,29,185,120,136,4]}]};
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
