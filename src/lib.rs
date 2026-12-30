#![forbid(unsafe_code)]
use pyo3::{exceptions::PyValueError, prelude::*};
use std::{
    collections::HashMap,
    fs::File,
    io::{self, BufWriter, Cursor, Read, Seek, Write},
    path::{Path, PathBuf},
};
use zip::{write::SimpleFileOptions, CompressionMethod, ZipArchive, ZipWriter};
mod body;
mod template;
use body::Body;
pub use template::parse;
fn bad(s: impl ToString) -> PyErr {
    PyValueError::new_err(s.to_string())
}
// ZIP backpatches local headers. Keep small packages in memory, then switch
// to the actual destination file so large documents need no second disk copy.
struct PackageBuffer<'a> {
    memory: Option<Cursor<Vec<u8>>>,
    file: BufWriter<&'a mut File>,
}
impl PackageBuffer<'_> {
    fn spill(&mut self) -> io::Result<()> {
        if let Some(data) = self.memory.take() {
            self.file.write_all(data.get_ref())?;
            if data.position() != data.get_ref().len() as u64 {
                self.file.seek(io::SeekFrom::Start(data.position()))?;
            }
        }
        Ok(())
    }
}
impl Write for PackageBuffer<'_> {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        if let Some(data) = &mut self.memory {
            if data.position().saturating_add(buf.len() as u64) <= 1024 * 1024 {
                return data.write(buf);
            }
            self.spill()?;
        }
        self.file.write(buf)
    }
    fn flush(&mut self) -> io::Result<()> {
        self.file.flush()
    }
}
impl Seek for PackageBuffer<'_> {
    fn seek(&mut self, pos: io::SeekFrom) -> io::Result<u64> {
        match &mut self.memory {
            Some(data) => data.seek(pos),
            None => self.file.seek(pos),
        }
    }
}
type Output<'a> = ZipWriter<PackageBuffer<'a>>;
fn options(level: i64) -> PyResult<SimpleFileOptions> {
    match level {
        0 => Ok(SimpleFileOptions::default().compression_method(CompressionMethod::Stored)),
        1..=9 => Ok(SimpleFileOptions::default()
            .compression_method(CompressionMethod::Deflated)
            .compression_level(Some(level))),
        _ => Err(bad("compression must be 0..9")),
    }
}
fn atomic(path: &Path, write: impl FnOnce(&mut Output) -> PyResult<()>) -> PyResult<()> {
    atomic_file(path, |file| {
        let mut out = ZipWriter::new(PackageBuffer {
            memory: Some(Cursor::new(Vec::with_capacity(40960))),
            file: BufWriter::new(file),
        });
        write(&mut out)?;
        let mut buffer = out.finish().map_err(bad)?;
        buffer.spill()?;
        buffer.flush()?;
        Ok(())
    })
}
fn atomic_file(path: &Path, write: impl FnOnce(&mut File) -> PyResult<()>) -> PyResult<()> {
    let dir = path
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    let mut tmp = tempfile::NamedTempFile::new_in(dir)?;
    write(tmp.as_file_mut())?;
    tmp.persist(path).map_err(|e| e.error)?;
    Ok(())
}
type Part = (String, String, Py<Body>, String);
#[pyfunction]
fn save(
    py: Python<'_>,
    path: PathBuf,
    ppt: bool,
    level: i64,
    xml: HashMap<String, String>,
    parts: Vec<Part>,
    media: HashMap<String, PathBuf>,
) -> PyResult<()> {
    let opts = options(level)?;
    let mut guards = Vec::new();
    for (_, _, b, _) in &parts {
        guards.push(b.try_borrow_mut(py)?);
    }
    let mut streams: Vec<_> = parts
        .iter()
        .zip(guards.iter_mut())
        .map(|((n, h, _, t), b)| (n, h, &mut **b, t))
        .collect();
    py.detach(move || {
        atomic(&path, |out| {
            let bytes: &[u8] = if ppt {
                include_bytes!("../python/fastoffice/default.pptx")
            } else {
                include_bytes!("../python/fastoffice/default.docx")
            };
            let mut base = ZipArchive::new(Cursor::new(bytes)).map_err(bad)?;
            for i in 0..base.len() {
                let f = base.by_index_raw(i).map_err(bad)?;
                if !xml.contains_key(f.name())
                    && !streams.iter().any(|(n, _, _, _)| n.as_str() == f.name())
                {
                    out.raw_copy_file(f).map_err(bad)?;
                }
            }
            for (name, s) in xml {
                body::valid(&s).map_err(bad)?;
                out.start_file(name, opts).map_err(bad)?;
                out.write_all(s.as_bytes())?;
            }
            for (n, h, b, t) in streams.drain(..) {
                out.start_file(n, opts).map_err(bad)?;
                out.write_all(h.as_bytes())?;
                b.emit(out)?;
                out.write_all(t.as_bytes())?;
            }
            for (n, p) in media {
                out.start_file(n, options(0)?).map_err(bad)?;
                io::copy(&mut File::open(p)?, out)?;
            }
            Ok(())
        })
    })
}
#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Body>()?;
    m.add_class::<body::Spool>()?;
    m.add_class::<template::Source>()?;
    m.add_function(wrap_pyfunction!(save, m)?)?;
    Ok(())
}
