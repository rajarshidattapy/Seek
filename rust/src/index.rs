//! The index and its file format.

use std::fs;
use std::path::Path;

const MAGIC: &[u8; 8] = b"SEEKIDX1";

pub struct File {
    pub path: String,
    pub size: u64,
}

pub struct Chunk {
    pub file: u32,
    pub line: u32,
    pub text: String,
}

#[derive(Default)]
pub struct Index {
    pub dimensions: usize,
    pub model: String,
    pub files: Vec<File>,
    pub chunks: Vec<Chunk>,
    pub vectors: Vec<f32>,
}

impl Index {
    pub fn vector(&self, chunk: usize) -> &[f32] {
        &self.vectors[chunk * self.dimensions..][..self.dimensions]
    }

    pub fn save(&self, path: &Path) -> Result<(), String> {
        let mut out = MAGIC.to_vec();
        put_u32(&mut out, self.dimensions as u32);
        put_str(&mut out, &self.model);
        put_u32(&mut out, self.files.len() as u32);
        for file in &self.files {
            put_str(&mut out, &file.path);
            out.extend_from_slice(&file.size.to_le_bytes());
        }
        put_u32(&mut out, self.chunks.len() as u32);
        for chunk in &self.chunks {
            put_u32(&mut out, chunk.file);
            put_u32(&mut out, chunk.line);
            put_str(&mut out, &chunk.text);
        }
        out.reserve(self.vectors.len() * 4);
        for value in &self.vectors {
            out.extend_from_slice(&value.to_le_bytes());
        }
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent).map_err(|e| format!("cannot create {}: {e}", parent.display()))?;
        }
        fs::write(path, out).map_err(|e| format!("cannot write {}: {e}", path.display()))
    }

    pub fn load(path: &Path) -> Result<Index, String> {
        let bytes = fs::read(path).map_err(|e| format!("cannot read index {}: {e}", path.display()))?;
        decode(&bytes).ok_or_else(|| format!("{} is not a valid index", path.display()))
    }
}

fn put_u32(out: &mut Vec<u8>, value: u32) {
    out.extend_from_slice(&value.to_le_bytes());
}

fn put_str(out: &mut Vec<u8>, text: &str) {
    put_u32(out, text.len() as u32);
    out.extend_from_slice(text.as_bytes());
}

fn decode(bytes: &[u8]) -> Option<Index> {
    let mut rest = bytes.strip_prefix(MAGIC)?;
    let input = &mut rest;
    let mut index = Index { dimensions: take_u32(input)? as usize, ..Index::default() };
    index.model = take_str(input)?;
    for _ in 0..take_u32(input)? {
        let path = take_str(input)?;
        let size = u64::from_le_bytes(take(input, 8)?.try_into().ok()?);
        index.files.push(File { path, size });
    }
    for _ in 0..take_u32(input)? {
        let chunk = Chunk { file: take_u32(input)?, line: take_u32(input)?, text: take_str(input)? };
        if chunk.file as usize >= index.files.len() {
            return None;
        }
        index.chunks.push(chunk);
    }
    let size = index.chunks.len().checked_mul(index.dimensions)?.checked_mul(4)?;
    let values = take(input, size)?;
    index.vectors = values.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
    input.is_empty().then_some(index)
}

fn take<'a>(input: &mut &'a [u8], count: usize) -> Option<&'a [u8]> {
    let (head, tail) = input.split_at_checked(count)?;
    *input = tail;
    Some(head)
}

fn take_u32(input: &mut &[u8]) -> Option<u32> {
    Some(u32::from_le_bytes(take(input, 4)?.try_into().ok()?))
}

fn take_str(input: &mut &[u8]) -> Option<String> {
    let length = take_u32(input)? as usize;
    String::from_utf8(take(input, length)?.to_vec()).ok()
}
