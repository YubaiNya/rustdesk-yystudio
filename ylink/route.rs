//! Measure the controlled device's leg of each YLink relay path.
//! Use only the compiled YLink service and never dial a user-provided probe target.
use super::*;
use std::sync::OnceLock;

const ID_SERVER: &str = @@YL_ID@@;
const PUBLIC_KEY: &str = @@YL_KEY@@;
const RELAYS: [&str; 2] = ["101.43.113.228:21117", "38.189.54.211:21117"];

pub(super) fn our_service(host: &str, key: &str) -> bool {
    key == PUBLIC_KEY
        && check_port(host, RENDEZVOUS_PORT) == ID_SERVER
        && check_port(&Config::get_option("custom-rendezvous-server"), RENDEZVOUS_PORT) == ID_SERVER
        && !Config::is_proxy()
        && !use_ws()
        && Config::get_option("relay-server").is_empty()
}

pub(super) fn supported(host: &str, key: &str, relay: &str) -> bool {
    let address = check_port(relay, RELAY_PORT);
    RELAYS.contains(&address.as_str()) && our_service(host, key)
}

#[derive(Default)]
struct Measurements {
    started: Option<Instant>,
    selected: Option<(Instant, usize)>,
}

fn measurements() -> &'static Mutex<Measurements> {
    static STATE: OnceLock<Mutex<Measurements>> = OnceLock::new();
    STATE.get_or_init(Default::default)
}

/// This is an ordinary short-lived hbbr pair with a fresh UUID, no account
/// session, no remote device ID and only synthetic, non-secret echo traffic.
/// A local proxy may report TCP success even when the far relay is unavailable.
async fn echo(address: &'static str) -> ResultType<u32> {
    let uuid = Uuid::new_v4().to_string();
    let half = || Client::create_relay(
        "", uuid.clone(), address.to_owned(), PUBLIC_KEY, ConnType::DEFAULT_CONN, true
    );
    let (mut a, mut b) = tokio::try_join!(half(), half())?;
    let mut samples = [0u32; 3];
    // Warm-up includes pairing. Time the next three frames, taking the median.
    for n in 0..=3 {
        let mut ping = Message::new();
        ping.set_test_delay(TestDelay { time: rand::random::<i64>(), ..Default::default() });
        let expected = ping.write_to_bytes()?;
        let start = Instant::now();
        a.send(&ping).await?;
        let data = b.next().await.ok_or_else(|| anyhow!("no relay echo"))??;
        if &data[..] != expected.as_slice() {
            bail!("unexpected relay echo");
        }
        if n > 0 {
            samples[n-1] = start.elapsed().as_millis().min(u32::MAX as u128) as u32;
        }
    }
    samples.sort_unstable();
    Ok(samples[1])
}

async fn measure(address: &'static str) -> Option<u32> {
    tokio::time::timeout(Duration::from_millis(2600), echo(address)).await.ok()?.ok()
}

/// Once at service registration, then demand-driven and throttled. No periodic
/// task. Never wait for a measurement before starting a direct connection.
pub(crate) fn warm(host: &str) {
    if !our_service(host, &Config::get_option("key")) {
        return;
    }
    {
        let mut cache = measurements().lock().unwrap();
        let ttl = if cache.selected.is_some() {300} else {60};
        if cache.started.is_some_and(|t| t.elapsed() < Duration::from_secs(ttl)) {
            return;
        }
        cache.started = Some(Instant::now());
    }
    tokio::spawn(async {
        let (a,b) = tokio::join!(measure(RELAYS[0]), measure(RELAYS[1]));
        let mut cache = measurements().lock().unwrap();
        let old = cache.selected.map(|(_, i)|i);
        let best = crate::ylink::best_relay(a, b, old);
        cache.selected = best.map(|i| (Instant::now(), i));
        log::info!("YLink relay sample A={:?} B={:?} selected={:?}", a, b, best);
    });
}

/// The host sends this single offer in the normal hbbs response. The controller
/// must still use the offered relay, and check_relay_request stays mandatory.
pub(crate) fn offer(host: &str, supplied: String) -> String {
    if !supported(host, &Config::get_option("key"), &supplied) {
        return supplied;
    }
    warm(host);
    let cache = measurements().lock().unwrap();
    match cache.selected {
        Some((at, i)) if at.elapsed() < Duration::from_secs(360) => RELAYS[i].to_owned(),
        _ => supplied,
    }
}
