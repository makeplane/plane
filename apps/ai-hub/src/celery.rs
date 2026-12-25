//! A task in Celery's message protocol, version 2.

use lapin::BasicProperties;
use lapin::types::{AMQPValue, FieldTable};
use serde_json::json;
use uuid::Uuid;

const PERSISTENT: u8 = 2;

pub fn task_message(task: &str, args: &[&str]) -> (BasicProperties, Vec<u8>) {
    let id = Uuid::new_v4().to_string();
    let mut headers = FieldTable::default();
    for (name, value) in [("lang", "py"), ("task", task), ("id", &id), ("root_id", &id), ("origin", "ai-hub")] {
        headers.insert(name.into(), AMQPValue::LongString(value.into()));
    }
    headers.insert("retries".into(), AMQPValue::LongInt(0));

    let properties = BasicProperties::default()
        .with_content_type("application/json".into())
        .with_content_encoding("utf-8".into())
        .with_correlation_id(id.as_str().into())
        .with_delivery_mode(PERSISTENT)
        .with_headers(headers);
    let body = json!([args, {}, {"callbacks": null, "errbacks": null, "chain": null, "chord": null}]);
    (properties, body.to_string().into_bytes())
}
