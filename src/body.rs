use super::*;
use pyo3::exceptions::PyReferenceError;
use quick_xml::{
    events::{BytesText, Event},
    Writer,
};
use std::{io::BufWriter, sync::Arc};

pub fn valid(s: &str) -> Result<(), String> {
    if s.chars().any(
        |c| matches!(c,'\u{0}'..='\u{8}'|'\u{b}'|'\u{c}'|'\u{e}'..='\u{1f}'|'\u{fffe}'|'\u{ffff}'),
    ) {
        Err("illegal XML character".into())
    } else {
        Ok(())
    }
}
pub fn esc(s: &str) -> PyResult<String> {
    valid(s).map_err(bad)?;
    Ok(quick_xml::escape::escape(s).into_owned())
}
fn text(w: &mut impl Write, s: &str) -> io::Result<()> {
    Writer::new(w).write_event(Event::Text(BytesText::new(s)))
}
fn word_text(w: &mut impl Write, value: &str) -> io::Result<()> {
    if !value
        .as_bytes()
        .iter()
        .any(|c| matches!(*c, b'\n' | b'\r' | b'\t'))
    {
        w.write_all(b"<w:t xml:space=\"preserve\">")?;
        text(w, value)?;
        return w.write_all(b"</w:t>");
    }
    for (i, line) in value.split('\n').enumerate() {
        if i > 0 {
            w.write_all(b"<w:br/>")?
        }
        for (j, part) in line
            .strip_suffix('\r')
            .unwrap_or(line)
            .split('\t')
            .enumerate()
        {
            if j > 0 {
                w.write_all(b"<w:tab/>")?
            }
            w.write_all(b"<w:t xml:space=\"preserve\">")?;
            text(w, part)?;
            w.write_all(b"</w:t>")?;
        }
    }
    Ok(())
}
struct Run {
    value: String,
    flags: u8,
}
enum Block {
    Xml(String),
    Shape(String, String),
    Grid {
        head: String,
        width: u32,
        height: u32,
        cols: usize,
        cells: Vec<String>,
    },
    Paragraph(Arc<str>, Vec<Run>),
}
fn draw_text(w: &mut impl Write, value: &str) -> io::Result<()> {
    if value.is_empty() {
        return w.write_all(b"<a:p/>");
    }
    for line in value.split('\n') {
        w.write_all(b"<a:p><a:r><a:t>")?;
        text(w, line)?;
        w.write_all(b"</a:t></a:r></a:p>")?;
    }
    Ok(())
}
impl Block {
    fn emit(&self, w: &mut impl Write) -> io::Result<()> {
        match self {
            Self::Xml(s) => w.write_all(s.as_bytes()),
            Self::Shape(head, value) => {
                w.write_all(head.as_bytes())?;
                draw_text(w, value)?;
                w.write_all(b"</p:txBody></p:sp>")
            }
            Self::Grid {
                head,
                width,
                height,
                cols,
                cells,
            } => {
                w.write_all(head.as_bytes())?;
                let rows = cells.len() / cols;
                for _ in 0..*cols {
                    write!(w, "<a:gridCol w=\"{}\"/>", *width as usize / cols)?;
                }
                w.write_all(b"</a:tblGrid>")?;
                for row in cells.chunks(*cols) {
                    write!(w, "<a:tr h=\"{}\">", *height as usize / rows)?;
                    for cell in row {
                        w.write_all(b"<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>")?;
                        draw_text(w, cell)?;
                        w.write_all(b"</a:txBody><a:tcPr/></a:tc>")?;
                    }
                    w.write_all(b"</a:tr>")?;
                }
                w.write_all(b"</a:tbl></a:graphicData></a:graphic></p:graphicFrame>")
            }
            Self::Paragraph(style, runs) => {
                w.write_all(b"<w:p>")?;
                if !style.is_empty() {
                    write!(w, "<w:pPr><w:pStyle w:val=\"{style}\"/></w:pPr>")?;
                }
                for r in runs {
                    w.write_all(b"<w:r>")?;
                    if r.flags != 0 {
                        w.write_all(b"<w:rPr>")?;
                        for (mask, tag) in
                            [(1, "<w:b/>"), (2, "<w:i/>"), (4, "<w:u w:val=\"single\"/>")]
                        {
                            if r.flags & mask != 0 {
                                w.write_all(tag.as_bytes())?
                            }
                        }
                        w.write_all(b"</w:rPr>")?;
                    }
                    word_text(w, &r.value)?;
                    w.write_all(b"</w:r>")?;
                }
                w.write_all(b"</w:p>")
            }
        }
    }
}
fn stale() -> PyErr {
    PyReferenceError::new_err("content already committed or invalid handle")
}
type SharedFile = Arc<std::sync::Mutex<tempfile::SpooledTempFile>>;
#[pyclass]
pub struct Spool(SharedFile);
#[pymethods]
impl Spool {
    #[new]
    fn new() -> PyResult<Self> {
        Ok(Self(Arc::new(std::sync::Mutex::new(
            tempfile::spooled_tempfile(512 * 1024),
        ))))
    }
}
#[pyclass]
pub struct Body {
    frozen: Option<(SharedFile, u64, u64)>,
    blocks: Vec<Block>,
    base: usize,
    file: Option<BufWriter<File>>,
    styles: HashMap<String, Arc<str>>,
}
impl Body {
    fn style(&mut self, s: &str) -> PyResult<Arc<str>> {
        if let Some(a) = self.styles.get(s) {
            return Ok(a.clone());
        }
        let a: Arc<str> = esc(s)?.into();
        self.styles.insert(s.into(), a.clone());
        Ok(a)
    }
    fn push(&mut self, b: Block) -> usize {
        let i = self.base + self.blocks.len();
        self.blocks.push(b);
        i
    }
    fn block(&mut self, i: usize) -> PyResult<&mut Block> {
        self.blocks
            .get_mut(i.checked_sub(self.base).ok_or_else(stale)?)
            .ok_or_else(stale)
    }
    fn runs(&mut self, i: usize) -> PyResult<&mut Vec<Run>> {
        match self.block(i)? {
            Block::Paragraph(_, r) => Ok(r),
            _ => Err(stale()),
        }
    }
    pub fn emit(&mut self, w: &mut impl Write) -> io::Result<()> {
        if let Some((spool, offset, len)) = &self.frozen {
            let mut f = spool
                .lock()
                .map_err(|_| io::Error::other("slide spool unavailable"))?;
            f.seek(io::SeekFrom::Start(*offset))?;
            io::copy(&mut (&mut *f).take(*len), w)?;
        }
        if let Some(f) = &mut self.file {
            f.flush()?;
            let f = f.get_mut();
            f.rewind()?;
            let result = io::copy(f, w);
            f.seek(io::SeekFrom::End(0))?;
            result?;
        }
        for b in &self.blocks {
            b.emit(w)?
        }
        Ok(())
    }
    fn batch(&mut self, data: &mut Vec<String>, style: &Arc<str>) -> PyResult<()> {
        for value in data.drain(..) {
            valid(&value).map_err(bad)?;
            if let Some(w) = &mut self.file {
                w.write_all(b"<w:p>")?;
                if !style.is_empty() {
                    write!(w, "<w:pPr><w:pStyle w:val=\"{style}\"/></w:pPr>")?;
                }
                w.write_all(b"<w:r>")?;
                word_text(w, &value)?;
                w.write_all(b"</w:r></w:p>")?
            } else {
                self.push(Block::Paragraph(
                    style.clone(),
                    vec![Run { value, flags: 0 }],
                ));
            }
        }
        Ok(())
    }
}
#[pymethods]
impl Body {
    #[new]
    fn new(stream: bool) -> PyResult<Self> {
        Ok(Self {
            frozen: None,
            blocks: vec![],
            base: 0,
            file: if stream {
                Some(BufWriter::with_capacity(65536, tempfile::tempfile()?))
            } else {
                None
            },
            styles: HashMap::new(),
        })
    }
    fn freeze(&mut self, py: Python<'_>, spool: &Spool) -> PyResult<()> {
        if self.frozen.is_some() {
            return Err(stale());
        }
        py.detach(|| {
            let mut f = spool.0.lock().map_err(|_| bad("slide spool unavailable"))?;
            let start = f.seek(io::SeekFrom::End(0))?;
            let mut buf = BufWriter::new(&mut *f);
            self.emit(&mut buf)?;
            buf.flush()?;
            drop(buf);
            self.frozen = Some((spool.0.clone(), start, f.stream_position()? - start));
            self.base += self.blocks.len();
            self.blocks = Vec::new();
            Ok(())
        })
    }
    fn commit(&mut self) -> PyResult<()> {
        if let Some(w) = &mut self.file {
            for b in &self.blocks {
                b.emit(w)?
            }
            self.base += self.blocks.len();
            self.blocks.clear();
        }
        Ok(())
    }
    fn xml(&mut self, s: String) -> PyResult<usize> {
        if self.frozen.is_some() {
            return Err(stale());
        }
        valid(&s).map_err(bad)?;
        Ok(self.push(Block::Xml(s)))
    }
    fn shape(&mut self, head: String) -> PyResult<usize> {
        if self.frozen.is_some() {
            return Err(stale());
        }
        valid(&head).map_err(bad)?;
        Ok(self.push(Block::Shape(head, String::new())))
    }
    fn shape_get(&mut self, i: usize) -> PyResult<String> {
        match self.block(i)? {
            Block::Shape(_, s) => Ok(s.clone()),
            _ => Err(stale()),
        }
    }
    fn shape_set(&mut self, i: usize, value: String) -> PyResult<()> {
        valid(&value).map_err(bad)?;
        match self.block(i)? {
            Block::Shape(_, s) => {
                *s = value;
                Ok(())
            }
            _ => Err(stale()),
        }
    }
    fn grid(
        &mut self,
        head: String,
        width: u32,
        height: u32,
        rows: &Bound<'_, PyAny>,
    ) -> PyResult<()> {
        if self.frozen.is_some() {
            return Err(stale());
        }
        let mut cells = Vec::new();
        let mut cols = 0;
        for row in rows.try_iter()? {
            let n = cells.len();
            for v in row?.try_iter()? {
                let val = v?.str()?.to_string();
                valid(&val).map_err(bad)?;
                cells.push(val)
            }
            let count = cells.len() - n;
            if count == 0 || cols != 0 && count != cols {
                return Err(bad("expected nonempty rectangular table"));
            }
            cols = count;
        }
        if cols == 0 {
            return Err(bad("empty table"));
        }
        self.push(Block::Grid {
            head,
            width,
            height,
            cols,
            cells,
        });
        Ok(())
    }
    fn paragraph(&mut self, s: String, style: &str) -> PyResult<usize> {
        valid(&s).map_err(bad)?;
        self.commit()?;
        let st = self.style(style)?;
        Ok(self.push(Block::Paragraph(
            st,
            if s.is_empty() {
                vec![]
            } else {
                vec![Run { value: s, flags: 0 }]
            },
        )))
    }
    fn run(&mut self, i: usize, value: String) -> PyResult<usize> {
        valid(&value).map_err(bad)?;
        let r = self.runs(i)?;
        r.push(Run { value, flags: 0 });
        Ok(r.len() - 1)
    }
    #[pyo3(signature=(i,j,mask,value=None))]
    fn flag(&mut self, i: usize, j: usize, mask: u8, value: Option<bool>) -> PyResult<bool> {
        let r = self.runs(i)?.get_mut(j).ok_or_else(stale)?;
        if let Some(v) = value {
            if v {
                r.flags |= mask
            } else {
                r.flags &= !mask
            }
        }
        Ok(r.flags & mask != 0)
    }
    fn paragraphs(
        &mut self,
        py: Python<'_>,
        items: &Bound<'_, PyAny>,
        style: &str,
    ) -> PyResult<()> {
        self.commit()?;
        let st = self.style(style)?;
        let mut chunk = Vec::new();
        let mut bytes = 0;
        for x in items.try_iter()? {
            let value = x?.extract::<String>()?;
            bytes += value.len();
            chunk.push(value);
            if chunk.len() == 512 || bytes >= 262144 {
                py.detach(|| self.batch(&mut chunk, &st))?;
                bytes = 0;
            }
        }
        if !chunk.is_empty() {
            py.detach(|| self.batch(&mut chunk, &st))?;
        }
        Ok(())
    }
    fn table(&mut self, py: Python<'_>, rows: &Bound<'_, PyAny>, style: &str) -> PyResult<()> {
        self.commit()?;
        let style = esc(style)?;
        if let Some(file) = &mut self.file {
            // Checkpoint the existing spool. Roll back on a bad row or iterator error.
            file.flush()?;
            let stage = file.get_mut();
            let start = stage.stream_position()?;
            if let Err(error) = write_table(py, rows, &style, stage) {
                stage.set_len(start)?;
                stage.seek(io::SeekFrom::Start(start))?;
                return Err(error);
            }
        } else {
            let mut bytes = Vec::new();
            write_table(py, rows, &style, &mut bytes)?;
            self.push(Block::Xml(String::from_utf8(bytes).map_err(bad)?));
        }
        Ok(())
    }
}
fn write_table(
    py: Python<'_>,
    rows: &Bound<'_, PyAny>,
    style: &str,
    stage: &mut (impl Write + Send),
) -> PyResult<()> {
    let mut cols = 0;
    let mut buf = Vec::<u8>::with_capacity(65536);

    for row in rows.try_iter()? {
        let mut n = 0;
        for v in row?.try_iter()? {
            n += 1;
            if n > 63 {
                return Err(bad("Word supports at most 63 columns"));
            }
            let val = v?.str()?;
            let val = val.to_cow()?;
            valid(&val).map_err(bad)?;
            if n == 1 {
                buf.write_all(b"<w:tr>")?
            }
            buf.write_all(b"<w:tc><w:p><w:r>")?;
            word_text(&mut buf, &val)?;
            buf.write_all(b"</w:r></w:p></w:tc>")?;
        }
        if n == 0 || (cols != 0 && n != cols) {
            return Err(bad("expected nonempty, rectangular rows"));
        }
        if cols == 0 {
            cols = n;
            let mut header = Vec::with_capacity(192 + cols * 24);
            write!(header,"<w:tbl><w:tblPr><w:tblStyle w:val=\"{style}\"/><w:tblW w:w=\"0\" w:type=\"auto\"/></w:tblPr><w:tblGrid>")?;
            for _ in 0..cols {
                write!(header, "<w:gridCol w:w=\"{}\"/>", 8640 / cols)?;
            }
            header.extend_from_slice(b"</w:tblGrid>");
            stage.write_all(&header)?;
        }
        buf.write_all(b"</w:tr>")?;
        if buf.len() > 65536 {
            py.detach(|| stage.write_all(&buf))?;
            buf.clear()
        }
    }
    if cols == 0 {
        return Err(bad("empty table"));
    }
    buf.extend_from_slice(b"</w:tbl>");
    py.detach(|| stage.write_all(&buf))?;
    Ok(())
}
