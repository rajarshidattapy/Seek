mod embed;
mod index;
mod json;
mod scan;
mod search;

use std::path::Path;
use std::process::ExitCode;
use std::time::Instant;

use embed::Input;
use index::Index;
use json::quote;

const NAME: &str = "rust";
const BATCH: usize = 32;
const USAGE: &str = "usage:
  seek index --root <dir> [--index <file>] [--max-file-size <bytes>] [--json]
  seek search --query <text> [--top-k <n>] [--index <file>] [--json]
  seek status [--index <file>] [--json]
  seek benchmark [--iterations <n>] [--top-k <n>] [--index <file>] [--json]";

struct Options {
    root: Option<String>,
    query: Option<String>,
    index: String,
    max_file_size: u64,
    top_k: usize,
    iterations: usize,
    json: bool,
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args_os().skip(1).map(|a| a.to_string_lossy().into_owned()).collect();
    let (command, options) = match parse_args(&args) {
        Ok(parsed) => parsed,
        Err(message) => {
            eprintln!("seek: {message}\n{USAGE}");
            return ExitCode::from(2);
        }
    };
    let result = match command {
        "index" => run_index(&options),
        "search" => run_search(&options),
        "status" => run_status(&options),
        _ => run_benchmark(&options),
    };
    if let Err(message) = result {
        eprintln!("seek: {message}");
        return ExitCode::FAILURE;
    }
    ExitCode::SUCCESS
}

fn parse_args(args: &[String]) -> Result<(&str, Options), String> {
    let command = args.first().ok_or("missing command")?.as_str();
    let allowed: &[&str] = match command {
        "index" => &["--root", "--index", "--max-file-size"],
        "search" => &["--query", "--top-k", "--index"],
        "status" => &["--index"],
        "benchmark" => &["--iterations", "--top-k", "--index"],
        _ => return Err(format!("unknown command {command}")),
    };
    let mut options = Options {
        root: None,
        query: None,
        index: format!(".seek/{NAME}.idx"),
        max_file_size: 1_048_576,
        top_k: 10,
        iterations: 200,
        json: false,
    };
    let mut rest = args[1..].iter();
    while let Some(flag) = rest.next() {
        if flag == "--json" {
            options.json = true;
            continue;
        }
        if !allowed.contains(&flag.as_str()) {
            return Err(format!("unknown option {flag}"));
        }
        let value = rest.next().ok_or_else(|| format!("{flag} needs a value"))?;
        match flag.as_str() {
            "--root" => options.root = Some(value.clone()),
            "--query" => options.query = Some(value.clone()),
            "--index" => options.index = value.clone(),
            "--max-file-size" => options.max_file_size = number(flag, value, 0)?,
            "--top-k" => options.top_k = number(flag, value, 1)? as usize,
            _ => options.iterations = number(flag, value, 1)? as usize,
        }
    }
    if command == "index" && options.root.is_none() {
        return Err("index needs --root".into());
    }
    if command == "search" && options.query.as_ref().is_none_or(|q| q.trim_matches(scan::is_space).is_empty()) {
        return Err("search needs a non-empty --query".into());
    }
    Ok((command, options))
}

fn number(flag: &str, value: &str, least: u64) -> Result<u64, String> {
    let digits = !value.is_empty() && value.bytes().all(|b| b.is_ascii_digit());
    match value.parse() {
        Ok(n) if digits && n >= least => Ok(n),
        _ => Err(format!("{flag} needs a whole number of at least {least}")),
    }
}

fn ms(start: Instant) -> f64 {
    start.elapsed().as_secs_f64() * 1000.0
}

fn run_index(options: &Options) -> Result<(), String> {
    let total = Instant::now();
    let root = Path::new(options.root.as_deref().unwrap_or_default());
    let scan = scan::scan(root, options.max_file_size)?;
    let scan_ms = ms(total);

    let start = Instant::now();
    let mut service_ms = 0.0;
    let mut index = Index { files: scan.files, chunks: scan.chunks, ..Index::default() };
    for (batch, chunks) in index.chunks.chunks(BATCH).enumerate() {
        let inputs: Vec<Input> = chunks
            .iter()
            .enumerate()
            .map(|(i, chunk)| Input {
                id: (batch * BATCH + i).to_string(),
                title: Some(&index.files[chunk.file as usize].path),
                text: &chunk.text,
            })
            .collect();
        let response = embed::embed(&inputs)?;
        if batch == 0 {
            index.model = response.model;
            index.dimensions = response.dimensions;
        } else if response.model != index.model || response.dimensions != index.dimensions {
            return Err("the embedding model changed while indexing".into());
        }
        index.vectors.extend(response.vectors);
        service_ms += response.service_ms;
    }
    let embed_ms = ms(start);

    let start = Instant::now();
    index.save(Path::new(&options.index))?;
    let write_ms = ms(start);
    let total_ms = ms(total);

    let (files, chunks, skipped) = (index.files.len(), index.chunks.len(), scan.skipped);
    if options.json {
        println!(
            "{{\"implementation\":\"{NAME}\",\"index\":{},\"model\":{},\"dimensions\":{},\
             \"files_indexed\":{files},\"files_skipped\":{skipped},\"chunks\":{chunks},\"timing_ms\":\
             {{\"scan\":{scan_ms:.6},\"embed\":{embed_ms:.6},\"service\":{service_ms:.6},\
             \"write\":{write_ms:.6},\"total\":{total_ms:.6}}}}}",
            quote(&options.index), quote(&index.model), index.dimensions,
        );
    } else {
        println!("Indexed {files} files ({chunks} chunks, {skipped} skipped) in {total_ms:.0} ms");
        println!("Index: {}", options.index);
    }
    Ok(())
}

