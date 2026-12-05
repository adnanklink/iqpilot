import time
from datetime import datetime, timezone

import iqpilot.cereal.messaging as messaging
from iqpilot.common.params import Params


class AudiLockMonitor:
  def __init__(self, params: Params):
    self.params = params
    self.sock = None
    self.previous_pulse = 0

  def update(self, enabled: bool) -> None:
    if not enabled:
      self.sock = None
      self.previous_pulse = 0
      return
    if self.sock is None:
      self.sock = messaging.sub_sock("can", conflate=False)

    # Bound the work per hardwared tick, even if the publisher has built up a backlog.
    for _ in range(100):
      event = messaging.recv_one_or_none(self.sock)
      if event is None:
        break
      if event.valid:
        self.observe(event)

  def observe(self, event) -> None:
    for frame in event.can:
      if frame.src != 0 or frame.address != 0x366 or len(frame.dat) != 8:
        continue
      # Blinkmodi_02 bits 12/13 pulse on exterior unlock/lock in the S3 capture.
      pulse = (frame.dat[1] >> 4) & 3
      rising = pulse & ~self.previous_pulse
      self.previous_pulse = pulse
      if pulse not in (1, 2) or not rising:
        continue
      signal = "unlock" if pulse == 1 else "lock"
      # pandad timestamps CAN batches using CLOCK_BOOTTIME, including time spent suspended.
      age_ns = time.clock_gettime_ns(time.CLOCK_BOOTTIME) - event.logMonoTime
      observed = datetime.fromtimestamp((time.time_ns() - age_ns) / 1e9, timezone.utc)
      self.params.put_nonblocking("AudiLastLockSignal", f"{signal} signal at {observed:%Y-%m-%d %H:%M:%S} UTC")
