//! `GET /health` for the container and the operator, without a web framework.

use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use serde_json::json;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::{TcpListener, TcpStream};

use crate::Result;

/// A hub that has not reported for this long is stuck.
const STALE: Duration = Duration::from_secs(30);

#[derive(Default)]
pub struct Status {
    pub connected: bool,
    pub partitions: usize,
    pub oldest_pending_seconds: f64,
    pub reported: Option<Instant>,
}

impl Status {
    pub fn healthy(&self) -> bool {
        self.connected && self.reported.is_some_and(|at| at.elapsed() < STALE)
    }
}

pub type Shared = Arc<Mutex<Status>>;

pub async fn serve(listener: TcpListener, status: Shared) {
    loop {
        let Ok((mut stream, _)) = listener.accept().await else { continue };
        let status = status.clone();
        tokio::spawn(async move {
            let mut request = [0u8; 512];
            let _ = stream.read(&mut request).await;
            let (line, body) = {
                let status = status.lock().unwrap_or_else(|poisoned| poisoned.into_inner());
                let line = if status.healthy() { "200 OK" } else { "503 Service Unavailable" };
                let body = json!({
                    "connected": status.connected,
                    "partitions": status.partitions,
                    "oldest_pending_seconds": status.oldest_pending_seconds,
                });
                (line, body.to_string())
            };
            let response = format!(
                "HTTP/1.1 {line}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                body.len()
            );
            let _ = stream.write_all(response.as_bytes()).await;
        });
    }
}

/// What the container's HEALTHCHECK runs: the image needs no curl.
pub async fn check(port: u16) -> Result<()> {
    let mut stream = TcpStream::connect(("127.0.0.1", port)).await?;
    stream.write_all(b"GET /health HTTP/1.1\r\nHost: localhost\r\n\r\n").await?;
    let mut response = String::new();
    stream.read_to_string(&mut response).await?;
    if response.starts_with("HTTP/1.1 200") {
        Ok(())
    } else {
        Err("the hub is not healthy".into())
    }
}
