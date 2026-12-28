use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;
use std::collections::VecDeque;

const MAX_FRAME: usize = 1024 * 1024 - 4;

#[inline]
fn read_be_u32(buf: &[u8], off: usize) -> u32 {
    u32::from_be_bytes([buf[off], buf[off + 1], buf[off + 2], buf[off + 3]])
}

#[inline]
fn read_le_u32(buf: &[u8], off: usize) -> u32 {
    u32::from_le_bytes([buf[off], buf[off + 1], buf[off + 2], buf[off + 3]])
}

#[inline]
fn push_bounded(q: &mut VecDeque<Vec<u8>>, cap: usize, item: Vec<u8>) {
    if q.len() == cap {
        q.pop_front();
    }
    q.push_back(item);
}

#[inline]
fn take_matching_echo(pending: &mut Vec<u8>, q: &mut VecDeque<Vec<u8>>) -> Option<Vec<u8>> {
    if let Some(pos) = q.iter().position(|r| pending.starts_with(r.as_slice())) {
        let echoed = q.remove(pos).unwrap();
        pending.drain(..echoed.len());
        return Some(echoed);
    }
    None
}

#[inline]
fn has_prefix_match(pending: &[u8], q: &VecDeque<Vec<u8>>) -> bool {
    q.iter().any(|r| r.starts_with(pending))
}

fn to_hex(bytes: &[u8]) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut s = String::with_capacity(bytes.len() * 2);
    for &b in bytes {
        s.push(HEX[(b >> 4) as usize] as char);
        s.push(HEX[(b & 0x0f) as usize] as char);
    }
    s
}

#[pyclass]
#[allow(dead_code)]
pub struct RustFrameReader {
    pending: Vec<u8>,
    allow_npc_stop_echo: bool,
    allow_attribute_echo: bool,
    allow_instance_entry_echo: bool,
    allow_calendar_info_echo: bool,
    allow_knack_info_echo: bool,
    allow_statistics_echo: bool,
    allow_login_3fa_echo: bool,
    allow_manor_info_echo: bool,
    allow_actor_info_echo: bool,
    allow_mode_info_echo: bool,
    allow_rank_info_echo: bool,
    allow_any_s2c_echo_resync: bool,
    allow_stream_resync: bool,
    on_echo: Option<Py<PyAny>>,
    recent_npc_stops: VecDeque<Vec<u8>>,
    recent_attribute_echoes: VecDeque<Vec<u8>>,
    recent_instance_entry_echoes: VecDeque<Vec<u8>>,
    recent_calendar_info_echoes: VecDeque<Vec<u8>>,
    recent_knack_info_echoes: VecDeque<Vec<u8>>,
    recent_statistics_echoes: VecDeque<Vec<u8>>,
    recent_sent_echoes: VecDeque<Vec<u8>>,
}

#[pymethods]
impl RustFrameReader {
    #[new]
    #[pyo3(signature = (*, allow_npc_stop_echo=false, allow_attribute_echo=false, allow_instance_entry_echo=false, allow_calendar_info_echo=false, allow_knack_info_echo=false, allow_statistics_echo=false, allow_login_3fa_echo=false, allow_manor_info_echo=false, allow_actor_info_echo=false, allow_mode_info_echo=false, allow_rank_info_echo=false, allow_any_s2c_echo_resync=false, allow_stream_resync=false, on_echo=None))]
    #[allow(clippy::too_many_arguments)]
    fn new(
        allow_npc_stop_echo: bool,
        allow_attribute_echo: bool,
        allow_instance_entry_echo: bool,
        allow_calendar_info_echo: bool,
        allow_knack_info_echo: bool,
        allow_statistics_echo: bool,
        allow_login_3fa_echo: bool,
        allow_manor_info_echo: bool,
        allow_actor_info_echo: bool,
        allow_mode_info_echo: bool,
        allow_rank_info_echo: bool,
        allow_any_s2c_echo_resync: bool,
        allow_stream_resync: bool,
        on_echo: Option<Py<PyAny>>,
    ) -> Self {
        Self {
            pending: Vec::with_capacity(4096),
            allow_npc_stop_echo,
            allow_attribute_echo,
            allow_instance_entry_echo,
            allow_calendar_info_echo,
            allow_knack_info_echo,
            allow_statistics_echo,
            allow_login_3fa_echo,
            allow_manor_info_echo,
            allow_actor_info_echo,
            allow_mode_info_echo,
            allow_rank_info_echo,
            allow_any_s2c_echo_resync,
            allow_stream_resync,
            on_echo,
            recent_npc_stops: VecDeque::with_capacity(32),
            recent_attribute_echoes: VecDeque::with_capacity(32),
            recent_instance_entry_echoes: VecDeque::with_capacity(32),
            recent_calendar_info_echoes: VecDeque::with_capacity(32),
            recent_knack_info_echoes: VecDeque::with_capacity(32),
            recent_statistics_echoes: VecDeque::with_capacity(32),
            recent_sent_echoes: VecDeque::with_capacity(256),
        }
    }

