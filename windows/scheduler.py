"""Scheduling decisions independent of GUI and network; no implicit resume."""
class Scheduler:
    def __init__(self):
        self.ip = ''
        self.deadline = 0
        self.failures = 0

    def due(self, now, ip, preferences, busy):
        if ip != self.ip:
            self.ip, self.deadline, self.failures = ip, now + 3, 0
        p = preferences
        return bool(ip and not busy and p['enabled'] and not p['paused']
                    and p['configured'][p['profile']-1] and now >= self.deadline)

    def completed(self, now, failed=False):
        self.failures = min(self.failures + 1, 4) if failed else 0
        self.deadline = now + min(900, 60 * 2 ** self.failures)
