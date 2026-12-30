use super::*;
use quick_xml::{events::Event, Reader};
use std::{collections::HashSet, ops::Range, sync::Arc};

#[derive(Clone)]
struct Bytes(Arc<Vec<u8>>);
impl AsRef<[u8]> for Bytes {
    fn as_ref(&self) -> &[u8] {
        self.0.as_slice()
    }
}
type Archive = ZipArchive<Cursor<Bytes>>;
struct Edit {
    span: Range<usize>,
    key: Option<String>,
}
struct Plan {
    xml: String,
    edits: Vec<Edit>,
}
#[pyclass(frozen)]
pub struct Source {
    archive: Archive,
    plans: HashMap<usize, Plan>,
}

// Join only adjacent text runs inside a paragraph. Store byte offsets into the
// original UTF-8, keeping run properties and unknown markup byte-for-byte.
fn plan(xml: String, scan: bool) -> Result<Plan, String> {
    let mut reader = Reader::from_str(&xml);
    let mut stack = 0usize;
    let mut root = false;
    let mut start = None;
    let mut runs = Vec::new();
    let mut edits = vec![];
    let mut plain = String::new();
    loop {
        let before = reader.buffer_position() as usize;
        let event = reader.read_event().map_err(|e| e.to_string())?;
        if stack == 0 {
            match &event {
                Event::Start(_) | Event::Empty(_) if root => {
                    return Err("multiple XML roots".into())
                }
                Event::Start(_) | Event::Empty(_) => root = true,
                Event::Text(t) if !t.as_ref().iter().all(u8::is_ascii_whitespace) => {
                    return Err("text outside XML root".into())
                }
                Event::CData(_) | Event::GeneralRef(_) => {
                    return Err("data outside XML root".into())
                }
                _ => {}
            }
        }
        match event {
            Event::DocType(_) => return Err("DTD is disabled".into()),
            Event::Start(e) => {
                stack += 1;
                if stack > 128 {
                    return Err("XML depth limit exceeded".into());
                }
                if start.is_some() {
                    return Err("nested markup in text".into());
                }
                if scan && e.local_name().as_ref() == b"t" {
                    start = Some(reader.buffer_position() as usize);
                }
            }
            Event::End(e) => {
                stack = stack.checked_sub(1).ok_or("unexpected close")?;
                if let Some(a) = start.take() {
                    let s = xml.get(a..before).ok_or("invalid text span")?;
                    if !s.is_empty() {
                        runs.push((plain.len(), a, s.len()));
                        plain.push_str(s);
                    }
                }
                if scan && e.local_name().as_ref() == b"p" {
                    record(&mut plain, &mut runs, &mut edits)?
                }
            }
            Event::Empty(e) if matches!(e.local_name().as_ref(), b"br" | b"tab" | b"cr") => {
                record(&mut plain, &mut runs, &mut edits)?
            }
            Event::Eof => break,
            _ => {}
        }
    }
    if !root {
        return Err("missing XML root".into());
    }
    if stack != 0 {
        return Err("unclosed XML".into());
    }
    Ok(Plan { xml, edits })
}
fn record(
    s: &mut String,
    runs: &mut Vec<(usize, usize, usize)>,
    out: &mut Vec<Edit>,
) -> Result<(), String> {
    let mut pos = 0;
    while let Some(offset) = s[pos..].find("{{") {
        let a = pos + offset;
        let Some(end) = s[a + 2..].find("}}") else {
            break;
        };
        let b = a + 2 + end + 2;
        let key = s[a + 2..b - 2].trim();
        pos = b;
        if key.is_empty()
            || key.len() > 256
            || !key
                .chars()
                .all(|c| c.is_alphanumeric() || "_.-".contains(c))
        {
            continue;
        }
        let first = runs.partition_point(|&(x, _, len)| x + len <= a);
        for &(x, raw, len) in &runs[first..] {
            if x >= b {
                break;
            }
            if out.len() >= 500000 {
                return Err("placeholder limit exceeded".into());
            }
            out.push(Edit {
                span: raw + a.saturating_sub(x)..raw + (b - x).min(len),
                key: if x <= a { Some(key.to_owned()) } else { None },
            });
        }
    }
    s.clear();
    runs.clear();
    Ok(())
}
fn check_zip(bytes: &[u8]) -> Result<usize, String> {
    let tail = &bytes[bytes.len().saturating_sub(65557)..];
    let i = tail
        .windows(4)
        .rposition(|v| v == b"PK\x05\x06")
        .ok_or("missing ZIP directory")?;
    let e = tail.get(i..i + 22).ok_or("truncated ZIP")?;
    if u16::from_le_bytes([e[10], e[11]]) > 10000
        || u32::from_le_bytes([e[12], e[13], e[14], e[15]]) > 16 * 1024 * 1024
    {
        return Err("ZIP directory limit exceeded".into());
    }
    Ok(u16::from_le_bytes([e[10], e[11]]) as usize)
}
pub fn parse(bytes: Vec<u8>, max: u64) -> Result<Source, String> {
    let entries = check_zip(&bytes)?;
    let mut archive =
        ZipArchive::new(Cursor::new(Bytes(Arc::new(bytes)))).map_err(|e| e.to_string())?;
    if archive.len() != entries {
        return Err("duplicate or inconsistent ZIP entries".into());
    }
    let mut remaining = max;
    let mut plans = HashMap::new();
    let mut names = HashSet::new();
    for i in 0..archive.len() {
        let mut f = archive.by_index(i).map_err(|e| e.to_string())?;
        let name = f.name().to_owned();
        let lower = name.to_ascii_lowercase();
        if lower.starts_with("_xmlsignatures/") || lower.ends_with("vbaproject.bin") {
            return Err("signed and macro-enabled packages unsupported".into());
        }
        if name.starts_with('/')
            || name.contains(['\\', ':', '\0'])
            || name.split('/').any(|s| s == ".." || s == ".")
            || !names.insert(lower)
        {
            return Err("invalid or duplicate package path".into());
        }
        let cap = remaining.min(64 << 20);
        let size = f.size();
        if size > cap {
            return Err("uncompressed size limit exceeded".into());
        }
        let mut input = (&mut f).take(cap + 1);
        let n = if name.ends_with(".xml") || name.ends_with(".rels") {
            let mut s = String::with_capacity(size.min(1024 * 1024) as usize);
            let n = input.read_to_string(&mut s).map_err(|e| e.to_string())? as u64;
            let scan = s.contains('{')
                && (name == "word/document.xml"
                    || name.starts_with("word/header")
                    || name.starts_with("word/footer")
                    || name.starts_with("ppt/slides/slide"));
            let p = plan(s, scan)?;
            if !p.edits.is_empty() {
                plans.insert(i, p);
            }
            n
        } else {
            io::copy(&mut input, &mut io::sink()).map_err(|e| e.to_string())?
        };
        if n > cap || n != size {
            return Err("invalid inflated ZIP size".into());
        }
        remaining -= n;
    }
    if !names.contains("[content_types].xml")
        || !names.contains("_rels/.rels")
        || (!names.contains("word/document.xml") && !names.contains("ppt/presentation.xml"))
    {
        return Err("expected DOCX or PPTX".into());
    }
    Ok(Source { archive, plans })
}
#[pymethods]
impl Source {
    #[new]
    fn open(py: Python<'_>, path: PathBuf, limit: u64) -> PyResult<Self> {
        if limit == 0 || limit > 1024 * 1024 * 1024 {
            return Err(bad("limit must be 1 byte to 1 GiB"));
        }
        py.detach(|| {
            let file = File::open(path)?;
            let len = file.metadata()?.len();
            if len > limit {
                return Err(bad("compressed size limit exceeded"));
            }
            let mut buf = Vec::with_capacity(len.min(8 << 20) as usize + 1);
            file.take(limit + 1).read_to_end(&mut buf)?;
            if buf.len() as u64 > limit {
                return Err(bad("compressed size limit exceeded"));
            }
            parse(buf, limit).map_err(bad)
        })
    }
    fn save(
        &self,
        py: Python<'_>,
        path: PathBuf,
        mut values: HashMap<String, String>,
        level: i64,
    ) -> PyResult<()> {
        py.detach(|| {
            let opts = options(level)?;
            if self.plans.is_empty() {
                let data = self.archive.clone().into_inner().into_inner();
                return atomic_file(&path, |f| Ok(f.write_all(data.as_ref())?));
            }
            for v in values.values_mut() {
                body::valid(v).map_err(bad)?;
                if let std::borrow::Cow::Owned(escaped) =
                    quick_xml::escape::partial_escape(v.as_str())
                {
                    *v = escaped
                }
            }
            let mut z = self.archive.clone();
            atomic(&path, |out| {
                for i in 0..z.len() {
                    let f = z.by_index_raw(i).map_err(bad)?;
                    if let Some(p) = self.plans.get(&i) {
                        out.start_file(f.name(), opts).map_err(bad)?;
                        let mut last = 0;
                        for e in &p.edits {
                            out.write_all(&p.xml.as_bytes()[last..e.span.start])?;
                            if let Some(k) = &e.key {
                                let value = values.get(k).ok_or_else(|| {
                                    pyo3::exceptions::PyKeyError::new_err(k.clone())
                                })?;
                                out.write_all(value.as_bytes())?;
                            }
                            last = e.span.end;
                        }
                        out.write_all(&p.xml.as_bytes()[last..])?;
                    } else {
                        out.raw_copy_file(f).map_err(bad)?;
                    }
                }
                Ok(())
            })
        })
    }
}
