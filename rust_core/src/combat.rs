use pyo3::prelude::*;

/// Fast batch 2D/3D circle target filtering for dungeon/world AOE skills.
/// Input: center (cx, cy), max_radius, list of (actor_id, x, y).
/// Output: list of (actor_id, distance) sorted by ascending distance.
#[pyfunction]
pub fn filter_circle_targets(
    cx: f64,
    cy: f64,
    radius: f64,
    candidates: Vec<(u64, f64, f64)>,
) -> Vec<(u64, f64)> {
    let r2 = radius * radius;
    let mut hits: Vec<(u64, f64)> = candidates
        .into_iter()
        .filter_map(|(id, x, y)| {
            let dx = x - cx;
            let dy = y - cy;
            let d2 = dx * dx + dy * dy;
            if d2 <= r2 {
                Some((id, d2.sqrt()))
            } else {
                None
            }
        })
        .collect();
    hits.sort_by(|a, b| a.1.total_cmp(&b.1));
    hits
}

/// Fast Rust core for offline combat damage mitigation / crit / block arithmetic.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn compute_mitigated_damage(
    raw_external: f64,
    raw_internal: f64,
    ext_def: f64,
    int_def: f64,
    is_crit: bool,
    crit_mult: f64,
    is_blocked: bool,
    block_absorb: f64,
    broken_dingli_mult: f64,
    outgoing_mult: f64,
    incoming_mult: f64,
) -> i64 {
    let ext_after = raw_external * (1.0 - ext_def / (ext_def + 2000.0).max(1.0));
    let int_after = raw_internal * (1.0 - int_def / (int_def + 2000.0).max(1.0));
    let mut dmg = (ext_after + int_after).max(1.0);
    if is_crit {
        dmg *= crit_mult;
    }
    if is_blocked {
        dmg *= (1.0 - block_absorb).clamp(0.0, 1.0);
    }
    dmg *= broken_dingli_mult * outgoing_mult * incoming_mult;
    dmg.round().max(1.0) as i64
}
