//! Finding files and cutting their text into chunks.

use std::fs;
use std::io::Read;
use std::path::Path;

use crate::index::{Chunk, File};

const CHUNK_BYTES: usize = 1200;
const EXCLUDED: [&str; 8] =
    [".git", "node_modules", "target", "build", "dist", ".venv", "__pycache__", ".seek"];
const EXTENSIONS: [&str; 15] = [
    "txt", "md", "log", "json", "toml", "yaml", "yml", "py", "js", "ts", "rs", "cpp", "h", "blood",
    "rattle",
];

pub struct Scan {
    pub files: Vec<File>,
    pub chunks: Vec<Chunk>,
    pub skipped: usize,
}

pub fn scan(root: &Path, max_size: u64) -> Result<Scan, String> {
    let mut paths = Vec::new();
    walk(root, "", &mut paths).map_err(|e| format!("cannot read {}: {e}", root.display()))?;
    paths.sort_unstable();

    let mut scan = Scan { files: Vec::new(), chunks: Vec::new(), skipped: 0 };
    for path in paths {
        let file = scan.files.len() as u32;
        let before = scan.chunks.len();
        let size = match read_text(&root.join(&path), max_size) {
            Some((text, size)) => {
                chunk(&text, file, &mut scan.chunks);
                size
            }
            None => 0,
        };
        if scan.chunks.len() == before {
            scan.skipped += 1;
        } else {
            scan.files.push(File { path, size });
        }
    }
    Ok(scan)
}

fn walk(dir: &Path, prefix: &str, paths: &mut Vec<String>) -> std::io::Result<()> {
    for entry in fs::read_dir(dir)? {
        let entry = entry?;
        let Ok(name) = entry.file_name().into_string() else { continue };
        // file_type() does not follow symlinks or junctions, which are neither file nor directory.
        let kind = entry.file_type()?;
        if kind.is_dir() {
            if !EXCLUDED.contains(&name.as_str()) {
                // An unreadable subdirectory is ignored. Only the root must be readable.
                let _ = walk(&entry.path(), &format!("{prefix}{name}/"), paths);
            }
        } else if kind.is_file() && is_candidate(&name) {
            paths.push(format!("{prefix}{name}"));
        }
    }
    Ok(())
}

fn is_candidate(name: &str) -> bool {
    match name.rfind('.') {
        None | Some(0) => false,
        Some(dot) => {
            let extension = name[dot + 1..].to_ascii_lowercase();
            EXTENSIONS.contains(&extension.as_str())
        }
    }
}

/// The normalised text and the file's size, or `None` if the file has to be skipped.
fn read_text(path: &Path, max_size: u64) -> Option<(String, u64)> {
    let mut file = fs::File::open(path).ok()?;
    let size = file.metadata().ok()?.len();
    if size > max_size {
        return None;
    }
    let mut bytes = Vec::with_capacity(size as usize + 1);
    file.read_to_end(&mut bytes).ok()?;
    if bytes.contains(&0) {
        return None;
    }
    let text = String::from_utf8(bytes).ok()?;
    let text = text.strip_prefix('\u{feff}').unwrap_or(&text);
    Some((text.replace("\r\n", "\n"), size))
}

/// The longest prefix of at most `limit` bytes that ends on a character boundary.
pub fn prefix(text: &str, limit: usize) -> &str {
    if text.len() <= limit {
        return text;
    }
    let mut end = limit;
    while !text.is_char_boundary(end) {
        end -= 1;
    }
    &text[..end]
}

pub fn is_space(c: char) -> bool {
    matches!(c, ' ' | '\t' | '\n' | '\r' | '\x0b' | '\x0c')
}

fn chunk(text: &str, file: u32, chunks: &mut Vec<Chunk>) {
    let mut push = |piece: &str, line: u32| {
        let piece = piece.trim_matches(is_space);
        if !piece.is_empty() {
            chunks.push(Chunk { file, line, text: piece.to_string() });
        }
    };

    // The pending chunk is text[start..end], and it begins on line `first`.
    let (mut start, mut end, mut first) = (0, 0, 1);
    for (number, line) in (1..).zip(text.split_inclusive('\n')) {
        if end - start + line.len() > CHUNK_BYTES {
            push(&text[start..end], first);
            start = end;
        }
        if start == end {
            first = number;
        }
        end += line.len();
        if line.len() > CHUNK_BYTES {
            let mut rest = line;
            while !rest.is_empty() {
                let piece = prefix(rest, CHUNK_BYTES);
                push(piece, number);
                rest = &rest[piece.len()..];
            }
            start = end;
        }
    }
    push(&text[start..end], first);
}

#[cfg(test)]
mod tests {
    use super::*;

    fn chunks(text: &str) -> Vec<(u32, String)> {
        let mut out = Vec::new();
        chunk(text, 0, &mut out);
        out.into_iter().map(|c| (c.line, c.text)).collect()
    }

    #[test]
    fn packs_lines_and_numbers_them() {
        let line = format!("{}\n", "x".repeat(599));
        let got = chunks(&line.repeat(5));
        assert_eq!(got.iter().map(|c| c.0).collect::<Vec<_>>(), [1, 3, 5]);
    }

    #[test]
    fn cuts_long_lines_on_character_boundaries() {
        let got = chunks(&format!("a\n{}\nb\n", "é".repeat(700)));
        assert_eq!(got.iter().map(|c| (c.0, c.1.len())).collect::<Vec<_>>(),
            [(1, 1), (2, 1200), (2, 200), (3, 1)]);
        let odd = chunks(&format!("x{}", "é".repeat(700)));
        assert_eq!(odd[0].1.len(), 1199);
    }

    #[test]
    fn blank_text_has_no_chunks() {
        assert!(chunks(" \n\t\n").is_empty());
    }

    #[test]
    fn extensions() {
        assert!(is_candidate("a.MD") && is_candidate("a.b.rattle"));
        assert!(!is_candidate(".md") && !is_candidate("md") && !is_candidate("a.") && !is_candidate("a.exe"));
    }
}
