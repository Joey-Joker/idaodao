use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{
    PyBool, PyByteArray, PyBytes, PyDict, PyFloat, PyFrozenSet, PyInt, PyList, PySet, PyString,
    PyTuple,
};
use sha2::{Digest, Sha256};

#[inline]
fn digest_to_hex(digest: impl AsRef<[u8]>) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let bytes = digest.as_ref();
    let mut out = String::with_capacity(bytes.len() * 2);
    for &b in bytes {
        out.push(HEX[(b >> 4) as usize] as char);
        out.push(HEX[(b & 0x0f) as usize] as char);
    }
    out
}

#[pyfunction]
pub fn sha256_hex(data: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(data);
    digest_to_hex(hasher.finalize())
}

fn clone_plain_inner<'py>(
    py: Python<'py>,
    obj: &Bound<'py, PyAny>,
    deepcopy_fn: &mut Option<Py<PyAny>>,
) -> PyResult<Py<PyAny>> {
    if obj.is_none()
        || obj.is_exact_instance_of::<PyInt>()
        || obj.is_exact_instance_of::<PyBool>()
        || obj.is_exact_instance_of::<PyFloat>()
        || obj.is_exact_instance_of::<PyString>()
        || obj.is_exact_instance_of::<PyBytes>()
    {
        return Ok(obj.clone().unbind());
    }
    if obj.is_exact_instance_of::<PyDict>() {
        let d = obj.downcast::<PyDict>()?;
        let out = PyDict::new(py);
        for (k, v) in d.iter() {
            let ck = clone_plain_inner(py, &k, deepcopy_fn)?;
            let cv = clone_plain_inner(py, &v, deepcopy_fn)?;
            out.set_item(ck, cv)?;
        }
        return Ok(out.into_any().unbind());
    }
    if obj.is_exact_instance_of::<PyList>() {
        let l = obj.downcast::<PyList>()?;
        let mut items = Vec::with_capacity(l.len());
        for item in l.iter() {
            items.push(clone_plain_inner(py, &item, deepcopy_fn)?);
        }
        return Ok(PyList::new(py, items)?.into_any().unbind());
    }
    if obj.is_exact_instance_of::<PyTuple>() {
        let t = obj.downcast::<PyTuple>()?;
        let mut items = Vec::with_capacity(t.len());
        for item in t.iter() {
            items.push(clone_plain_inner(py, &item, deepcopy_fn)?);
        }
        return Ok(PyTuple::new(py, items)?.into_any().unbind());
    }
    let fn_obj = match deepcopy_fn {
        Some(f) => f.bind(py),
        None => {
            let f = py.import("copy")?.getattr("deepcopy")?.unbind();
            deepcopy_fn.insert(f).bind(py)
        }
    };
    Ok(fn_obj.call1((obj,))?.unbind())
}

#[pyfunction]
pub fn clone_plain(py: Python<'_>, obj: &Bound<'_, PyAny>) -> PyResult<Py<PyAny>> {
    let mut deepcopy_fn = None;
    clone_plain_inner(py, obj, &mut deepcopy_fn)
}

