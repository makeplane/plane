use std::env;

use ai_hub::Result;
use ai_hub::worker::{self, Settings};
use tokio::signal::unix::{SignalKind, signal};

fn var(name: &str) -> Option<String> {
    env::var(name).ok().filter(|value| !value.is_empty())
}

fn main() -> Result<()> {
    let settings = Settings {
        hub_url: var("HUB_URL").ok_or("HUB_URL is required")?,
        join_token: var("JOIN_TOKEN").or_else(|| var("AI_WORKER_SHARED_SECRET")),
        credential_file: var("WORKER_CREDENTIAL_FILE").unwrap_or_else(|| "/data/credential".into()).into(),
    };
    let runtime = tokio::runtime::Builder::new_current_thread().enable_all().build()?;
    runtime.block_on(async {
        let mut stop = signal(SignalKind::terminate())?;
        tokio::select! {
            _ = worker::run(settings) => {}
            _ = stop.recv() => {}
            _ = tokio::signal::ctrl_c() => {}
        }
        Ok(())
    })
}