    fn note_response(&mut self, inner: &[u8]) {
        let len = inner.len();
        if len < 12 || len > MAX_FRAME {
            return;
        }
        let h0 = read_be_u32(inner, 0) as usize;
        let h1 = read_be_u32(inner, 4);
        let h2 = read_be_u32(inner, 8);
        if h0 != len || h1 != h2 {
            return;
        }
        match h1 {
            0x000b if self.allow_npc_stop_echo && len == 24 => {
                push_bounded(&mut self.recent_npc_stops, 32, inner.to_vec());
            }
            0x01bd if self.allow_attribute_echo && len == 32 => {
                push_bounded(&mut self.recent_attribute_echoes, 32, inner.to_vec());
            }
            0x3a6a | 0x72cf if self.allow_instance_entry_echo => {
                push_bounded(&mut self.recent_instance_entry_echoes, 32, inner.to_vec());
            }
            0x05fb | 0x7304
                if self.allow_instance_entry_echo && len == 16 && read_be_u32(inner, 12) == 0 =>
            {
                push_bounded(&mut self.recent_instance_entry_echoes, 32, inner.to_vec());
            }
            0x72c0 if self.allow_instance_entry_echo && len == 61 => {
                push_bounded(&mut self.recent_instance_entry_echoes, 32, inner.to_vec());
            }
            0x6b0a
                if self.allow_calendar_info_echo && len == 16 && read_be_u32(inner, 12) == 0 =>
            {
                push_bounded(&mut self.recent_calendar_info_echoes, 32, inner.to_vec());
            }
            0x1966 if self.allow_knack_info_echo => {
                push_bounded(&mut self.recent_knack_info_echoes, 32, inner.to_vec());
            }
            0x1d6c if self.allow_statistics_echo && len == 24 => {
                push_bounded(&mut self.recent_statistics_echoes, 32, inner.to_vec());
            }
            // Any other exact S2C reply sent on this connection (e.g. 0x37dd limits,
            // 0x1b6d quests, 0x0da3, 0x03fa, 0x5018, 0x5369, 0x0492, 0x38b6) earns one
            // exact byte-identical echo credit, while unknown/unmatched payloads still fail closed.
            _ => {
                if len <= 262_144 {
                    push_bounded(&mut self.recent_sent_echoes, 256, inner.to_vec());
                }
            }
        }
    }