fn run_search(options: &Options) -> Result<(), String> {
    let total = Instant::now();
    let query = options.query.as_deref().unwrap_or_default();
    let index = Index::load(Path::new(&options.index))?;
    let load_ms = ms(total);

    let (mut embed_ms, mut service_ms, mut similarity_ms, mut ranking_ms) = (0.0, 0.0, 0.0, 0.0);
    let mut hits = Vec::new();
    if !index.chunks.is_empty() {
        let start = Instant::now();
        let response = embed::embed(&[Input { id: "q".into(), title: None, text: query }])?;
        embed_ms = ms(start);
        service_ms = response.service_ms;
        if response.model != index.model || response.dimensions != index.dimensions {
            return Err("the index was built with a different model".into());
        }
        let start = Instant::now();
        let scores = search::similarity(&index, &response.vectors);
        similarity_ms = ms(start);
        let start = Instant::now();
        hits = search::rank(&index, &scores, options.top_k);
        ranking_ms = ms(start);
    }
    let total_ms = ms(total);

    let results = hits.iter().enumerate().map(|(i, hit)| {
        let chunk = &index.chunks[hit.chunk];
        let path = &index.files[chunk.file as usize].path;
        let name = path.rsplit('/').next().unwrap_or(path);
        (i + 1, path, name, hit.score, chunk.line, search::excerpt(&chunk.text))
    });
    if options.json {
        let results: Vec<String> = results
            .map(|(rank, path, name, score, line, excerpt)| {
                format!(
                    "{{\"rank\":{rank},\"path\":{},\"name\":{},\"score\":{score:.6},\"line\":{line},\"excerpt\":{}}}",
                    quote(path), quote(name), quote(&excerpt)
                )
            })
            .collect();
        println!(
            "{{\"implementation\":\"{NAME}\",\"query\":{},\"results\":[{}],\"timing_ms\":\
             {{\"load\":{load_ms:.6},\"embed\":{embed_ms:.6},\"service\":{service_ms:.6},\
             \"similarity\":{similarity_ms:.6},\"ranking\":{ranking_ms:.6},\"total\":{total_ms:.6}}}}}",
            quote(query), results.join(","),
        );
    } else {
        for (rank, path, _, score, line, excerpt) in results {
            println!("{rank}. {path}:{line}  ({score:.4})\n   {excerpt}");
        }
        if hits.is_empty() {
            println!("No results");
        }
    }
    Ok(())
}

fn run_status(options: &Options) -> Result<(), String> {
    let path = Path::new(&options.index);
    let exists = path.exists();
    let index = if exists { Index::load(path)? } else { Index::default() };
    let bytes = path.metadata().map_or(0, |m| m.len());
    let service = embed::healthy();
    let (files, chunks) = (index.files.len(), index.chunks.len());
    if options.json {
        println!(
            "{{\"implementation\":\"{NAME}\",\"index\":{},\"index_exists\":{exists},\"index_bytes\":{bytes},\
             \"model\":{},\"dimensions\":{},\"files\":{files},\"chunks\":{chunks},\"service_ok\":{service}}}",
            quote(&options.index), quote(&index.model), index.dimensions,
        );
    } else {
        if exists {
            println!("Index: {} ({files} files, {chunks} chunks, {bytes} bytes)", options.index);
            println!("Model: {} ({} dimensions)", index.model, index.dimensions);
        } else {
            println!("Index: {} (not created yet)", options.index);
        }
        println!("Embedding service: {}", if service { "ok" } else { "unavailable" });
    }
    Ok(())
}

fn run_benchmark(options: &Options) -> Result<(), String> {
    let start = Instant::now();
    let index = Index::load(Path::new(&options.index))?;
    let load_ms = ms(start);
    let (files, chunks, iterations) = (index.files.len(), index.chunks.len(), options.iterations);
    if chunks == 0 {
        return Err("the index is empty".into());
    }

    let (mut similarity, mut ranking) = (Vec::new(), Vec::new());
    let mut checksum = 0f64;
    for i in 0..iterations {
        let start = Instant::now();
        let scores = search::similarity(&index, index.vector(i % chunks));
        similarity.push(ms(start));
        let start = Instant::now();
        let hits = search::rank(&index, &scores, options.top_k);
        ranking.push(ms(start));
        checksum += hits[0].score as f64;
    }
    similarity.sort_by(f64::total_cmp);
    ranking.sort_by(f64::total_cmp);
    let (s50, s95) = (percentile(&similarity, 50), percentile(&similarity, 95));
    let (r50, r95) = (percentile(&ranking, 50), percentile(&ranking, 95));

    if options.json {
        println!(
            "{{\"implementation\":\"{NAME}\",\"iterations\":{iterations},\"files\":{files},\"chunks\":{chunks},\
             \"dimensions\":{},\"load_ms\":{load_ms:.6},\"similarity_ms\":{{\"p50\":{s50:.6},\"p95\":{s95:.6}}},\
             \"ranking_ms\":{{\"p50\":{r50:.6},\"p95\":{r95:.6}}},\"checksum\":{checksum:.6}}}",
            index.dimensions,
        );
    } else {
        println!("{iterations} searches over {chunks} chunks in {files} files");
        println!("Load:       {load_ms:.3} ms");
        println!("Similarity: {s50:.3} ms p50, {s95:.3} ms p95");
        println!("Ranking:    {r50:.3} ms p50, {r95:.3} ms p95");
    }
    Ok(())
}

/// Nearest-rank percentile of sorted, non-empty values.
fn percentile(sorted: &[f64], percent: usize) -> f64 {
    sorted[(sorted.len() * percent).div_ceil(100) - 1]
}
