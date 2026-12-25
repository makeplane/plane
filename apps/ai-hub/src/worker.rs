//! A worker: joins once, keeps one stream to the hub and runs the jobs it is given. It has no
//! database and needs no inbound port.

use std::path::PathBuf;
use std::time::Duration;

use serde_json::{Value, json};
use tokio::sync::mpsc;
use tokio::task::JoinSet;
use tokio::time::{interval, sleep};
use tokio_stream::wrappers::ReceiverStream;
use tonic::transport::{Channel, ClientTlsConfig, Endpoint};

use crate::chat::Chat;
use crate::proto::worker_gateway_client::WorkerGatewayClient;
use crate::proto::{FromWorker, Heartbeat, Hello, Job, JoinRequest, Result as JobResult, from_worker, to_worker};
use crate::{PROTOCOL, Result};

const HEARTBEAT: Duration = Duration::from_secs(3);
const MAX_BACKOFF: Duration = Duration::from_secs(30);

#[derive(Clone)]
pub struct Settings {
    pub hub_url: String,
    /// Spent on the first run; the credential it buys is kept in `credential_file`.
    pub join_token: Option<String>,
    pub credential_file: PathBuf,
}

async fn channel(url: &str) -> Result<Channel> {
    let mut endpoint = Endpoint::from_shared(url.to_string())?
        .connect_timeout(Duration::from_secs(10))
        .http2_keep_alive_interval(Duration::from_secs(10));
    if url.starts_with("https://") {
        endpoint = endpoint.tls_config(ClientTlsConfig::new().with_enabled_roots())?;
    }
    Ok(endpoint.connect().await?)
}

async fn join(settings: &Settings, channel: Channel) -> Result<String> {
    let token = settings.join_token.clone().ok_or("this worker has not joined and no JOIN_TOKEN is set")?;
    let request = JoinRequest { token, version: env!("CARGO_PKG_VERSION").into(), protocol: PROTOCOL };
    let reply = WorkerGatewayClient::new(channel).join(request).await?.into_inner();
    if let Some(folder) = settings.credential_file.parent() {
        std::fs::create_dir_all(folder)?;
    }
    std::fs::write(&settings.credential_file, &reply.credential)?;
    eprintln!("joined as {}", reply.worker_id);
    Ok(reply.credential)
}

fn saved(settings: &Settings) -> Option<String> {
    std::fs::read_to_string(&settings.credential_file).ok().filter(|credential| !credential.is_empty())
}

async fn execute(chat: &Chat, job: &Job) -> std::result::Result<Value, String> {
    let payload: Value = serde_json::from_str(&job.payload_json).map_err(|error| error.to_string())?;
    match job.kind.as_str() {
        "chat" => chat.complete(&job.base_url, &job.api_key, &payload["body"]).await,
        // what the panel's test button sends; `wait_ms` stands in for a slow job
        "ping" => {
            let wait = payload["wait_ms"].as_u64().unwrap_or(0).min(60_000);
            sleep(Duration::from_millis(wait)).await;
            Ok(json!({ "pong": true, "version": env!("CARGO_PKG_VERSION") }))
        }
        other => Err(format!("unknown job kind: {other}")),
    }
}

async fn result_of(chat: Chat, job: Job) -> JobResult {
    match execute(&chat, &job).await {
        Ok(output) => JobResult { job_id: job.job_id, ok: true, output_json: output.to_string(), error: String::new() },
        Err(error) => JobResult { job_id: job.job_id, ok: false, output_json: String::new(), error },
    }
}

/// One connection, until it ends. Jobs still running then are dropped; the hub queues them again.
/// `connected` is called once the hub has welcomed this worker.
async fn serve(channel: Channel, chat: &Chat, credential: String, connected: &mut impl FnMut()) -> Result<()> {
    let (outbound, stream) = mpsc::channel(32);
    let message = |message| FromWorker { message: Some(message) };
    let hello = Hello { credential, version: env!("CARGO_PKG_VERSION").into(), protocol: PROTOCOL };
    outbound.send(message(from_worker::Message::Hello(hello))).await?;

    let mut inbound = WorkerGatewayClient::new(channel)
        .session(ReceiverStream::new(stream))
        .await?
        .into_inner();
    let mut jobs = JoinSet::new();
    let mut heartbeat = interval(HEARTBEAT);
    loop {
        tokio::select! {
            received = inbound.message() => match received?.and_then(|received| received.message) {
                Some(to_worker::Message::Welcome(welcome)) => {
                    eprintln!("connected as {}", welcome.worker_id);
                    connected();
                }
                Some(to_worker::Message::Job(job)) => {
                    jobs.spawn(result_of(chat.clone(), job));
                }
                None => return Err("the hub closed the stream".into()),
            },
            Some(finished) = jobs.join_next() => {
                outbound.send(message(from_worker::Message::Result(finished?))).await?;
            }
            _ = heartbeat.tick() => {
                outbound.send(message(from_worker::Message::Heartbeat(Heartbeat {}))).await?;
            }
        }
    }
}

/// Join if needed, then serve for ever, reconnecting with a growing pause.
pub async fn run(settings: Settings) {
    let chat = match Chat::new() {
        Ok(chat) => chat,
        Err(error) => return eprintln!("cannot start: {error}"),
    };
    let mut backoff = Duration::from_millis(500);
    loop {
        let mut welcomed = false;
        let attempt: Result<()> = async {
            let channel = channel(&settings.hub_url).await?;
            let credential = match saved(&settings) {
                Some(credential) => credential,
                None => join(&settings, channel.clone()).await?,
            };
            let ended = serve(channel.clone(), &chat, credential, &mut || welcomed = true).await;
            // a removed worker may have been given a new token: try it once
            let rejected = ended
                .as_ref()
                .err()
                .and_then(|error| error.downcast_ref::<tonic::Status>())
                .is_some_and(|status| status.code() == tonic::Code::Unauthenticated);
            if rejected && settings.join_token.is_some() {
                join(&settings, channel).await?;
            }
            ended
        }
        .await;

        if welcomed {
            backoff = Duration::from_millis(500);
        }
        if let Err(error) = attempt {
            eprintln!("{error}; retrying in {backoff:?}");
        }
        sleep(backoff).await;
        backoff = (backoff * 2).min(MAX_BACKOFF);
    }
}
