"""The per-host gate must be atomic: N workers on one host are spaced, different hosts are not."""
import threading
import time
import unittest

from vc_engine import fetch


class HostSlotTest(unittest.TestCase):
    def tearDown(self):
        fetch.set_host_delay(2.0)

    def test_concurrent_workers_are_spaced_on_one_host(self):
        fetch.set_host_delay(0.3)
        stamps: list[float] = []
        lock = threading.Lock()

        def worker():
            fetch._host_slot("same-host.test")
            with lock:
                stamps.append(time.monotonic())

        threads = [threading.Thread(target=worker) for _ in range(4)]
        t0 = time.monotonic()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        stamps.sort()
        gaps = [b - a for a, b in zip(stamps, stamps[1:])]
        self.assertGreaterEqual(min(gaps), 0.25, f"gaps too small: {gaps}")
        self.assertGreaterEqual(time.monotonic() - t0, 0.9)

    def test_different_hosts_do_not_wait(self):
        fetch.set_host_delay(2.0)
        t0 = time.monotonic()
        for host in ("a.test", "b.test", "c.test"):
            fetch._host_slot(host)
        self.assertLess(time.monotonic() - t0, 0.2)


if __name__ == "__main__":
    unittest.main()
