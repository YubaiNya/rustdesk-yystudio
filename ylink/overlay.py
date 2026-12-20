"""Version-checked source transformations for the YLink client."""
from pathlib import Path
import json
import runpy

HERE = Path(__file__).resolve().parent


def apply(root, edit, profile):
    def contents(name):
        return (HERE/name).read_text(encoding="utf-8")
    def replace(path, before, after):
        edit(path, before, after, 1)
    def after(path, before, suffix):
        replace(path, before, before+suffix)

    after("src/lib.rs", "mod yy_account;", "\nmod ylink;")
    (root/"src/ylink.rs").write_text(contents("transport.rs"),encoding="utf-8",newline="\n")
    client = "src/client.rs"
    conn = "src/server/connection.rs"
    io = "src/client/io_loop.rs"
    ui = "src/ui_session_interface.rs"
    proto = "libs/base/protos/message.proto"

    # Opt-in per round. No extra messages for web, camera, file transfer,
    # terminal, legacy, or unencrypted sessions. Reuse the native receipt.
    after(proto, "  bytes yy_ticket = 20;", "\n  bool ylink_frame_ack = 1001;")
    after(proto, "  WindowsSessions windows_sessions = 13;", "\n  bool ylink_frame_ack = 1001;")
    after(proto, "message Misc {", "\n  uint32 ylink_decode_queue = 1001;")
    after(client, "        let mut lr = LoginRequest {", """
            ylink_frame_ack: self.conn_type == ConnType::DEFAULT_CONN,""")
    after(conn, "    video_ack_required: bool,", "\n    ylink_flow: crate::ylink::FrameWindow,")
    after(conn, "            video_ack_required: false,", "\n            ylink_flow: Default::default(),")
    replace(conn, "        let mut pi = PeerInfo {", """        let ylink_ack = self.lr.ylink_frame_ack && self.stream.is_secured()
            && self.lr.union.is_none() && !self.video_ack_required;
        self.ylink_flow.start(ylink_ack);
        if ylink_ack {
            log::info!("YLink frame window active");
        }
        let mut pi = PeerInfo {
            ylink_frame_ack: ylink_ack,""")
    replace(conn, """                Some((instant, value)) = rx_video.recv() => {
                    if !conn.video_ack_required {
                        if let Some(message::Union::VideoFrame(vf)) = &value.union {
                            video_service::notify_video_frame_fetched(vf.display as usize, id, Some(instant.into()));
                        }
                    }
                    if let Err(err) = conn.stream.send(&value as &Message).await {
                        conn.on_close(&err.to_string(), false).await;
                        break;
                    }
                },""", """                Some((instant, value)) = rx_video.recv(), if conn.ylink_flow.ready() => {
                    let sent = std::time::Instant::now();
                    if let Err(err) = conn.stream.send(&value as &Message).await {
                        conn.on_close(&err.to_string(), false).await;
                        break;
                    }
                    if !conn.video_ack_required {
                        if let Some(message::Union::VideoFrame(vf)) = &value.union {
                            // Pace the existing capture-side wait. Never remove compressed
                            // inter-frames, and don't block input on a receipt.
                            conn.ylink_flow.sent(sent);
                            video_service::notify_video_frame_fetched(vf.display as usize, id, Some(instant.into()));
                        }
                    }
                },""")
    after(conn, "                _ = test_delay_timer.tick() => {",
          "\n                    conn.ylink_flow.tick(std::time::Instant::now());")
    replace(conn, """                    Some(misc::Union::VideoReceived(_)) => {
                        video_service::notify_video_frame_fetched_by_conn_id(
                            self.inner.id,
                            Some(Instant::now().into()),
                        );
                    }""", """                    Some(misc::Union::VideoReceived(_)) => {
                        if self.ylink_flow.active() {
                            let fps = video_service::VIDEO_QOS.lock().unwrap().fps();
                            self.ylink_flow.received(std::time::Instant::now(), misc.ylink_decode_queue, fps);
                        } else if self.video_ack_required {
                            video_service::notify_video_frame_fetched_by_conn_id(
                                self.inner.id,
                                Some(Instant::now().into()),
                            );
                        }
                    }""")
    after(io,"    first_frame: bool,","\n    ylink_ack: bool,")
    after(io,"            first_frame: false,","\n            ylink_ack: false,")
    after(io,"                    Some(login_response::Union::PeerInfo(pi)) => {", """
                        self.ylink_ack = pi.ylink_frame_ack && peer.is_secured() && self.handler.is_default();""")
    after(io,"""                            thread.video_sender.send(MediaData::VideoQueue).ok();
                        }
                    }""", """
                    if self.ylink_ack {
                        let depth = thread.video_queue.read().unwrap().len();
                        let mut misc = Misc::new();
                        misc.set_video_received(true);
                        misc.ylink_decode_queue = depth.saturating_sub(1) as u32;
                        let mut ack = Message::new();
                        ack.set_misc(misc);
                        if peer.send(&ack).await.is_err() {
                            return false;
                        }
                    }""")

    # No decoder state is dropped just to catch up. Recording stays upstream.
    after(client,"        let mut skip_beginning = 0;", "\n        let mut ylink_last_present = None;")
    callback="""                                    video_callback(
                                        display,
                                        &mut handler.rgb,
                                        handler.texture.texture,
                                        pixelbuffer,
                                    );"""
    replace(client,callback,"""                                    let now = std::time::Instant::now();
                                    let queued = video_queue.read().unwrap().len();
                                    if format_changed || crate::ylink::present(ylink_last_present, now, queued) {
                                        ylink_last_present = Some(now);
                                        video_callback(
                                            display,
                                            &mut handler.rgb,
                                            handler.texture.texture,
                                            pixelbuffer,
                                        );
                                    }""")
    replace(io, "len > std::cmp::max(1, decode_fps / 2)", "len > std::cmp::max(2, decode_fps / 7)")
    replace(io, "if should_decrease && limited_fps < max_queue_len {\n                auto_fps = limited_fps / 2;",
            """if should_decrease && max_queue_len > (limited_fps / 7).max(2) {
                auto_fps = (limited_fps * 2 / 3).min(last_auto_fps.unwrap_or(limited_fps));""")

    # Drop only redundant pending hover coordinates. Deliver a barrier in order,
    # even if the next event is a button, modifier, clipboard, or close request.
    after(io,"                let mut peer_gone = false;","\n                let mut ylink_hover = crate::ylink::Hover::default();")
    replace(io, """                            if let Some(d) = d {
                                if !self.handle_msg_from_ui(d, &mut peer).await {
                                    break;
                                }
                            }""", """                            let Some(d) = d else { break; };
                            let (latest, barrier) = ylink_hover.drain(
                                d,
                                || self.receiver.try_recv().ok(),
                                |event| match event {
                                    Data::Message(msg) => match &msg.union {
                                        Some(message::Union::MouseEvent(m)) => Some((m.mask, !m.modifiers.is_empty())),
                                        _ => None,
                                    },
                                    _ => None,
                                },
                            );
                            if !self.handle_msg_from_ui(latest, &mut peer).await {
                                break;
                            }
                            if let Some(next) = barrier {
                                if !self.handle_msg_from_ui(next, &mut peer).await {
                                    break;
                                }
                            }""")

    # Cancel an unfinished connection immediately, without consuming unrelated
    # input or bypassing the normal close frame on an established connection.
    after(ui,"pub struct ConnectionRoundState {", "\n    pub(crate) ylink_cancel: Arc<tokio::sync::Notify>,")
    after(ui,"            round: 0,", "\n            ylink_cancel: Default::default(),")
    after(ui,"    pub fn new_round(&mut self) -> u32 {", """
        self.ylink_cancel.notify_one();
        self.ylink_cancel = Default::default();""")
    after(ui,"    pub fn close(&self) {", """
        self.connection_round_state.lock().unwrap().ylink_cancel.notify_one();""")
    replace(io,"""        match Client::start(
            &self.handler.get_id(),
            key,
            token,
            conn_type,
            self.handler.clone(),
        )
        .await
        {""","""        let ylink_cancel = {
            let state = self.handler.connection_round_state.lock().unwrap();
            if state.is_round_gt(round) {
                return;
            }
            state.ylink_cancel.clone()
        };
        let peer_id = self.handler.get_id();
        let connection = tokio::select! {
            biased;
            _ = ylink_cancel.notified() => {
                self.handle_disconnected(round);
                return;
            }
            connected = Client::start(&peer_id, key, token, conn_type, self.handler.clone()) => connected,
        };
        match connection {""")

    # /r and reconnect-via-relay apply to the current round only. Retain all
    # explicit user preferences, including those saved in earlier releases.
    replace(client,"""        // peer_relay only — see `initialize`: neither the proxy nor the WebSocket transport is a
        // fact about this peer, and writing one here makes it permanent.
        if self.peer_relay {
            config
                .options
                .insert("force-always-relay".to_owned(), "Y".to_owned());
        }""","""        // Only the explicit peer settings UI writes force-always-relay.""")
    replace(client, "The peer-scoped part of it, and the only part that may be written back to the peer.",
            "The peer-scoped part of the current attempt, including a one-off /r.")
    replace(ui, """            // An explicit retry-via-relay is a decision about this peer, not transport
            // necessity: Relay-only ICE for this round like any force-always-relay session,
            // and it is the one kind of relay that belongs in the peer's saved config.""",
            """            // The retry still enforces relay-only ICE for this round.""")

    for part in ("routing", "graphics", "branding"):
        runpy.run_path(str(HERE/(part+".py")))["apply"](root, replace, after, profile)
