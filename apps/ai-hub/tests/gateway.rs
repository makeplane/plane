//! The gateway and a real worker talking over gRPC, against a real Postgres.

use std::path::PathBuf;
use std::time::Duration;

use ai_hub::config::Config;
use ai_hub::proto::worker_gateway_client::WorkerGatewayClient;
use ai_hub::proto::{FromWorker, Hello, JoinRequest, from_worker, to_worker};
use ai_hub::worker::{self, Settings};
use ai_hub::{PROTOCOL, gateway};
use tokio::net::TcpListener;
use tokio::task::JoinHandle;
use tokio_postgres::{Client, NoTls};
use tonic::Code;
use uuid::Uuid;

const SCHEMA: &str = include_str!("schema_ai.sql");
const SECRET: &str = "built-in-secret";

struct World {
    url: String,
    db: Client,
    folder: PathBuf,
}

async fn world() -> World {
    let name = format!("gw_test_{}", Uuid::new_v4().simple());
    let mut config = Config::from_env().expect("test environment");
    let (db, driver) = config.database.connect(NoTls).await.unwrap();
    tokio::spawn(driver);
    db.batch_execute(&format!("CREATE SCHEMA {name}; SET search_path = {name}; {SCHEMA}"))
        .await
        .unwrap();
    config.database.options(format!("-c search_path={name}"));

    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("http://{}", listener.local_addr().unwrap());
    config.worker_shared_secret = Some(SECRET.into());
    config.secret_key = Some("test-secret".into());
    tokio::spawn(gateway::serve(listener, &config));
    World { url, db, folder: std::env::temp_dir().join(name) }
}

impl World {
    /// A server added in the panel, not joined yet.
    async fn add(&self, token: &str, minutes: i32) -> String {
        self.db
            .query_one(
                "INSERT INTO ai_workers (name, join_token_hash, join_expires_at) VALUES \
                 ($1::text, encode(sha256(convert_to($1::text, 'UTF8')), 'hex'), now() + make_interval(mins => $2)) RETURNING id::text",
                &[&token, &minutes],
            )
            .await
            .unwrap()
            .get(0)
    }

    fn start(&self, token: &str) -> JoinHandle<()> {
        let settings = Settings {
            hub_url: self.url.clone(),
            join_token: Some(token.into()),
            credential_file: self.folder.join(token),
        };
        tokio::spawn(worker::run(settings))
    }

    async fn job(&self, wait_ms: i32) -> String {
        self.db
            .query_one(
                "INSERT INTO ai_jobs (kind, payload) VALUES ('ping', jsonb_build_object('wait_ms', $1::int)) RETURNING id::text",
                &[&wait_ms],
            )
            .await
            .unwrap()
            .get(0)
    }

    /// (state, worker, output)
    async fn look(&self, job: &str) -> (String, String, String) {
        let row = self
            .db
            .query_one(
                "SELECT state::text, coalesce(worker_id::text, ''), coalesce(output::text, '') FROM ai_jobs WHERE id = $1::text::uuid",
                &[&job],
            )
            .await
            .unwrap();
        (row.get(0), row.get(1), row.get(2))
    }