/// Exact Rust equivalent of cultivation_state.validate_json(value).
fn validate_json_inner(obj: &Bound<'_, PyAny>, depth: usize, budget: &mut i64) -> PyResult<()> {
    *budget -= 1;
    if *budget < 0 || depth > 14 {
        return Err(PyValueError::new_err("Cultivation state exceeds bounds"));
    }
    if obj.is_none() || obj.is_exact_instance_of::<PyBool>() {
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyInt>() {
        // Range: [-2^63, 2^64)
        if obj.extract::<i64>().is_ok() || obj.extract::<u64>().is_ok() {
            return Ok(());
        }
        return Err(PyValueError::new_err("Cultivation integer outside bounds"));
    }
    if obj.is_exact_instance_of::<PyString>() {
        let s = obj.downcast::<PyString>()?;
        let text = s.to_str()?;
        if text.chars().count() > 8192 || text.as_bytes().contains(&0) {
            return Err(PyValueError::new_err("Invalid cultivation text"));
        }
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyList>() {
        let l = obj.downcast::<PyList>()?;
        if l.len() > 20000 {
            return Err(PyValueError::new_err("Cultivation array bound"));
        }
        for item in l.iter() {
            validate_json_inner(&item, depth + 1, budget)?;
        }
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyDict>() {
        let d = obj.downcast::<PyDict>()?;
        if d.len() > 20000 {
            return Err(PyValueError::new_err("Cultivation map bound"));
        }
        for (k, v) in d.iter() {
            if !k.is_exact_instance_of::<PyString>() {
                return Err(PyValueError::new_err(
                    "Cultivation keys must be bounded strings",
                ));
            }
            let ks = k.downcast::<PyString>()?.to_str()?;
            let klen = ks.chars().count();
            if !(1..=128).contains(&klen) || ks.as_bytes().contains(&0) {
                return Err(PyValueError::new_err(
                    "Cultivation keys must be bounded strings",
                ));
            }
            validate_json_inner(&v, depth + 1, budget)?;
        }
        return Ok(());
    }
    Err(PyValueError::new_err(
        "Cultivation values must be canonical JSON without floats",
    ))
}

#[pyfunction]
pub fn validate_json_value(obj: &Bound<'_, PyAny>) -> PyResult<()> {
    let mut budget: i64 = 100_000;
    validate_json_inner(obj, 0, &mut budget)
}

/// Streaming SHA-256 hash directly over a Python object graph without allocating
/// multi-megabyte pickle buffers. Detects any in-place mutation of nested fields.
fn hash_py_inner(
    py: Python<'_>,
    obj: &Bound<'_, PyAny>,
    hasher: &mut Sha256,
    pickle_dumps: &mut Option<Py<PyAny>>,
) -> PyResult<()> {
    if obj.is_none() {
        hasher.update([0u8]);
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyBool>() {
        let b: bool = obj.extract()?;
        hasher.update([1u8, b as u8]);
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyInt>() {
        if let Ok(v) = obj.extract::<i64>() {
            hasher.update([2u8]);
            hasher.update(v.to_le_bytes());
            return Ok(());
        }
        if let Ok(v) = obj.extract::<u64>() {
            hasher.update([3u8]);
            hasher.update(v.to_le_bytes());
            return Ok(());
        }
        let s = obj.str()?;
        let sb = s.to_str()?.as_bytes();
        hasher.update([4u8]);
        hasher.update((sb.len() as u64).to_le_bytes());
        hasher.update(sb);
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyFloat>() {
        let f: f64 = obj.extract()?;
        hasher.update([5u8]);
        hasher.update(f.to_bits().to_le_bytes());
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyString>() {
        let sb = obj.downcast::<PyString>()?.to_str()?.as_bytes();
        hasher.update([6u8]);
        hasher.update((sb.len() as u64).to_le_bytes());
        hasher.update(sb);
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyBytes>() {
        let b = obj.downcast::<PyBytes>()?.as_bytes();
        hasher.update([7u8]);
        hasher.update((b.len() as u64).to_le_bytes());
        hasher.update(b);
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyByteArray>() {
        let ba = obj.downcast::<PyByteArray>()?;
        let b = unsafe { ba.as_bytes() };
        hasher.update([8u8]);
        hasher.update((b.len() as u64).to_le_bytes());
        hasher.update(b);
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyList>() {
        let l = obj.downcast::<PyList>()?;
        hasher.update([9u8]);
        hasher.update((l.len() as u64).to_le_bytes());
        for item in l.iter() {
            hash_py_inner(py, &item, hasher, pickle_dumps)?;
        }
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyTuple>() {
        let t = obj.downcast::<PyTuple>()?;
        hasher.update([10u8]);
        hasher.update((t.len() as u64).to_le_bytes());
        for item in t.iter() {
            hash_py_inner(py, &item, hasher, pickle_dumps)?;
        }
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyDict>() {
        let d = obj.downcast::<PyDict>()?;
        hasher.update([11u8]);
        hasher.update((d.len() as u64).to_le_bytes());
        for (k, v) in d.iter() {
            hash_py_inner(py, &k, hasher, pickle_dumps)?;
            hash_py_inner(py, &v, hasher, pickle_dumps)?;
        }
        return Ok(());
    }
    if obj.is_exact_instance_of::<PySet>() || obj.is_exact_instance_of::<PyFrozenSet>() {
        let tag = if obj.is_exact_instance_of::<PySet>() { 12u8 } else { 13u8 };
        hasher.update([tag]);
        let mut item_hashes: Vec<[u8; 32]> = Vec::new();
        for item in obj.try_iter()? {
            let item = item?;
            let mut ih = Sha256::new();
            hash_py_inner(py, &item, &mut ih, pickle_dumps)?;
            item_hashes.push(ih.finalize().into());
        }
        item_hashes.sort_unstable();
        hasher.update((item_hashes.len() as u64).to_le_bytes());
        for ih in item_hashes {
            hasher.update(ih);
        }
        return Ok(());
    }
    // Dataclasses / State / custom objects with __dict__: hash class name + __dict__
    if let Ok(dict_obj) = obj.getattr("__dict__") {
        if dict_obj.is_exact_instance_of::<PyDict>() {
            let cls_name = obj.get_type().qualname()?;
            let cb = cls_name.to_str()?.as_bytes();
            hasher.update([14u8]);
            hasher.update((cb.len() as u64).to_le_bytes());
            hasher.update(cb);
            hash_py_inner(py, &dict_obj, hasher, pickle_dumps)?;
            return Ok(());
        }
    }
    // Fallback for exotic objects (slots-only dataclasses, etc.): pickle.dumps(obj, 5)
    let dumps = match pickle_dumps {
        Some(f) => f.bind(py),
        None => {
            let f = py.import("pickle")?.getattr("dumps")?.unbind();
            pickle_dumps.insert(f).bind(py)
        }
    };
    let pickled = dumps.call1((obj, 5))?;
    let pb = pickled.downcast::<PyBytes>()?.as_bytes();
    hasher.update([15u8]);
    hasher.update((pb.len() as u64).to_le_bytes());
    hasher.update(pb);
    Ok(())
}

#[pyfunction]
pub fn hash_py_graph(py: Python<'_>, obj: &Bound<'_, PyAny>) -> PyResult<String> {
    let mut hasher = Sha256::new();
    let mut pickle_dumps = None;
    hash_py_inner(py, obj, &mut hasher, &mut pickle_dumps)?;
    Ok(digest_to_hex(hasher.finalize()))
}

/// Fast UTF-8 JSON serializer matching Python's
/// `json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=2) + '\n'`.
fn write_json_str(out: &mut Vec<u8>, s: &str) {
    out.push(b'"');
    let bytes = s.as_bytes();
    let mut last = 0;
    for (i, &b) in bytes.iter().enumerate() {
        let esc: Option<&[u8]> = match b {
            b'"' => Some(b"\\\""),
            b'\\' => Some(b"\\\\"),
            0x08 => Some(b"\\b"),
            0x0c => Some(b"\\f"),
            b'\n' => Some(b"\\n"),
            b'\r' => Some(b"\\r"),
            b'\t' => Some(b"\\t"),
            0x00..=0x1f => {
                if last < i {
                    out.extend_from_slice(&bytes[last..i]);
                }
                const HEX: &[u8; 16] = b"0123456789abcdef";
                out.extend_from_slice(&[
                    b'\\',
                    b'u',
                    b'0',
                    b'0',
                    HEX[(b >> 4) as usize],
                    HEX[(b & 0x0f) as usize],
                ]);
                last = i + 1;
                continue;
            }
            _ => None,
        };
        if let Some(rep) = esc {
            if last < i {
                out.extend_from_slice(&bytes[last..i]);
            }
            out.extend_from_slice(rep);
            last = i + 1;
        }
    }
    if last < bytes.len() {
        out.extend_from_slice(&bytes[last..]);
    }
    out.push(b'"');
}

#[inline]
fn write_indent(out: &mut Vec<u8>, depth: usize) {
    out.push(b'\n');
    let spaces = depth * 2;
    const SPACES: [u8; 32] = [b' '; 32];
    let mut rem = spaces;
    while rem > 0 {
        let chunk = rem.min(32);
        out.extend_from_slice(&SPACES[..chunk]);
        rem -= chunk;
    }
}

fn write_json_value(out: &mut Vec<u8>, obj: &Bound<'_, PyAny>, depth: usize) -> PyResult<()> {
    if obj.is_none() {
        out.extend_from_slice(b"null");
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyBool>() {
        let b: bool = obj.extract()?;
        out.extend_from_slice(if b { b"true" } else { b"false" });
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyInt>() {
        if let Ok(v) = obj.extract::<i64>() {
            let mut buf = itoa::Buffer::new();
            out.extend_from_slice(buf.format(v).as_bytes());
            return Ok(());
        }
        if let Ok(v) = obj.extract::<u64>() {
            let mut buf = itoa::Buffer::new();
            out.extend_from_slice(buf.format(v).as_bytes());
            return Ok(());
        }
        let s = obj.str()?;
        out.extend_from_slice(s.to_str()?.as_bytes());
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyFloat>() {
        let f: f64 = obj.extract()?;
        if !f.is_finite() {
            return Err(PyValueError::new_err(
                "Out of range float values are not JSON compliant",
            ));
        }
        let s = obj.str()?;
        out.extend_from_slice(s.to_str()?.as_bytes());
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyString>() {
        let s = obj.downcast::<PyString>()?.to_str()?;
        write_json_str(out, s);
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyList>() {
        let l = obj.downcast::<PyList>()?;
        if l.is_empty() {
            out.extend_from_slice(b"[]");
            return Ok(());
        }
        out.push(b'[');
        let next = depth + 1;
        for (i, item) in l.iter().enumerate() {
            if i > 0 {
                out.push(b',');
            }
            write_indent(out, next);
            write_json_value(out, &item, next)?;
        }
        write_indent(out, depth);
        out.push(b']');
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyTuple>() {
        let t = obj.downcast::<PyTuple>()?;
        if t.is_empty() {
            out.extend_from_slice(b"[]");
            return Ok(());
        }
        out.push(b'[');
        let next = depth + 1;
        for (i, item) in t.iter().enumerate() {
            if i > 0 {
                out.push(b',');
            }
            write_indent(out, next);
            write_json_value(out, &item, next)?;
        }
        write_indent(out, depth);
        out.push(b']');
        return Ok(());
    }
    if obj.is_exact_instance_of::<PyDict>() {
        let d = obj.downcast::<PyDict>()?;
        if d.is_empty() {
            out.extend_from_slice(b"{}");
            return Ok(());
        }
        out.push(b'{');
        let next = depth + 1;
        for (i, (k, v)) in d.iter().enumerate() {
            if i > 0 {
                out.push(b',');
            }
            write_indent(out, next);
            if k.is_exact_instance_of::<PyString>() {
                write_json_str(out, k.downcast::<PyString>()?.to_str()?);
            } else if k.is_exact_instance_of::<PyInt>() {
                out.push(b'"');
                let s = k.str()?;
                out.extend_from_slice(s.to_str()?.as_bytes());
                out.push(b'"');
            } else if k.is_exact_instance_of::<PyBool>() {
                let b: bool = k.extract()?;
                out.extend_from_slice(if b { b"\"true\"" } else { b"\"false\"" });
            } else if k.is_none() {
                out.extend_from_slice(b"\"null\"");
            } else {
                return Err(PyValueError::new_err("JSON dict key must be str/int/bool/None"));
            }
            out.extend_from_slice(b": ");
            write_json_value(out, &v, next)?;
        }
        write_indent(out, depth);
        out.push(b'}');
        return Ok(());
    }
    Err(PyValueError::new_err(format!(
        "Object of type {} is not JSON serializable",
        obj.get_type().name()?
    )))
}

#[pyfunction]
pub fn fast_json_dumps_pretty_bytes<'py>(
    py: Python<'py>,
    obj: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyBytes>> {
    let mut out = Vec::with_capacity(65536);
    write_json_value(&mut out, obj, 0)?;
    out.push(b'\n');
    Ok(PyBytes::new(py, &out))
}
