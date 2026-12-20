#[path = "../transport.rs"]
mod transport;
use std::collections::VecDeque;
use std::time::{Duration, Instant};
use transport::*;

fn plus(t: Instant, ms: u64) -> Instant {
    t + Duration::from_millis(ms)
}

#[test]
fn legacy_sessions_never_require_receipts() {
    let mut flow = FrameWindow::default();
    let t = Instant::now();
    for _ in 0..500 {
        assert!(flow.ready());
        flow.sent(t);
    }
    assert!(!flow.active());
    assert!(!flow.received(plus(t, 1), 0, 30));
}

#[test]
fn native_stream_stops_capturing_ahead_when_path_saturates() {
    let mut flow = FrameWindow::default();
    let t = Instant::now();
    flow.start(true);
    flow.sent(t);
    assert!(flow.ready());
    flow.sent(plus(t, 34));
    assert!(!flow.ready());
    assert!(flow.received(plus(t, 60), 0, 30));
    assert!(flow.ready());
    flow.sent(plus(t, 68));
    assert!(flow.received(plus(t, 230), 0, 30));
    assert!(!flow.ready(), "shrink to one on a delay spike");
    flow.received(plus(t, 320), 0, 30);
    assert!(flow.ready());
    assert!(!flow.received(plus(t, 321), 0, 30), "extra receipts don't add credit");
}

#[test]
fn accounts_for_path_latency_without_drifting_into_a_second_of_queue() {
    let mut f=FrameWindow::default();
    f.start(true);
    let mut t=Instant::now();
    for _ in 0..10 {
        f.sent(t);
        t=plus(t, 130);
        f.received(t,0,30);
    }
    let mut ahead=0;
    while f.ready() && ahead<200 { f.sent(t); ahead+=1; }
    assert!((4..=6).contains(&ahead));
    for _ in 0..ahead { assert!(f.received(plus(t,140),5,30)); }
    f.sent(plus(t,150));
    assert!(!f.ready(),"decode queue is already behind");
    f.tick(plus(t,800));
    assert!(!f.ready());
    f.tick(plus(t,3400));
    assert!(f.ready(), "a stalled or incompatible receiver can't trap the capture worker");
    assert!(!f.active());
}

#[test]
fn congestion_simulation_bounds_tail_delay_without_dropping_reference_frames() {
    // 30 Hz source, unthrottled serialization would build a multi-second lag.
    let mut f=FrameWindow::default();
    let t=Instant::now();
    f.start(true);
    let mut acks = VecDeque::new();
    let mut wire=0;
    let mut ages=Vec::new();
    let mut shown=0;
    for now in (0..6000u64).step_by(5) {
        let at=plus(t,now);
        while acks.front().is_some_and(|(due,_)| *due<=now) {
            let (_,seq)=acks.pop_front().unwrap();
            assert_eq!(seq,shown);
            shown+=1;
            assert!(f.received(at,0,30));
        }
        if now%35==0 && f.ready() {
            wire=wire.max(now)+if (1500..4000).contains(&now){82}else{11};
            f.sent(at);
            acks.push_back((wire+60,ages.len()));
            ages.push(wire+30-now);
        }
    }
    assert!(shown>85);
    assert!(ages.into_iter().max().unwrap()<=300);
}

#[test]
fn newest_backlogged_frame_is_presented_and_catchup_is_rate_limited() {
    let t=Instant::now();
    assert!(present(None,t,12));
    assert!(!present(Some(t),plus(t,6),9));
    assert!(present(Some(t),plus(t,46),9));
    assert!(present(Some(t),plus(t,6),0));
}

#[derive(Debug,PartialEq,Clone,Copy)]
enum Ui { Mouse(i32, bool, i32), Key, Close }
fn kind(e:&Ui)->Option<(i32,bool)> {
    if let Ui::Mouse(mask,m,_) = *e {Some((mask,m))}else{None}
}
fn delivered(v:Vec<Ui>)->Vec<Ui> {
    let mut cursor=Hover::default();
    let mut events=v.into_iter();
    let mut out=vec![];
    while let Some(event)=events.next() {
        let (current,after)=cursor.drain(event,||events.next(),kind);
        out.push(current);
        if let Some(e)=after {out.push(e);}
    }
    out
}
#[test]
fn only_pending_unmodified_absolute_hovers_can_merge() {
    use Ui::*;
    let m=|x| Mouse(0,false,x);
    let down=Mouse(9,false,0);
    let up=Mouse(10,false,0);
    let wheel=Mouse(3,false,5);
    let rel=Mouse(5,false,6);
    let modified=Mouse(0,true,7);
    assert_eq!(delivered(vec![m(1),m(2),m(3),down,m(4),m(5),up,m(6),m(7),wheel,
        rel,rel,modified,modified,Key,m(9),Close]),
        vec![m(3),down,m(4),m(5),up,m(7),wheel,rel,rel,modified,modified,Key,m(9),Close]);
    assert_eq!(delivered(vec![m(4)]),vec![m(4)]);
    let burst=delivered((0..500).map(m).collect());
    assert!(burst.len()>1 && burst.len()<100);
    assert_eq!(burst.last(),Some(&m(499)));
}

#[test]
fn tcp_budget_keeps_direct_attempts_and_backs_off_after_failed_punch() {
    assert_eq!(punch_budget(12000,30,false),1800);
    assert_eq!(punch_budget(12000,30,true),1100);
    assert_eq!(punch_budget(1000,30,false),1000);
    assert_eq!(punch_budget(12000,650,false),3200);
    assert_eq!(punch_budget(12000,u64::MAX,false),3200);
}

#[test]
fn relay_choice_uses_measured_path_and_never_manufactures_a_result() {
    assert_eq!(best_relay(Some(38),Some(187),None),Some(0));
    assert_eq!(best_relay(Some(44),Some(36),Some(0)),Some(0));
    assert_eq!(best_relay(Some(205),Some(45),Some(0)),Some(1));
    assert_eq!(best_relay(None,Some(231),Some(0)),Some(1));
    assert_eq!(best_relay(Some(231),None,Some(1)),Some(0));
    assert_eq!(best_relay(None,None,Some(0)),None);
}

#[test]
fn only_the_pinned_desktop_path_uses_shorter_early_signalling_deadlines() {
    let deadlines = |eligible| (1..=3).map(|i| signal_wait(i,eligible)).collect::<Vec<_>>();
    assert_eq!(deadlines(false), vec![3000,6000,9000]);
    assert_eq!(deadlines(true), vec![1200,2400,9000]);
}