    async fn until(&self, job: &str, state: &str) -> (String, String, String) {
        for _ in 0..200 {
            let found = self.look(job).await;
            if found.0 == state {
                return found;
            }
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
        panic!("job never became {state}: {:?}", self.look(job).await);
    }

    async fn set(&self, worker: &str, column: &str, value: &str) {
        let sql = format!("UPDATE ai_workers SET {column} = '{value}' WHERE id = $1::text::uuid");
        self.db.execute(&sql, &[&worker]).await.unwrap();
    }

    async fn client(&self) -> WorkerGatewayClient<tonic::transport::Channel> {
        for _ in 0..100 {
            if let Ok(client) = WorkerGatewayClient::connect(self.url.clone()).await {
                return client;
            }
            tokio::time::sleep(Duration::from_millis(20)).await;
        }
        panic!("the gateway did not start");
    }
}

fn run<F: Future<Output = ()>>(test: F) {
    tokio::runtime::Builder::new_current_thread().enable_all().build().unwrap().block_on(test);
}

fn request(token: &str) -> JoinRequest {
    JoinRequest { token: token.into(), version: "t".into(), protocol: PROTOCOL }
}

#[test]
fn a_token_is_spent_once_and_an_expired_one_is_refused() {
    run(async {
        let world = world().await;
        world.add("fresh", 15).await;
        world.add("stale", -1).await;
        let mut client = world.client().await;

        assert!(!client.join(request("fresh")).await.unwrap().into_inner().credential.is_empty());
        for token in ["fresh", "stale", "unknown"] {
            assert_eq!(client.join(request(token)).await.unwrap_err().code(), Code::Unauthenticated, "{token}");
        }
    });
}

#[test]
fn a_joined_worker_runs_a_job() {
    run(async {
        let world = world().await;
        let id = world.add("one", 15).await;
        world.start("one");

        let job = world.job(0).await;

        let (_, worker, output) = world.until(&job, "done").await;
        assert_eq!(worker, id);
        assert!(output.contains("\"pong\": true"), "{output}");
    });
}

#[test]
fn the_built_in_worker_joins_with_the_shared_secret() {
    run(async {
        let world = world().await;
        world.start(SECRET);

        let job = world.job(0).await;

        world.until(&job, "done").await;
        let builtin: bool = world.db.query_one("SELECT builtin FROM ai_workers", &[]).await.unwrap().get(0);
        assert!(builtin);
    });
}

#[test]
fn a_job_of_a_lost_worker_goes_to_another() {
    run(async {
        let world = world().await;
        let first = world.add("first", 15).await;
        let lost = world.start("first");
        let job = world.job(1500).await;
        assert_eq!(world.until(&job, "running").await.1, first);

        let second = world.add("second", 15).await;
        lost.abort();
        world.start("second");

        assert_eq!(world.until(&job, "done").await.1, second);
    });
}

#[test]
fn draining_takes_nothing_new_and_slots_bound_what_runs() {
    run(async {
        let world = world().await;
        let id = world.add("busy", 15).await;
        world.db.execute("UPDATE ai_workers SET slots = 1", &[]).await.unwrap();
        world.start("busy");

        let slow = world.job(1500).await;
        world.until(&slow, "running").await;
        let next = world.job(0).await;
        tokio::time::sleep(Duration::from_millis(600)).await;
        assert_eq!(world.look(&next).await.0, "queued", "the only slot is taken");

        world.set(&id, "state", "draining").await;
        world.until(&slow, "done").await;
        tokio::time::sleep(Duration::from_millis(600)).await;
        assert_eq!(world.look(&next).await.0, "queued", "draining takes nothing new");

        world.set(&id, "state", "active").await;
        world.until(&next, "done").await;
    });
}

#[test]
fn another_protocol_version_gets_no_work_and_a_removed_worker_is_cut_off() {
    run(async {
        let world = world().await;
        let id = world.add("old", 15).await;
        let mut client = world.client().await;
        let credential = client.join(request("old")).await.unwrap().into_inner().credential;

        let (send, receive) = tokio::sync::mpsc::channel(4);
        let hello = Hello { credential, version: "old".into(), protocol: PROTOCOL + 1 };
        send.send(FromWorker { message: Some(from_worker::Message::Hello(hello)) }).await.unwrap();
        let mut stream = client
            .session(tokio_stream::wrappers::ReceiverStream::new(receive))
            .await
            .unwrap()
            .into_inner();
        assert!(matches!(stream.message().await.unwrap().unwrap().message, Some(to_worker::Message::Welcome(_))));

        let job = world.job(0).await;
        tokio::time::sleep(Duration::from_millis(600)).await;
        assert_eq!(world.look(&job).await.0, "queued");

        world.db.execute("DELETE FROM ai_workers WHERE id = $1::text::uuid", &[&id]).await.unwrap();
        assert_eq!(stream.message().await.unwrap_err().code(), Code::PermissionDenied);
    });
}

/// "sk-test-123", sealed by Django's encrypt_data with SECRET_KEY "test-secret".
const SEALED: &str = "gAAAAABrLc3BpZmmQCx9kPjKgOmUHUla6g1xySJfgZhCRmDlQH8x99fiBs0m-Tr8ET81ncEyI0-YYQH-1ZGmM99n6awYSOhKTA==";

/// An AI service that answers every request with `status` and `body`, and reports what it was sent.
async fn service(status: &'static str, body: &'static str) -> (String, tokio::sync::mpsc::Receiver<String>) {
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("http://{}/v1", listener.local_addr().unwrap());
    let (sent, requests) = tokio::sync::mpsc::channel(8);
    tokio::spawn(async move {
        loop {
            let (mut stream, _) = listener.accept().await.unwrap();
            let mut request = Vec::new();
            let mut buffer = [0u8; 4096];
            while !String::from_utf8_lossy(&request).contains("\"messages\"") {
                let read = stream.read(&mut buffer).await.unwrap();
                if read == 0 {
                    break;
                }
                request.extend_from_slice(&buffer[..read]);
            }
            sent.send(String::from_utf8_lossy(&request).into_owned()).await.unwrap();
            let response = format!(
                "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                body.len()
            );
            stream.write_all(response.as_bytes()).await.unwrap();
        }
    });
    (url, requests)
}

impl World {
    async fn provider(&self, url: &str, limit: i32) -> String {
        self.db
            .query_one(
                "INSERT INTO ai_providers (base_url, api_key, max_concurrency) VALUES ($1::text, $2::text, $3::int) RETURNING id::text",
                &[&url, &SEALED, &limit],
            )
            .await
            .unwrap()
            .get(0)
    }

