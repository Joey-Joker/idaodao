mod clone_hash;
mod combat;
mod frame_reader;

use pyo3::prelude::*;

#[pyfunction]
fn version() -> &'static str {
    "td_native_rs-0.2.0"
}

#[pymodule]
fn td_native_rs(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(version, m)?)?;
    m.add_function(wrap_pyfunction!(clone_hash::sha256_hex, m)?)?;
    m.add_function(wrap_pyfunction!(clone_hash::clone_plain, m)?)?;
    m.add_function(wrap_pyfunction!(clone_hash::validate_json_value, m)?)?;
    m.add_function(wrap_pyfunction!(clone_hash::hash_py_graph, m)?)?;
    m.add_function(wrap_pyfunction!(clone_hash::fast_json_dumps_pretty_bytes, m)?)?;
    m.add_function(wrap_pyfunction!(combat::filter_circle_targets, m)?)?;
    m.add_function(wrap_pyfunction!(combat::compute_mitigated_damage, m)?)?;
    m.add_class::<frame_reader::RustFrameReader>()?;
    Ok(())
}
