//! The relay against a real Postgres and RabbitMQ. Each test has its own schema, queue and
//! lock namespace, so tests do not see each other.

use std::time::Duration;

use ai_hub::config::Config;
use ai_hub::relay::{Hub, PARTITIONS};
use lapin::options::{BasicGetOptions, QueueDeleteOptions};
use lapin::{Connection, ConnectionProperties};
use serde_json::{Value, json};
use tokio_postgres::{Client, NoTls};
use uuid::Uuid;

const SCHEMA: &str = include_str!("schema.sql");
const STATE_CHANGE: (&str, &str, &[&str]) = ("work_item.updated", "ui", &["state_id"]);

struct World {
    config: Config,
    db: Client,
    amqp: Connection,
}

async fn world() -> World {
    let name = format!("hub_test_{}", Uuid::new_v4().simple());
    let mut config = Config::from_env().expect("test environment");
    config.queue = name.clone();
    config.lock_namespace = (Uuid::new_v4().as_u128() % 1_000_000) as i32 + 1;

    let (db, driver) = config.database.connect(NoTls).await.unwrap();
    tokio::spawn(driver);
    db.batch_execute(&format!("CREATE SCHEMA {name}; SET search_path = {name}; {SCHEMA}"))
        .await
        .unwrap();
    config.database.options(format!("-c search_path={name}"));

    let amqp = Connection::connect(&config.amqp_url, ConnectionProperties::default()).await.unwrap();
    World { config, db, amqp }
}

/// Adds one event and returns (event_id, id).
async fn add(db: &Client, workspace: Uuid, (kind, origin, changed): (&str, &str, &[&str]), age_hours: i32) -> (String, i64) {
    let row = db
        .query_one(
            "INSERT INTO domain_events (type, workspace_id, origin, changed_fields, occurred_at) \
             VALUES ($1, $2::text::uuid, $3, $4, now() - make_interval(hours => $5)) \
             RETURNING event_id::text, id",
            &[&kind, &workspace.to_string(), &origin, &changed, &age_hours],
        )
        .await
        .unwrap();
    (row.get(0), row.get(1))
}

async fn pending(db: &Client) -> i64 {
    db.query_one("SELECT count(*) FROM domain_events WHERE published_at IS NULL", &[])
        .await
        .unwrap()
        .get(0)
}

/// Takes every message off the queue as (task, arguments).
async fn drain(world: &World) -> Vec<(String, Value)> {
    let channel = world.amqp.create_channel().await.unwrap();
    let mut messages = Vec::new();
    while let Some(message) = channel
        .basic_get(world.config.queue.as_str().into(), BasicGetOptions { no_ack: true })
        .await
        .unwrap()
    {
        let headers = message.delivery.properties.headers().clone().unwrap();
        let task = headers.inner().get("task").unwrap().as_long_string().unwrap().to_string();
        messages.push((task, serde_json::from_slice(&message.delivery.data).unwrap()));
    }
    messages
}

async fn hub(world: &World) -> Hub {
    let mut hub = Hub::connect(&world.config).await.unwrap();
    hub.rebalance().await.unwrap();
    hub
}

fn run<F: Future<Output = ()>>(test: F) {
    tokio::runtime::Builder::new_current_thread().enable_all().build().unwrap().block_on(test);
}

#[test]
fn state_change_is_published_with_event_id() {
    run(async {
        let world = world().await;
        let mut hub = hub(&world).await;
        let (event_id, _) = add(&world.db, Uuid::new_v4(), STATE_CHANGE, 0).await;

        assert_eq!(hub.relay_batch().await.unwrap(), 1);

        let messages = drain(&world).await;
        assert_eq!(messages.len(), 1);
        assert_eq!(messages[0].0, "plane.bgtasks.workflow_rule_task.run_rules_for_event");
        assert_eq!(messages[0].1[0], json!([event_id]));
        assert_eq!(pending(&world.db).await, 0);
    });
}

#[test]
fn other_events_are_marked_without_task() {
    run(async {
        let world = world().await;
        let mut hub = hub(&world).await;
        let workspace = Uuid::new_v4();
        add(&world.db, workspace, ("work_item.created", "ui", &["state_id"]), 0).await;
        add(&world.db, workspace, ("work_item.updated", "ui", &["priority"]), 0).await;
        add(&world.db, workspace, ("work_item.updated", "automation", &["state_id"]), 0).await;
        add(&world.db, workspace, STATE_CHANGE, 25).await;

        assert_eq!(hub.relay_batch().await.unwrap(), 4);

        assert!(drain(&world).await.is_empty());
        assert_eq!(pending(&world.db).await, 0);
    });
}

#[test]
fn unconfirmed_publish_leaves_event_pending() {
    run(async {
        let world = world().await;
        let mut hub = hub(&world).await;
        let channel = world.amqp.create_channel().await.unwrap();
        channel
            .queue_delete(world.config.queue.as_str().into(), QueueDeleteOptions::default())
            .await
            .unwrap();
        let workspace = Uuid::new_v4();
        add(&world.db, workspace, ("work_item.created", "ui", &[]), 0).await;
        add(&world.db, workspace, STATE_CHANGE, 0).await;
        add(&world.db, workspace, ("work_item.created", "ui", &[]), 0).await;

        assert!(hub.relay_batch().await.is_err());

        // what came before the failure is delivered; it and everything after wait
        assert_eq!(pending(&world.db).await, 2);
    });
}

#[test]
fn two_hubs_split_partitions_and_deliver_once() {
    run(async {
        let world = world().await;
        let mut first = hub(&world).await;
        assert_eq!(first.partitions().len(), PARTITIONS as usize);
        let mut second = hub(&world).await;
        first.rebalance().await.unwrap();
        second.rebalance().await.unwrap();

        assert_eq!(first.partitions().len(), 8);
        assert_eq!(second.partitions().len(), 8);
        for _ in 0..40 {
            add(&world.db, Uuid::new_v4(), STATE_CHANGE, 0).await;
        }
        let a = first.relay_batch().await.unwrap();
        let b = second.relay_batch().await.unwrap();

        assert_eq!(a + b, 40);
        assert!(a > 0 && b > 0);
        assert_eq!(drain(&world).await.len(), 40);
    });
}

#[test]
fn a_stopped_hub_hands_its_partitions_over() {
    run(async {
        let world = world().await;
        let first = hub(&world).await;
        let mut second = hub(&world).await;
        assert!(second.partitions().is_empty());

        drop(first);
        tokio::time::sleep(Duration::from_millis(500)).await;
        second.rebalance().await.unwrap();

        assert_eq!(second.partitions().len(), PARTITIONS as usize);
    });
}

#[test]
fn order_is_kept_across_batches() {
    run(async {
        let world = world().await;
        let mut hub = hub(&world).await;
        let workspace = Uuid::new_v4();
        let mut expected = Vec::new();
        for _ in 0..450 {
            expected.push(json!([add(&world.db, workspace, STATE_CHANGE, 0).await.0]));
        }

        while hub.relay_batch().await.unwrap() > 0 {}

        let sent: Vec<Value> = drain(&world).await.into_iter().map(|(_, body)| body[0].clone()).collect();
        assert_eq!(sent, expected);
    });
}
