//! The gRPC door for workers: joining, one stream per worker, handing out queued jobs.

use std::sync::Arc;
use std::time::Duration;

use tokio::net::TcpListener;
use tokio::sync::{Mutex, mpsc};
use tokio::time::{Instant, MissedTickBehavior, interval, sleep, timeout};
use tokio_stream::wrappers::{ReceiverStream, TcpListenerStream};
use tonic::transport::Server;
use tonic::{Request, Response, Status, Streaming};

use crate::config::Config;
use crate::db::Db;
use crate::proto::worker_gateway_server::{WorkerGateway, WorkerGatewayServer};
use crate::proto::{FromWorker, Job, JoinReply, JoinRequest, ToWorker, Welcome, from_worker, to_worker};
use crate::secret::Secrets;
use crate::{PROTOCOL, Result};

const POLL: Duration = Duration::from_millis(200);
const REAP: Duration = Duration::from_secs(5);
/// A worker sends a heartbeat every few seconds; silence this long means it is gone.
const SILENCE: Duration = Duration::from_secs(15);

const JOIN: &str = include_str!("../sql/worker/join.sql");
const JOIN_BUILTIN: &str = include_str!("../sql/worker/join_builtin.sql");
const NEW_CREDENTIAL: &str = include_str!("../sql/worker/new_credential.sql");
const AUTHENTICATE: &str = include_str!("../sql/worker/authenticate.sql");
const HEARTBEAT: &str = include_str!("../sql/worker/heartbeat.sql");
const CLAIM: &str = include_str!("../sql/worker/claim.sql");
const FINISH: &str = include_str!("../sql/worker/finish.sql");
const REQUEUE: &str = include_str!("../sql/worker/requeue.sql");
const REAP_RUNNING: &str = include_str!("../sql/worker/reap.sql");
const EXPIRE: &str = include_str!("../sql/worker/expire.sql");

struct Gateway {
    hub: Arc<Shared>,
    /// Lets the worker that ships with the installation join without the panel.
    shared_secret: Option<String>,
}

struct Shared {
    db: Db,
    secrets: Option<Secrets>,
    /// One claim at a time, so a provider's limits are counted exactly.
    claiming: Mutex<()>,
}

/// Database trouble is the hub's problem, not something to describe to a worker.
fn unavailable(error: impl std::fmt::Display) -> Status {
    eprintln!("gateway: {error}");
    Status::unavailable("the hub cannot reach its database")
}

#[tonic::async_trait]
impl WorkerGateway for Gateway {
    async fn join(&self, request: Request<JoinRequest>) -> std::result::Result<Response<JoinReply>, Status> {
        let request = request.into_inner();
        let protocol = i16::try_from(request.protocol).unwrap_or(0);
        let db = self.hub.db.client().await.map_err(unavailable)?;
        let credential: String = db.query_one(NEW_CREDENTIAL, &[]).await.map_err(unavailable)?.get(0);

        let builtin = self.shared_secret.as_deref().is_some_and(|secret| secret == request.token);
        let row = if builtin {
            db.query_opt(JOIN_BUILTIN, &[&credential, &request.version, &protocol]).await
        } else {
            db.query_opt(JOIN, &[&request.token, &credential, &request.version, &protocol]).await
        }
        .map_err(unavailable)?;

        let row = row.ok_or_else(|| Status::unauthenticated("the join token is wrong, used or expired"))?;
        Ok(Response::new(JoinReply { worker_id: row.get(0), credential }))
    }

    type SessionStream = ReceiverStream<std::result::Result<ToWorker, Status>>;

    async fn session(
        &self,
        request: Request<Streaming<FromWorker>>,
    ) -> std::result::Result<Response<Self::SessionStream>, Status> {
        let mut inbound = request.into_inner();
        let hello = match timeout(SILENCE, inbound.message()).await {
            Ok(Ok(Some(FromWorker { message: Some(from_worker::Message::Hello(hello)) }))) => hello,
            _ => return Err(Status::invalid_argument("the first message must be hello")),
        };
        let protocol = i16::try_from(hello.protocol).unwrap_or(0);
        let db = self.hub.db.client().await.map_err(unavailable)?;
        let worker_id: String = db
            .query_opt(AUTHENTICATE, &[&hello.credential, &hello.version, &protocol])
            .await
            .map_err(unavailable)?
            .ok_or_else(|| Status::unauthenticated("unknown or disabled worker"))?
            .get(0);

        let (outbound, stream) = mpsc::channel(32);
        let welcome = to_worker::Message::Welcome(Welcome { worker_id: worker_id.clone() });
        let _ = outbound.send(Ok(ToWorker { message: Some(welcome) })).await;
        // a worker speaking another version stays connected, so the panel can say so, but gets no work
        let compatible = hello.protocol == PROTOCOL;
        let hub = self.hub.clone();
        tokio::spawn(async move {
            if let Err(error) = drive(&hub, &worker_id, compatible, inbound, outbound).await {
                eprintln!("worker {worker_id}: {error}");
            }
            let requeued = async { Result::Ok(hub.db.client().await?.execute(REQUEUE, &[&worker_id]).await?) }.await;
            if let Err(error) = requeued {
                eprintln!("worker {worker_id}: requeue failed: {error}");
            }
        });
        Ok(Response::new(ReceiverStream::new(stream)))
    }
}

