//! Online, account-scoped authorization. All errors fall back to interactive login.
use hbb_common::{
    config::{Config, LocalConfig},
    get_time,
    sodiumoxide::crypto::{hash::sha256, sign},
};
use serde_json::{json, Value};
use std::time::Duration;

const API: &str = "https://desk.yystudio.com.cn";
const SIGNAL: &str = "desk.yystudio.com.cn:21116";
const BINDING: &str = "yy-account-session";
fn ours() -> bool {
    Config::get_option("api-server").trim_end_matches('/') == API
        && Config::get_option("custom-rendezvous-server") == SIGNAL
        && Config::get_option("key") == @@PUBLIC_KEY@@
}
/// RD-API-Server credentials have one audience: the HTTPS API. Our standalone
/// OSS rendezvous does not issue or consume account sessions.
pub fn signal_token() -> String {
    if Config::get_option("api-server").trim_end_matches('/') == API
        || Config::get_option("custom-rendezvous-server") == SIGNAL
    {
        String::new()
    } else {
        LocalConfig::get_option("access_token")
    }
}
fn digest(s: &str) -> String {
    crate::encode64(sha256::hash(s.as_bytes()).0)
}
fn proof(op: &str, other: &str, nonce: &str, subject: &str) -> Option<Value> {
    if !ours() || subject.is_empty() { return None; }
    let id = Config::get_id();
    if !valid_id(&id) { return None; }
    let time = (get_time() / 1000).to_string();
    let keys = Config::get_key_pair();
    let secret = sign::SecretKey::from_slice(&keys.0)?;
    let bytes = format!("YYStudio/1\n{op}\n{id}\n{other}\n{nonce}\n{time}\n{subject}");
    let signature = sign::sign_detached(bytes.as_bytes(), &secret);
    Some(json!({"id":id, "other":other, "nonce":nonce, "time":time,
        "pk":crate::encode64(keys.1),"signature":crate::encode64(signature.to_bytes())}))
}
fn valid_id(id: &str) -> bool {
    (6..=16).contains(&id.len()) && id.bytes().all(|c| c.is_ascii_digit())
}
pub fn enrollment() -> String {
    let token = LocalConfig::get_option("access_token");
    if token.is_empty() || crate::ui_interface::get_api_server().trim_end_matches('/') != API {
        return String::new();
    }
    proof("enroll", "", "", &digest(&token))
        .map(|v| v.to_string()).unwrap_or_default()
}
async fn post(op: &str, data: Value, token: Option<&str>) -> Option<Value> {
    let client = reqwest::Client::builder()
        .use_rustls_tls()
        .https_only(true)
        .redirect(reqwest::redirect::Policy::none())
        .timeout(Duration::from_secs(5))
        .build().ok()?;
    let mut request = client.post(format!("{API}/api/yy/v1/{op}")).json(&data);
    if let Some(t) = token { request = request.bearer_auth(t); }
    let response = request.send().await.ok()?;
    if response.status() != reqwest::StatusCode::OK { return None; }
    response.json().await.ok()
}
pub async fn ticket(target: String, challenge: &[u8]) -> Option<Vec<u8>> {
    if challenge.len() != 32 || !valid_id(&target) || target == Config::get_id() { return None; }
    let token = LocalConfig::get_option("access_token");
    if token.is_empty() { return None; }
    let data = proof("issue", &target, &crate::encode64(challenge), &digest(&token))?;
    let result = post("issue", data, Some(&token)).await?;
    if token != LocalConfig::get_option("access_token") { return None; }
    let ticket = crate::decode64(result.get("ticket")?.as_str()?).ok()?;
    (ticket.len() == 32).then_some(ticket)
}
#[cfg(not(target_os = "ios"))]
fn binding() -> Option<String> {
    use hbb_common::password_security as password;
    let value = Config::get_option(BINDING);
    if value.len() != 64 || !value.bytes().all(|x| x.is_ascii_hexdigit())
        || !ours() || !Config::get_key_confirmed()
        || !password::permanent_enabled() || !Config::has_permanent_password()
        || password::approve_mode() != password::ApproveMode::Password
        || Config::get_option("allow-hide-cm") == "Y"
    { return None; }
    Some(value)
}
#[cfg(not(target_os = "ios"))]
pub fn challenge() -> Vec<u8> {
    if binding().is_some() { hbb_common::sodiumoxide::randombytes::randombytes(32) } else { Vec::new() }
}
#[cfg(not(target_os = "ios"))]
pub async fn redeem(caller: &str, challenge: &[u8], ticket: &[u8]) -> Option<()> {
    if !valid_id(caller) || ticket.len()!=32 || challenge.len()!=32 { return None; }
    let handle = binding()?;
    let encoded = crate::encode64(ticket);
    let subject = format!("{handle}:{}",digest(&encoded));
    let mut data = proof("redeem", caller, &crate::encode64(challenge), &subject)?;
    data["ticket"] = json!(encoded);
    data["handle"] = json!(handle);
    let result = post("redeem",data,None).await?;
    if result.get("allowed")?.as_bool()? && binding()? == handle { Some(()) } else { None }
}
