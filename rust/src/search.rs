//! Scoring and ranking.

use crate::index::Index;
use crate::scan::{is_space, prefix};

const EXCERPT_BYTES: usize = 200;

pub struct Hit {
    pub chunk: usize,
    pub score: f32,
}

/// Dot product in 8 lanes, so that it can be vectorised without changing the result.
fn dot(a: &[f32], b: &[f32]) -> f32 {
    let mut lanes = [0f32; 8];
    let (a_blocks, b_blocks) = (a.chunks_exact(8), b.chunks_exact(8));
    let tail = a_blocks.remainder().iter().zip(b_blocks.remainder());
    for (x, y) in a_blocks.zip(b_blocks) {
        for i in 0..8 {
            lanes[i] += x[i] * y[i];
        }
    }
    for (lane, (x, y)) in lanes.iter_mut().zip(tail) {
        *lane += x * y;
    }
    lanes.iter().fold(0.0, |sum, lane| sum + lane)
}

/// The cosine similarity of every chunk to the query.
pub fn similarity(index: &Index, query: &[f32]) -> Vec<f32> {
    let query_norm = dot(query, query).sqrt();
    (0..index.chunks.len())
        .map(|i| {
            let vector = index.vector(i);
            let norms = query_norm * dot(vector, vector).sqrt();
            if norms == 0.0 { 0.0 } else { dot(query, vector) / norms }
        })
        .collect()
}

/// The best chunk of each file, best file first.
pub fn rank(index: &Index, scores: &[f32], top_k: usize) -> Vec<Hit> {
    let mut best: Vec<Option<Hit>> = index.files.iter().map(|_| None).collect();
    for (chunk, &score) in scores.iter().enumerate() {
        let slot = &mut best[index.chunks[chunk].file as usize];
        if slot.as_ref().is_none_or(|hit| score > hit.score) {
            *slot = Some(Hit { chunk, score });
        }
    }
    let mut hits: Vec<Hit> = best.into_iter().flatten().collect();
    let path = |hit: &Hit| &index.files[index.chunks[hit.chunk].file as usize].path;
    hits.sort_unstable_by(|a, b| b.score.total_cmp(&a.score).then_with(|| path(a).cmp(path(b))));
    hits.truncate(top_k);
    hits
}

pub fn excerpt(text: &str) -> String {
    let mut out = String::new();
    let mut in_space = false;
    for c in text.chars() {
        if !is_space(c) {
            out.push(c);
        } else if !in_space {
            out.push(' ');
        }
        in_space = is_space(c);
        if out.len() > EXCERPT_BYTES {
            break;
        }
    }
    prefix(&out, EXCERPT_BYTES).to_string()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dot_handles_a_tail() {
        let a: Vec<f32> = (1..=11).map(|x| x as f32).collect();
        assert_eq!(dot(&a, &a), 506.0);
    }

    #[test]
    fn excerpt_collapses_space_and_keeps_characters_whole() {
        assert_eq!(excerpt("a \n\t b"), "a b");
        assert_eq!(excerpt(&format!("x{}", "é".repeat(200))).len(), 199);
    }
}
