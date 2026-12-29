//! Client for the shared embedding service.

use std::io::{Read, Write};
use std::net::TcpStream;

use crate::json::{self, Value};

pub struct Input<'a> {
    pub id: String,
    /// `None` for a query, or the title of a document.
    pub title: Option<&'a str>,
    pub text: &'a str,
}

pub struct Response {
    pub model: String,
    pub dimensions: usize,
    pub service_ms: f64,
    /// One vector after another.
    pub vectors: Vec<f32>,
}

pub fn embed(inputs: &[Input]) -> Result<Response, String> {
    let mut body = String::from("{\"inputs\":[");
    for (i, input) in inputs.iter().enumerate() {
        if i > 0 {
            body.push(',');
        }
        body.push_str("{\"id\":");
        json::write_string(&mut body, &input.id);
        match input.title {
            Some(title) => {
                body.push_str(",\"type\":\"document\",\"title\":");
                json::write_string(&mut body, title);
            }
            None => body.push_str(",\"type\":\"query\""),
        }
        body.push_str(",\"text\":");
        json::write_string(&mut body, input.text);
        body.push('}');
    }
    body.push_str("]}");
    let value = json::parse(&request("POST", "/v1/embeddings", &body)?)?;
    decode(inputs, &value).ok_or_else(|| "unexpected response from the embedding service".into())
}

pub fn healthy() -> bool {
    request("GET", "/health", "").is_ok()
}

fn decode(inputs: &[Input], value: &Value) -> Option<Response> {
    let model = value.get("model")?.string()?.to_string();
    let dimensions = value.get("dimensions")?.number()? as usize;
    let service_ms = value.get("processing_ms")?.number()?;
    let data = value.get("data")?.array()?;
    if data.len() != inputs.len() || dimensions == 0 {
        return None;
    }
    let mut vectors = Vec::with_capacity(data.len() * dimensions);
    for (input, item) in inputs.iter().zip(data) {
        let vector = item.get("embedding")?.array()?;
        if item.get("id")?.string()? != input.id || vector.len() != dimensions {
            return None;
        }
        for number in vector {
            vectors.push(number.number()? as f32);
        }
    }
    Some(Response { model, dimensions, service_ms, vectors })
}

fn request(method: &str, path: &str, body: &str) -> Result<String, String> {
    let url = std::env::var("AI_SERVICE_URL").unwrap_or_else(|_| "http://127.0.0.1:8787".into());
    let host = url
        .strip_prefix("http://")
        .map(|rest| rest.trim_end_matches('/'))
        .filter(|host| !host.is_empty() && !host.contains('/'))
        .ok_or("AI_SERVICE_URL must look like http://host:port")?;
    let address = if host.contains(':') { host.to_string() } else { format!("{host}:80") };

    let mut response = Vec::new();
    TcpStream::connect(&address)
        .and_then(|mut stream| {
            let head = format!(
                "{method} {path} HTTP/1.1\r\nHost: {host}\r\nContent-Type: application/json\r\n\
                 Content-Length: {}\r\nConnection: close\r\n\r\n",
                body.len()
            );
            stream.write_all(&[head.as_bytes(), body.as_bytes()].concat())?;
            stream.read_to_end(&mut response)
        })
        .map_err(|e| format!("cannot reach the embedding service at {url}: {e}"))?;

    let response = String::from_utf8(response).map_err(|_| "service response is not UTF-8")?;
    let (head, body) = response.split_once("\r\n\r\n").ok_or("malformed service response")?;
    let mut lines = head.split("\r\n");
    let status = lines.next().and_then(|line| line.split(' ').nth(1)).unwrap_or("");
    if status != "200" {
        return Err(format!("embedding service returned status {status}"));
    }
    let length = lines
        .filter_map(|line| line.split_once(':'))
        .find(|(name, _)| name.eq_ignore_ascii_case("content-length"))
        .and_then(|(_, value)| value.trim().parse().ok());
    if length != Some(body.len()) {
        return Err("incomplete service response".into());
    }
    Ok(body.to_string())
}
