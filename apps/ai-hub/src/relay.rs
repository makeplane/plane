//! Delivery from the outbox to the queue.
//!
//! The workspaces are split into partitions and each partition has one reader at a time, held by
//! an advisory lock, so events of a workspace keep their order however many hubs run. Locks and
//! reads share one connection: a hub that loses it loses its partitions with it.

use std::time::Duration;

use lapin::options::{BasicPublishOptions, ConfirmSelectOptions, QueueDeclareOptions};
use lapin::types::FieldTable;
use lapin::{Channel, Confirmation, Connection, ConnectionProperties};
use tokio_postgres::{Client, NoTls};

use crate::Result;
use crate::celery::task_message;
use crate::config::Config;

pub const PARTITIONS: i32 = 16;
pub const BATCH: usize = 200;
const RULES_TASK: &str = "plane.bgtasks.workflow_rule_task.run_rules_for_event";
/// The second half of the lock every running hub shares; partitions use 0..PARTITIONS.
const MEMBER_LOCK: i32 = 1000;
const CONFIRM_TIMEOUT: Duration = Duration::from_secs(10);

const PENDING: &str = include_str!("../sql/pending.sql");
const MARK: &str = include_str!("../sql/mark.sql");
const LAG: &str = include_str!("../sql/lag.sql");

pub struct Hub {
    db: Client,
    amqp: Connection,
    channel: Channel,
    queue: String,
    lock_namespace: i32,
    partitions: Vec<i32>,
}

impl Hub {
    pub async fn connect(config: &Config) -> Result<Self> {
        let (db, driver) = config.database.connect(NoTls).await?;
        tokio::spawn(async move {
            if let Err(error) = driver.await {
                eprintln!("database connection lost: {error}");
            }
        });
        let amqp = Connection::connect(&config.amqp_url, ConnectionProperties::default()).await?;
        let channel = amqp.create_channel().await?;
        channel.confirm_select(ConfirmSelectOptions::default()).await?;
        // declared as Celery declares it, so nothing is lost when no worker has started yet
        channel
            .queue_declare(config.queue.as_str().into(), QueueDeclareOptions::durable(), FieldTable::default())
            .await?;
        db.execute("SELECT pg_advisory_lock_shared($1, $2)", &[&config.lock_namespace, &MEMBER_LOCK])
            .await?;
        Ok(Self {
            db,
            amqp,
            channel,
            queue: config.queue.clone(),
            lock_namespace: config.lock_namespace,
            partitions: Vec::new(),
        })
    }

    pub fn partitions(&self) -> &[i32] {
        &self.partitions
    }

    pub fn is_connected(&self) -> bool {
        !self.db.is_closed() && self.amqp.status().connected()
    }

    /// Hold an even share of the partitions: give up the surplus, pick up what is free.
    pub async fn rebalance(&mut self) -> Result<()> {
        let hubs: i64 = self
            .db
            .query_one(
                "SELECT count(*) FROM pg_locks \
                 WHERE locktype = 'advisory' AND granted AND objsubid = 2 \
                   AND classid = $1::int::oid AND objid = $2::int::oid \
                   AND database = (SELECT oid FROM pg_database WHERE datname = current_database())",
                &[&self.lock_namespace, &MEMBER_LOCK],
            )
            .await?
            .get(0);
        let share = (PARTITIONS as usize).div_ceil(hubs.max(1) as usize);

        while self.partitions.len() > share {
            let Some(partition) = self.partitions.pop() else { break };
            self.db
                .execute("SELECT pg_advisory_unlock($1, $2)", &[&self.lock_namespace, &partition])
                .await?;
        }
        for partition in 0..PARTITIONS {
            if self.partitions.len() >= share {
                break;
            }
            if self.partitions.contains(&partition) {
                continue;
            }
            let taken: bool = self
                .db
                .query_one("SELECT pg_try_advisory_lock($1, $2)", &[&self.lock_namespace, &partition])
                .await?
                .get(0);
            if taken {
                self.partitions.push(partition);
            }
        }
        Ok(())
    }

    /// Deliver one batch. An event is marked only once the queue has confirmed it, and nothing
    /// after a failed one is marked, so the order holds on the next try. Returns how many were read.
    pub async fn relay_batch(&mut self) -> Result<usize> {
        if self.partitions.is_empty() {
            return Ok(0);
        }
        let rows = self.db.query(PENDING, &[&self.partitions, &PARTITIONS]).await?;

        let mut confirms = Vec::new();
        for (index, row) in rows.iter().enumerate() {
            if row.get::<_, bool>("wanted") {
                let (properties, body) = task_message(RULES_TASK, &[row.get::<_, &str>("event_id")]);
                let confirm = self
                    .channel
                    .basic_publish(
                        "".into(),
                        self.queue.as_str().into(),
                        BasicPublishOptions { mandatory: true, ..Default::default() },
                        &body,
                        properties,
                    )
                    .await?;
                confirms.push((index, confirm));
            }
        }

        let mut delivered = rows.len();
        let mut failure = None;
        for (index, confirm) in confirms {
            match tokio::time::timeout(CONFIRM_TIMEOUT, confirm).await {
                Ok(Ok(Confirmation::Ack(None))) => continue,
                Ok(Ok(answer)) => failure = Some(format!("the queue did not take an event: {answer:?}")),
                Ok(Err(error)) => failure = Some(error.to_string()),
                Err(_) => failure = Some("the queue did not confirm in time".to_string()),
            }
            delivered = index;
            break;
        }

        let ids: Vec<i64> = rows[..delivered].iter().map(|row| row.get("id")).collect();
        if !ids.is_empty() {
            self.db.execute(MARK, &[&ids]).await?;
        }
        match failure {
            Some(failure) => Err(failure.into()),
            None => Ok(rows.len()),
        }
    }

    pub async fn oldest_pending_seconds(&self) -> Result<f64> {
        Ok(self.db.query_one(LAG, &[]).await?.get(0))
    }
}
