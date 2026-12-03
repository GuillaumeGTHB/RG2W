"""Tiny test harness shared by the test scripts (no third-party dependency)."""
import sys
import traceback


class Checker:
    def __init__(self, title):
        self.title = title
        self.ok = 0
        self.fail = 0

    def check(self, cond, msg):
        if cond:
            self.ok += 1
        else:
            self.fail += 1
            print('  ECHEC : %s' % msg)
        return bool(cond)

    def eq(self, got, want, msg):
        good = got == want
        if not good:
            print('  ECHEC : %s\n    obtenu  : %r\n    attendu : %r' % (msg, got, want))
            self.fail += 1
        else:
            self.ok += 1
        return good

    def contains(self, text, part, msg):
        good = part in text
        if not good:
            print('  ECHEC : %s\n    « %s » absent de : %r' % (msg, part, text[-400:]))
            self.fail += 1
        else:
            self.ok += 1
        return good

    def lacks(self, text, part, msg):
        good = part not in text
        if not good:
            print('  ECHEC : %s\n    « %s » ne devrait pas être présent' % (msg, part))
            self.fail += 1
        else:
            self.ok += 1
        return good

    def run(self, fn):
        """Run a test function; an exception counts as one failure."""
        try:
            fn(self)
        except Exception:                       # noqa: BLE001  (report, keep going)
            self.fail += 1
            print('  EXCEPTION dans %s :' % getattr(fn, '__name__', fn))
            traceback.print_exc()

    def done(self):
        print('CHECKS %d %d' % (self.ok, self.fail))
        sys.exit(1 if self.fail else 0)
