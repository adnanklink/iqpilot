from unittest.mock import Mock, call

from iqpilot.cereal import log
from iqpilot.system.hardware import audi_lock_monitor


def packet(ms, pulse=0, address=0x366, bus=0, valid=True):
  return log.Event.new_message(logMonoTime=ms * 1_000_000, valid=valid,
                               can=[{"src": bus, "address": address, "dat": bytes([0, pulse << 4]) + bytes(6)}])


def test_parked_lock_unlock_lock(monkeypatch):
  params = Mock()
  monitor = audi_lock_monitor.AudiLockMonitor(params)
  # Replay the pulse timings from the S3 capture relative to 21:42:18.989 UTC.
  monkeypatch.setattr(audi_lock_monitor.time, "clock_gettime_ns", lambda clock: 220_000_000_000)
  monkeypatch.setattr(audi_lock_monitor.time, "time_ns", lambda: 1_796_161_338_989_000_000 + 220_000_000_000)
  events = iter([packet(999), packet(169415, 2), packet(169715, 2), packet(170014),
                 packet(198664, 1), packet(199864), packet(209575, 2), packet(210174),
                 packet(218075, address=0x3DB), None])
  subscribe = Mock()
  monkeypatch.setattr(audi_lock_monitor.messaging, "sub_sock", subscribe)
  monkeypatch.setattr(audi_lock_monitor.messaging, "recv_one_or_none", lambda sock: next(events, None))
  monitor.update(False)
  subscribe.assert_not_called()
  monitor.update(True)
  monitor.update(True)  # car asleep
  monitor.update(False)
  subscribe.assert_called_once_with("can", conflate=False)
  assert params.put_nonblocking.call_args_list == [
    call("AudiLastLockSignal", "lock signal at 2026-12-01 21:45:08 UTC"),
    call("AudiLastLockSignal", "unlock signal at 2026-12-01 21:45:37 UTC"),
    call("AudiLastLockSignal", "lock signal at 2026-12-01 21:45:48 UTC"),
  ]


def test_ignores_unrelated_and_ambiguous_frames(monkeypatch):
  params = Mock()
  monitor = audi_lock_monitor.AudiLockMonitor(params)
  events = iter([packet(1, 2, valid=False), packet(2, 2, bus=1), packet(3, 2, bus=128),
                 packet(4, 1, address=0x3DB), packet(5, 3), packet(6), None])
  monkeypatch.setattr(audi_lock_monitor.messaging, "sub_sock", Mock())
  monkeypatch.setattr(audi_lock_monitor.messaging, "recv_one_or_none", lambda sock: next(events))
  monitor.update(True)
  params.put_nonblocking.assert_not_called()
