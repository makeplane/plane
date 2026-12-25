//! The event hub: reads the `domain_events` outbox and hands work to Celery. It holds no
//! business rules; Django decides what an event means.

pub mod celery;
pub mod config;
pub mod health;
pub mod relay;

pub type Error = Box<dyn std::error::Error + Send + Sync>;
pub type Result<T> = std::result::Result<T, Error>;
