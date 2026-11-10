"""Pure KEY_POWER state machine (no Qt), so it can be unit-tested."""
KEY_POWER = 116
HOLD_S = 1.2
DEBOUNCE_S = 0.8


class PowerKeys:
    def __init__(self, hold=HOLD_S, debounce=DEBOUNCE_S):
        self.hold, self.debounce = hold, debounce
        self.reset()
        self.last_toggle = None

    def reset(self):
        self.pressed_at = None
        self.long = False

    def fire(self):
        """Long-press timer elapsed while held: returns 'menu'."""
        if self.pressed_at is None or self.long:
            return None
        self.long = True
        return 'menu'

    def feed(self, kind, code, value, ts):
        """Returns 'toggle' on a qualifying short press release, else None."""
        if kind == 0 and code == 3:  # SYN_DROPPED: events lost, state unknown
            self.reset()
            return None
        if kind != 1 or code != KEY_POWER:
            return None
        if value == 1 and self.pressed_at is None:
            self.pressed_at, self.long = ts, False
        elif value == 0 and self.pressed_at is not None:
            # A late timer must not turn a long press into a toggle.
            short = not self.long and ts - self.pressed_at < self.hold
            self.reset()
            if short and (self.last_toggle is None or ts - self.last_toggle >= self.debounce):
                self.last_toggle = ts
                return 'toggle'
        return None
