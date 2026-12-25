//! One chat completion against an OpenAI-compatible service. The body is passed through as
//! Django wrote it, tools included, and the answer goes back as the service sent it.

use std::time::Duration;

use serde_json::Value;

const TIMEOUT: Duration = Duration::from_secs(105);

#[derive(Clone)]
pub struct Chat(reqwest::Client);

impl Chat {
    pub fn new() -> crate::Result<Self> {
        // already installed when another part of the program did it first
        // ring is what the gRPC side already uses; a second provider would only add weight
        #[allow(deprecated)]
        let _ = rustls::crypto::ring::default_provider().install_default();
        let client = reqwest::Client::builder()
            .timeout(TIMEOUT)
            // a redirect would take the key to an address nobody approved
            .redirect(reqwest::redirect::Policy::none())
            .build()?;
        Ok(Self(client))
    }

    pub async fn complete(&self, base_url: &str, api_key: &str, body: &Value) -> Result<Value, String> {
        let hidden = |text: String| if api_key.is_empty() { text } else { text.replace(api_key, "***") };
        let mut request = self.0.post(format!("{}/chat/completions", base_url.trim_end_matches('/'))).json(body);
        if !api_key.is_empty() {
            request = request.bearer_auth(api_key);
        }
        let response = request.send().await.map_err(|error| hidden(error.without_url().to_string()))?;
        let status = response.status();
        let text = response.text().await.map_err(|error| hidden(error.without_url().to_string()))?;
        if !status.is_success() {
            let parsed: Option<Value> = serde_json::from_str(&text).ok();
            let message = parsed
                .as_ref()
                .and_then(|body| body["error"]["message"].as_str())
                .unwrap_or(&text);
            let message: String = message.chars().take(300).collect();
            return Err(hidden(format!("HTTP {}: {message}", status.as_u16())));
        }
        serde_json::from_str(&text).map_err(|_| "the service did not answer with JSON".to_string())
    }
}
