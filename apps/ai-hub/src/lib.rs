//! The hub reads the `domain_events` outbox and hands work to Celery, and hands queued AI jobs
//! to workers over gRPC. It holds no business rules; Django decides what things mean.

pub mod celery;
pub mod chat;
pub mod config;
pub mod db;
pub mod gateway;
pub mod health;
pub mod relay;
pub mod secret;
pub mod worker;

/// Generated from proto/worker.proto.
pub mod proto {
    tonic::include_proto!("projia.worker.v1");
}

/// The version of that contract. Django's AI_WORKER_PROTOCOL (plane/ai/workers.py) is the same number.
pub const PROTOCOL: u32 = 1;

pub type Error = Box<dyn std::error::Error + Send + Sync>;
pub type Result<T> = std::result::Result<T, Error>;