/// Lives as long as the worker's stream.
async fn drive(
    hub: &Shared,
    worker_id: &str,
    compatible: bool,
    mut inbound: Streaming<FromWorker>,
    outbound: mpsc::Sender<std::result::Result<ToWorker, Status>>,
) -> Result<()> {
    let mut poll = interval(POLL);
    poll.set_missed_tick_behavior(MissedTickBehavior::Delay);
    let mut heard = Instant::now();
    loop {
        tokio::select! {
            message = inbound.message() => {
                let Some(message) = message? else { return Ok(()) };
                heard = Instant::now();
                let client = hub.db.client().await?;
                if client.query_opt(HEARTBEAT, &[&worker_id]).await?.is_none() {
                    return refuse(&outbound, "the worker was removed").await;
                }
                if let Some(from_worker::Message::Result(result)) = message.message {
                    let state = if result.ok { "done" } else { "failed" };
                    client
                        .execute(FINISH, &[&result.job_id, &worker_id, &state, &result.output_json, &result.error])
                        .await?;
                }
            }
            _ = poll.tick() => {
                if heard.elapsed() > SILENCE {
                    return Err("no heartbeat".into());
                }
                if outbound.is_closed() {
                    return Ok(());
                }
                let client = hub.db.client().await?;
                let row = client
                    .query_opt("SELECT state::text FROM ai_workers WHERE id = $1::text::uuid", &[&worker_id])
                    .await?;
                match row.as_ref().map(|row| row.get::<_, &str>(0)) {
                    None => return refuse(&outbound, "the worker was removed").await,
                    Some("disabled") => return refuse(&outbound, "the worker was disabled").await,
                    Some("active") if compatible => dispatch(hub, worker_id, &outbound).await?,
                    Some(_) => {}
                }
            }
        }
    }
}

/// Hands the worker as many queued jobs as it has room for.
async fn dispatch(
    hub: &Shared,
    worker_id: &str,
    outbound: &mpsc::Sender<std::result::Result<ToWorker, Status>>,
) -> Result<()> {
    let client = hub.db.client().await?;
    loop {
        let claimed = {
            let _one_at_a_time = hub.claiming.lock().await;
            client.query_opt(CLAIM, &[&worker_id]).await?
        };
        let Some(row) = claimed else { return Ok(()) };
        let job_id: String = row.get(0);
        let sealed: String = row.get(4);
        let api_key = if sealed.is_empty() {
            String::new()
        } else if let Some(key) = hub.secrets.as_ref().and_then(|secrets| secrets.open(&sealed)) {
            key
        } else {
            let reason = "the provider key cannot be opened; check SECRET_KEY on the hub";
            client.execute(FINISH, &[&job_id, &worker_id, &"failed", &"", &reason]).await?;
            continue;
        };
        let job = Job { job_id, kind: row.get(1), payload_json: row.get(2), base_url: row.get(3), api_key };
        outbound.send(Ok(ToWorker { message: Some(to_worker::Message::Job(job)) })).await?;
    }
}

async fn refuse(outbound: &mpsc::Sender<std::result::Result<ToWorker, Status>>, reason: &str) -> Result<()> {
    let _ = outbound.send(Err(Status::permission_denied(reason.to_string()))).await;
    Ok(())
}

async fn reap(hub: Arc<Shared>) {
    loop {
        let swept: Result<()> = async {
            let client = hub.db.client().await?;
            client.execute(REAP_RUNNING, &[]).await?;
            client.execute(EXPIRE, &[]).await?;
            Ok(())
        }
        .await;
        if let Err(error) = swept {
            eprintln!("reaper: {error}");
        }
        sleep(REAP).await;
    }
}

pub fn serve(listener: TcpListener, config: &Config) -> impl Future<Output = Result<()>> + use<> {
    let hub = Arc::new(Shared {
        db: Db::new(config.database.clone()),
        secrets: config.secret_key.as_deref().and_then(Secrets::new),
        claiming: Mutex::new(()),
    });
    let shared_secret = config.worker_shared_secret.clone();
    async move {
        let reaper = tokio::spawn(reap(hub.clone()));
        let gateway = Gateway { hub, shared_secret };
        let served = Server::builder()
            .http2_keepalive_interval(Some(Duration::from_secs(10)))
            .add_service(WorkerGatewayServer::new(gateway))
            .serve_with_incoming(TcpListenerStream::new(listener))
            .await;
        reaper.abort();
        Ok(served?)
    }
}
