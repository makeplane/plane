//! Opens what Django sealed with `plane.license.utils.encryption`: Fernet, with the key
//! derived from SECRET_KEY by PBKDF2-SHA256.

use base64::Engine;
use base64::engine::general_purpose::URL_SAFE;
use fernet::Fernet;
use sha2::Sha256;

#[derive(Clone)]
pub struct Secrets(Fernet);

impl Secrets {
    pub fn new(secret_key: &str) -> Option<Self> {
        let mut key = [0u8; 32];
        pbkdf2::pbkdf2_hmac::<Sha256>(secret_key.as_bytes(), b"salt", 100_000, &mut key);
        Fernet::new(&URL_SAFE.encode(key)).map(Self)
    }

    pub fn open(&self, sealed: &str) -> Option<String> {
        self.0.decrypt(sealed).ok().and_then(|plain| String::from_utf8(plain).ok())
    }
}