    async fn call(&self, provider: &str) -> String {
        self.db
            .query_one(
                "INSERT INTO ai_jobs (kind, provider_id, payload) VALUES ('chat', $1::text::uuid, \
                 '{\"body\": {\"model\": \"m\", \"messages\": []}}') RETURNING id::text",
                &[&provider],
            )
            .await
            .unwrap()
            .get(0)
    }

    async fn error(&self, job: &str) -> String {
        self.db
            .query_one("SELECT error FROM ai_jobs WHERE id = $1::text::uuid", &[&job])
            .await
            .unwrap()
            .get(0)
    }
}

#[test]
fn a_model_call_carries_the_opened_key_and_brings_back_the_answer() {
    run(async {
        let world = world().await;
        let (url, mut requests) = service("200 OK", r#"{"choices": [{"message": {"content": "hi"}}]}"#).await;
        let provider = world.provider(&url, 8).await;
        world.start(SECRET);

        let job = world.call(&provider).await;

        let (_, _, output) = world.until(&job, "done").await;
        assert!(output.contains("\"content\": \"hi\""), "{output}");
        let request = requests.recv().await.unwrap();
        assert!(request.starts_with("POST /v1/chat/completions "), "{request}");
        assert!(request.contains("authorization: Bearer sk-test-123"), "{request}");
    });
}

#[test]
fn a_refusal_of_the_service_is_reported_without_the_key() {
    run(async {
        let world = world().await;
        let (url, _requests) = service("401 Unauthorized", r#"{"error": {"message": "bad key sk-test-123"}}"#).await;
        let provider = world.provider(&url, 8).await;
        world.start(SECRET);

        let job = world.call(&provider).await;

        world.until(&job, "failed").await;
        assert_eq!(world.error(&job).await, "HTTP 401: bad key ***");
    });
}

#[test]
fn a_provider_at_its_limit_or_switched_off_takes_no_call() {
    run(async {
        let world = world().await;
        let (url, _requests) = service("200 OK", "{}").await;
        let provider = world.provider(&url, 1).await;
        // another worker's call already fills the only place
        let other = world.add("other", 15).await;
        world
            .db
            .execute(
                "UPDATE ai_workers SET last_seen_at = now() + interval '1 hour' WHERE id = $1::text::uuid",
                &[&other],
            )
            .await
            .unwrap();
        let held = world.call(&provider).await;
        world
            .db
            .execute(
                "UPDATE ai_jobs SET state = 'running', worker_id = $1::text::uuid WHERE id = $2::text::uuid",
                &[&other, &held],
            )
            .await
            .unwrap();
        world.start(SECRET);

        let waiting = world.call(&provider).await;
        tokio::time::sleep(Duration::from_millis(800)).await;
        assert_eq!(world.look(&waiting).await.0, "queued");

        world.db.execute("UPDATE ai_providers SET enabled = false", &[]).await.unwrap();
        for _ in 0..3 {
            if world.look(&waiting).await.0 == "failed" {
                break;
            }
            tokio::time::sleep(Duration::from_secs(3)).await;
        }
        assert_eq!(world.error(&waiting).await, "the provider is switched off");
    });
}
