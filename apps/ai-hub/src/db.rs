//! One shared connection that is opened again after it breaks. tokio-postgres pipelines,
//! so the workers' queries do not wait for each other.

use std::sync::Arc;

use tokio::sync::Mutex;
use tokio_postgres::{Client, NoTls};

use crate::Result;

pub struct Db {
    config: tokio_postgres::Config,
    client: Mutex<Option<Arc<Client>>>,
}

impl Db {
    pub fn new(config: tokio_postgres::Config) -> Self {
        Self { config, client: Mutex::new(None) }
    }

    pub async fn client(&self) -> Result<Arc<Client>> {
        let mut current = self.client.lock().await;
        if let Some(client) = current.as_ref().filter(|client| !client.is_closed()) {
            return Ok(client.clone());
        }
        let (client, connection) = self.config.connect(NoTls).await?;
        tokio::spawn(async move {
            if let Err(error) = connection.await {
                eprintln!("database connection closed: {error}");
            }
        });
        let client = Arc::new(client);
        *current = Some(client.clone());
        Ok(client)
    }
}
