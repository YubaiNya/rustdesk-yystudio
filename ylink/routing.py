"""Keep direct attempts ahead of authenticated relay fallback."""
import json
from pathlib import Path

def apply(root, replace, after, profile):
    c = "src/client.rs"
    r = "src/rendezvous_mediator.rs"
    template = Path(__file__).with_name("route.rs").read_text(encoding='utf8')
    code = template.replace("@@YL_ID@@",json.dumps(profile["id"])).replace("@@YL_KEY@@",json.dumps(profile["key"]))
    (root/"src/client").mkdir(exist_ok=True)
    (root/"src/client/ylink_route.rs").write_text(code,encoding="utf8",newline="\n")
    after(c, "pub struct Client;", "\npub(crate) mod ylink_route;")
    after(r, '        log::info!("start rendezvous mediator of {}", host);',
          '\n        crate::client::ylink_route::warm(&host);')
    replace(r, "            relay_server = provided_by_rendezvous_server;",
            "            relay_server = crate::client::ylink_route::offer(&self.host, provided_by_rendezvous_server);")
    line = '        log::info!("peer address: {}, timeout: {}", peer, connect_timeout);'
    replace(c, line, """        let ylink_path = !signed_id_pk.is_empty()
            && !interface.is_force_relay()
            && conn_type == ConnType::DEFAULT_CONN
            && ylink_route::supported(rendezvous_server, key, relay_server);
        if ylink_path && allow_tcp_punch && udp_socket_nat.is_none() && udp_socket_v6.is_none() {
            connect_timeout = crate::ylink::punch_budget(connect_timeout, punch_time_used, direct_failures > 0);
        }
""" + line)
    replace(c, """                    let conn = fut.await?;
                    Ok((conn, None, "TCP", true))""", """                    // A fast refusal can precede the remote listen socket. One
                    // retry on the identical tuple, inside the original budget.
                    let conn = match fut.await {
                        Err(_) if ylink_path && start.elapsed() < Duration::from_millis(180) => {
                            tokio::time::sleep(Duration::from_millis(65)).await;
                            let remaining = connect_timeout.saturating_sub(start.elapsed().as_millis() as u64);
                            connect_tcp_local(peer, Some(local_addr), remaining.max(1)).await?
                        }
                        result => result?,
                    };
                    Ok((conn, None, "TCP", true))""")
    replace(c,"""        let res = Self::secure_connection(peer_id, signed_id_pk.clone(), key, &mut conn).await;""",
            """        let ylink_tcp = ylink_path && direct && typ == "TCP";
        let res = if ylink_tcp {
            // A local TCP proxy may complete connect() without a remote peer.
            // Require a fresh authenticated stream before sending any login.
            let budget = punch_time_used.saturating_mul(2).saturating_add(480).clamp(900, 2300);
            match tokio::time::timeout(Duration::from_millis(budget),
                Self::secure_connection(peer_id, signed_id_pk.clone(), key, &mut conn)).await {
                Ok(Ok(Some(pk))) if conn.is_secured() => Ok(Some(pk)),
                Ok(Ok(_)) => Err(anyhow!("unauthenticated direct stream")),
                Ok(Err(e)) => Err(e),
                Err(_) => Err(anyhow!("direct handshake timed out")),
            }
        } else {
            Self::secure_connection(peer_id, signed_id_pk.clone(), key, &mut conn).await
        };""")
    replace(c,'Err(e) if typ == "WebRTC" && !relay_server.is_empty() => {',
            'Err(e) if (typ == "WebRTC" || ylink_tcp) && !relay_server.is_empty() => {')
    replace(c,'''                log::warn!("WebRTC secure handshake failed ({}), falling back to relay", e);''',
            '''                log::warn!("{} secure handshake failed ({}), falling back to relay", typ, e);
                drop(conn);''')
    replace(c,'''                            Ok(pk) => {
                                conn = relay_conn;''','''                            Ok(pk) => {
                                if ylink_tcp && (!relay_conn.is_secured() || pk.is_none()) {
                                    interface.update_direct(Some(false));
                                    bail!("YLink expected an authenticated relay");
                                }
                                conn = relay_conn;''')
    replace(c,'''                            "WebRTC secure failed ({}); relay fallback also failed: {}",
                            e,''','''                            "{} secure failed ({}); relay fallback also failed: {}",
                            typ, e,''')

    replace(c,"""        'punch_attempts: for i in 1..=3 {""","""        let ylink_signal = conn_type == ConnType::DEFAULT_CONN
            && !carries_offer && !legacy_secure && udp_nat_port == 0
            && ylink_route::our_service(&rendezvous_server, &key);
        'punch_attempts: for i in 1..=3 {""")
    replace(c,"""            let attempt_deadline = Instant::now() + Duration::from_millis((i * 3000) as u64);""",
            """            let attempt_deadline = Instant::now()
                + Duration::from_millis(crate::ylink::signal_wait(i as u64, ylink_signal));""")
