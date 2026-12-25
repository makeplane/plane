//! Read from the same environment variables the API uses.

use std::env;

use crate::Result;

#[derive(Clone)]
pub struct Config {
    pub database: tokio_postgres::Config,
    pub amqp_url: String,
    pub health_port: u16,
    /// Where workers connect.
    pub grpc_port: u16,
    pub worker_shared_secret: Option<String>,
    /// Django's, to open the provider keys it sealed.
    pub secret_key: Option<String>,
    /// The queue the Celery workers consume.
    pub queue: String,
    /// Keeps the advisory locks of one installation apart from any other user of the database.
    pub lock_namespace: i32,
}

fn var(name: &str) -> Option<String> {
    env::var(name).ok().filter(|value| !value.is_empty())
}

fn or(name: &str, default: &str) -> String {
    var(name).unwrap_or_else(|| default.to_string())
}

fn percent_encode(value: &str) -> String {
    value
        .bytes()
        .map(|byte| match byte {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'.' | b'_' | b'~' => (byte as char).to_string(),
            _ => format!("%{byte:02X}"),
        })
        .collect()
}

impl Config {
    pub fn from_env() -> Result<Self> {
        let database = match var("DATABASE_URL") {
            Some(url) => url.parse()?,
            None => {
                let mut config = tokio_postgres::Config::new();
                config
                    .host(or("POSTGRES_HOST", "localhost"))
                    .port(or("POSTGRES_PORT", "5432").parse()?)
                    .user(or("POSTGRES_USER", "plane"))
                    .password(or("POSTGRES_PASSWORD", "plane"))
                    .dbname(or("POSTGRES_DB", "plane"));
                config
            }
        };
        let amqp_url = var("AMQP_URL").unwrap_or_else(|| {
            format!(
                "amqp://{}:{}@{}:{}/{}",
                percent_encode(&or("RABBITMQ_USER", "guest")),
                percent_encode(&or("RABBITMQ_PASSWORD", "guest")),
                or("RABBITMQ_HOST", "localhost"),
                or("RABBITMQ_PORT", "5672"),
                percent_encode(&or("RABBITMQ_VHOST", "/")),
            )
        });
        Ok(Self {
            database,
            amqp_url,
            health_port: or("HUB_HEALTH_PORT", "3030").parse()?,
            grpc_port: or("HUB_GRPC_PORT", "3031").parse()?,
            worker_shared_secret: var("AI_WORKER_SHARED_SECRET"),
            secret_key: var("SECRET_KEY"),
            queue: or("HUB_QUEUE", "celery"),
            lock_namespace: 0x5052_4a41,
        })
    }
}