    fn feed<'py>(&mut self, py: Python<'py>, chunk: &[u8]) -> PyResult<Vec<Bound<'py, PyBytes>>> {
        self.pending.extend_from_slice(chunk);
        let mut frames = Vec::new();
        while self.pending.len() >= 4 {
            if let Some(echoed) =
                take_matching_echo(&mut self.pending, &mut self.recent_knack_info_echoes)
            {
                if let Some(cb) = &self.on_echo {
                    cb.bind(py).call1((PyBytes::new(py, &echoed),))?;
                }
                continue;
            }
            if self.allow_knack_info_echo
                && has_prefix_match(&self.pending, &self.recent_knack_info_echoes)
            {
                break;
            }
            if let Some(echoed) =
                take_matching_echo(&mut self.pending, &mut self.recent_statistics_echoes)
            {
                if let Some(cb) = &self.on_echo {
                    cb.bind(py).call1((PyBytes::new(py, &echoed),))?;
                }
                continue;
            }
            if self.allow_statistics_echo
                && has_prefix_match(&self.pending, &self.recent_statistics_echoes)
            {
                break;
            }

            let size = read_le_u32(&self.pending, 0) as usize;
            if self.allow_knack_info_echo
                && self.pending.len() >= 12
                && read_be_u32(&self.pending, 4) == 0x1966
                && read_be_u32(&self.pending, 8) == 0x1966
                && size != 0x1966
            {
                let end = self.pending.len().min(16);
                return Err(PyValueError::new_err(format!(
                    "Unmatched native KNACK INFO bare response: prefix={}",
                    to_hex(&self.pending[..end])
                )));
            }

            let inner_mismatch = (8..=MAX_FRAME).contains(&size)
                && self.pending.len() >= 8
                && (read_be_u32(&self.pending, 4) as usize) != size;

            if !(8..=MAX_FRAME).contains(&size) || inner_mismatch {
                if let Some(echoed) =
                    take_matching_echo(&mut self.pending, &mut self.recent_sent_echoes)
                {
                    if let Some(cb) = &self.on_echo {
                        cb.bind(py).call1((PyBytes::new(py, &echoed),))?;
                    }
                    continue;
                }
                if has_prefix_match(&self.pending, &self.recent_sent_echoes) {
                    break;
                }
                if let Some(echoed) =
                    take_matching_echo(&mut self.pending, &mut self.recent_calendar_info_echoes)
                {
                    if let Some(cb) = &self.on_echo {
                        cb.bind(py).call1((PyBytes::new(py, &echoed),))?;
                    }
                    continue;
                }
                if self.allow_calendar_info_echo
                    && has_prefix_match(&self.pending, &self.recent_calendar_info_echoes)
                {
                    break;
                }
                if let Some(echoed) =
                    take_matching_echo(&mut self.pending, &mut self.recent_instance_entry_echoes)
                {
                    if let Some(cb) = &self.on_echo {
                        cb.bind(py).call1((PyBytes::new(py, &echoed),))?;
                    }
                    continue;
                }
                if self.allow_instance_entry_echo
                    && has_prefix_match(&self.pending, &self.recent_instance_entry_echoes)
                {
                    break;
                }
                let attr_prefix: [u8; 12] = [0, 0, 0, 32, 0, 0, 1, 0xbd, 0, 0, 1, 0xbd];
                let attr_cmp = self.pending.len().min(12);
                if self.allow_attribute_echo && self.pending[..attr_cmp] == attr_prefix[..attr_cmp]
                {
                    if self.pending.len() < 32 {
                        if has_prefix_match(&self.pending, &self.recent_attribute_echoes) {
                            break;
                        }
                    } else if let Some(echoed) =
                        take_matching_echo(&mut self.pending, &mut self.recent_attribute_echoes)
                    {
                        if let Some(cb) = &self.on_echo {
                            cb.bind(py).call1((PyBytes::new(py, &echoed),))?;
                        }
                        continue;
                    }
                }
                let stop_prefix: [u8; 12] = [0, 0, 0, 24, 0, 0, 0, 0x0b, 0, 0, 0, 0x0b];
                let stop_cmp = self.pending.len().min(12);
                if self.allow_npc_stop_echo && self.pending[..stop_cmp] == stop_prefix[..stop_cmp] {
                    if self.pending.len() < 24 {
                        break;
                    }
                    if let Some(echoed) =
                        take_matching_echo(&mut self.pending, &mut self.recent_npc_stops)
                    {
                        if let Some(cb) = &self.on_echo {
                            cb.bind(py).call1((PyBytes::new(py, &echoed),))?;
                        }
                        continue;
                    }
                }
                // Live server fault-tolerance: if the client echoed a bare S2C packet
                // (BE length + repeated opcode) that fell out of the bounded echo window,
                // log via on_echo and safely drain it instead of killing the game socket.
                if self.allow_any_s2c_echo_resync {
                    if self.pending.len() < 12 {
                        break;
                    }
                    let be_len = read_be_u32(&self.pending, 0) as usize;
                    let mid1 = read_be_u32(&self.pending, 4);
                    let mid2 = read_be_u32(&self.pending, 8);
                    if (12..=MAX_FRAME).contains(&be_len) && mid1 == mid2 && mid1 != 0 {
                        if self.pending.len() < be_len {
                            break;
                        }
                        let echoed: Vec<u8> = self.pending.drain(..be_len).collect();
                        if let Some(cb) = &self.on_echo {
                            cb.bind(py).call1((PyBytes::new(py, &echoed),))?;
                        }
                        continue;
                    }
                }
                if self.allow_stream_resync {
                    let n = self.pending.len();
                    let mut found: Option<usize> = None;
                    if n > 12 {
                        for off in 1..=(n - 12) {
                            let le_l = read_le_u32(&self.pending, off) as usize;
                            let be_l = read_be_u32(&self.pending, off + 4) as usize;
                            let m1 = read_be_u32(&self.pending, off + 8);
                            if (8..=MAX_FRAME).contains(&le_l)
                                && be_l == le_l
                                && (1..=0xffff).contains(&m1)
                                && (le_l < 28
                                    || off + 32 > n
                                    || read_be_u32(&self.pending, off + 28) == m1)
                            {
                                found = Some(off);
                                break;
                            }
                        }
                        if found.is_none() {
                            for off in 1..=(n - 12) {
                                let bl = read_be_u32(&self.pending, off) as usize;
                                let m1 = read_be_u32(&self.pending, off + 4);
                                let m2 = read_be_u32(&self.pending, off + 8);
                                if (12..=MAX_FRAME).contains(&bl)
                                    && m1 == m2
                                    && (1..=0xffff).contains(&m1)
                                {
                                    found = Some(off);
                                    break;
                                }
                            }
                        }
                    }
                    if let Some(off) = found {
                        let discarded: Vec<u8> = self.pending.drain(..off).collect();
                        if let Some(cb) = &self.on_echo {
                            cb.bind(py).call1((PyBytes::new(py, &discarded),))?;
                        }
                        continue;
                    }
                    if n > 32 {
                        let discarded: Vec<u8> = self.pending.drain(..(n - 32)).collect();
                        if let Some(cb) = &self.on_echo {
                            cb.bind(py).call1((PyBytes::new(py, &discarded),))?;
                        }
                    }
                    break;
                }
                if inner_mismatch {
                    if self.pending.len() < size + 4 {
                        break;
                    }
                    self.pending.drain(..4 + size);
                    return Err(PyValueError::new_err("Native inner length mismatch"));
                }
                let detail_size = if self.pending.len() >= 12
                    && read_be_u32(&self.pending, 0) == 32
                    && read_be_u32(&self.pending, 4) == 0x1bd
                    && read_be_u32(&self.pending, 8) == 0x1bd
                {
                    32
                } else if self.pending.len() >= 12
                    && read_be_u32(&self.pending, 0) == 24
                    && ((read_be_u32(&self.pending, 4) == 0x1d6c
                        && read_be_u32(&self.pending, 8) == 0x1d6c)
                        || (read_be_u32(&self.pending, 4) == 0x1b6d
                            && read_be_u32(&self.pending, 8) == 0x1b6d))
                {
                    24
                } else {
                    16
                };
                let end = self.pending.len().min(detail_size);
                return Err(PyValueError::new_err(format!(
                    "Native raw frame length outside bounds: {} prefix={}",
                    size,
                    to_hex(&self.pending[..end])
                )));
            }

            if self.pending.len() < size + 4 {
                break;
            }
            let inner_len = read_be_u32(&self.pending, 4) as usize;
            if inner_len != size {
                return Err(PyValueError::new_err("Native inner length mismatch"));
            }
            let frame = PyBytes::new(py, &self.pending[4..4 + size]);
            self.pending.drain(..4 + size);
            frames.push(frame);
        }
        Ok(frames)
    }

    #[getter]
    fn pending_len(&self) -> usize {
        self.pending.len()
    }

    #[getter]
    fn pending<'py>(&self, py: Python<'py>) -> Bound<'py, PyBytes> {
        PyBytes::new(py, &self.pending)
    }
}
