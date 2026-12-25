use std::time::{Duration, Instant};

use ai_hub::config::Config;
use ai_hub::{Result, gateway};
use ai_hub::health::{self, Shared};
use ai_hub::relay::{BATCH, Hub};
use tokio::net::TcpListener;
use tokio::signal::unix::{SignalKind, signal};

const IDLE: Duration = Duration::from_millis(200);
const HOUSEKEEPING: Duration = Duration::from_secs(2);
const MAX_BACKOFF: Duration = Duration::from_secs(10);

fn main() -> Result<()> {
    let runtime = tokio::runtime::Builder::new_current_thread().enable_all().build()?;
    runtime.block_on(async {
        let config = Config::from_env()?;
        if std::env::args().nth(1).as_deref() == Some("healthcheck") {
            return health::check(config.health_port).await;
        }

        let status = Shared::default();
        let listener = TcpListener::bind(("0.0.0.0", config.health_port)).await?;
        tokio::spawn(health::serve(listener, status.clone()));
        let mut stop = signal(SignalKind::terminate())?;
        let workers = TcpListener::bind(("0.0.0.0", config.grpc_port)).await?;
        // its own connection, so a broken queue does not stop the workers
        let gateway = gateway::serve(workers, config.database.clone(), config.worker_shared_secret.clone());

        // stopping drops the connections, which frees this hub's partitions for the others
        tokio::select! {
            _ = run(&config, &status) => {}
            served = gateway => served?,
            _ = stop.recv() => {}
            _ = tokio::signal::ctrl_c() => {}
        }
        Ok(())
    })
}

/// Relay for ever, reconnecting with a growing pause.
async fn run(config: &Config, status: &Shared) {
    let mut backoff = IDLE;
    loop {
        let error = match Hub::connect(config).await {
            Ok(hub) => {
                eprintln!("connected");
                relay(hub, status, &mut backoff).await
            }
            Err(error) => error,
        };
        status.lock().unwrap_or_else(|poisoned| poisoned.into_inner()).connected = false;
        eprintln!("relay stopped: {error}; retrying in {backoff:?}");
        tokio::time::sleep(backoff).await;
        backoff = (backoff * 2).min(MAX_BACKOFF);
    }
}

async fn relay(mut hub: Hub, status: &Shared, backoff: &mut Duration) -> ai_hub::Error {
    let mut housekept: Option<Instant> = None;
    loop {
        let round: Result<usize> = async {
            if housekept.is_none_or(|at| at.elapsed() >= HOUSEKEEPING) {
                hub.rebalance().await?;
                let oldest = hub.oldest_pending_seconds().await?;
                let mut status = status.lock().unwrap_or_else(|poisoned| poisoned.into_inner());
                status.connected = hub.is_connected();
                status.partitions = hub.partitions().len();
                status.oldest_pending_seconds = oldest;
                status.reported = Some(Instant::now());
                housekept = Some(Instant::now());
            }
            if !hub.is_connected() {
                return Err("a connection closed".into());
            }
            hub.relay_batch().await
        }
        .await;

        match round {
            Ok(read) => {
                *backoff = IDLE;
                if read < BATCH {
                    tokio::time::sleep(IDLE).await;
                }
            }
            Err(error) => return error,
        }
    }
}
