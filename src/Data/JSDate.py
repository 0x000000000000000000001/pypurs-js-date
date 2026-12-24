# pypurs: raw
import email.utils
import math
import re
import sys
import time
from datetime import UTC, datetime

_MS_PER_DAY = 86_400_000
_ISO_RE = re.compile(
    r"^([+-]?\d{4,6})(?:-(\d{2})(?:-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?(Z|[+-]\d{2}:?\d{2})?)?)?)?$"
)


def _days_from_civil(y: int, m: int, d: int) -> int:
    y -= 1 if m <= 2 else 0
    era = y // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def _civil_from_days(z: int) -> tuple[int, int, int]:
    z += 719468
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + (3 if mp < 10 else -9)
    y += 1 if m <= 2 else 0
    return y, m, d


def _utc_ms(y, m0, d, h, mi, s, ms):
    if any(
        isinstance(v, float) and (math.isnan(v) or math.isinf(v)) for v in (y, m0, d, h, mi, s, ms)
    ):
        return math.nan
    yi, m0i, di, hi, mii, si, msi = (int(y), int(m0), int(d), int(h), int(mi), int(s), int(ms))
    qm, rm = divmod(m0i, 12)
    days = _days_from_civil(yi + qm, rm + 1, 1) + (di - 1)
    total = float(days * _MS_PER_DAY + hi * 3_600_000 + mii * 60_000 + si * 1000 + msi)
    return math.nan if abs(total) > 8.64e15 else total


def _local_offset_ms(utc_ms: float) -> float:
    try:
        dt = datetime.fromtimestamp(utc_ms / 1000.0).astimezone()
        off = dt.utcoffset()
        return 0.0 if off is None else off.total_seconds() * 1000.0
    except (OverflowError, OSError, ValueError):
        return 0.0


def _parse_date_string(s: str) -> float:
    st = s.strip()
    m = _ISO_RE.match(st)
    if m:
        y = int(m.group(1))
        mo = int(m.group(2)) if m.group(2) else 1
        d = int(m.group(3)) if m.group(3) else 1
        h = int(m.group(4)) if m.group(4) else 0
        mi = int(m.group(5)) if m.group(5) else 0
        sec = int(m.group(6)) if m.group(6) else 0
        frac = m.group(7)
        ms = int((frac + "000")[:3]) if frac else 0
        tz = m.group(8)
        base = _utc_ms(y, mo - 1, d, h, mi, sec, ms)
        if math.isnan(base):
            return math.nan
        if tz is None:
            if m.group(4) is not None:
                return base - _local_offset_ms(base)
            return base
        if tz == "Z":
            return base
        sign = 1 if tz[0] == "+" else -1
        tz_digits = tz[1:].replace(":", "")
        off_min = int(tz_digits[:2]) * 60 + int(tz_digits[2:4])
        return base - sign * off_min * 60_000
    try:
        dt = email.utils.parsedate_to_datetime(st)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return float(int(dt.timestamp() * 1000.0))
    except Exception:
        return math.nan


class _JSDate:
    __slots__ = ("_ms",)
    _ps_tag = "Date"

    def __init__(self, ms: float):
        if math.isnan(ms) or math.isinf(ms) or abs(ms) > 8.64e15:
            self._ms = math.nan
        else:
            self._ms = float(int(math.trunc(ms)))

    def _utc_parts(self):
        if math.isnan(self._ms):
            return None
        total = int(self._ms)
        days, rem = divmod(total, _MS_PER_DAY)
        y, mo, d = _civil_from_days(days)
        h, rem = divmod(rem, 3_600_000)
        mi, rem = divmod(rem, 60_000)
        s, ms = divmod(rem, 1000)
        wday = (days + 4) % 7
        return (y, mo - 1, d, wday, h, mi, s, ms)

    def _local_parts(self):
        if math.isnan(self._ms):
            return None
        off = _local_offset_ms(self._ms)
        total = int(self._ms + off)
        days, rem = divmod(total, _MS_PER_DAY)
        y, mo, d = _civil_from_days(days)
        h, rem = divmod(rem, 3_600_000)
        mi, rem = divmod(rem, 60_000)
        s, ms = divmod(rem, 1000)
        wday = (days + 4) % 7
        return (y, mo - 1, d, wday, h, mi, s, ms)

    def getTime(self):
        return self._ms

    def getUTCFullYear(self):
        p = self._utc_parts()
        return math.nan if p is None else float(p[0])

    def getUTCMonth(self):
        p = self._utc_parts()
        return math.nan if p is None else float(p[1])

    def getUTCDate(self):
        p = self._utc_parts()
        return math.nan if p is None else float(p[2])

    def getUTCDay(self):
        p = self._utc_parts()
        return math.nan if p is None else float(p[3])

    def getUTCHours(self):
        p = self._utc_parts()
        return math.nan if p is None else float(p[4])

    def getUTCMinutes(self):
        p = self._utc_parts()
        return math.nan if p is None else float(p[5])

    def getUTCSeconds(self):
        p = self._utc_parts()
        return math.nan if p is None else float(p[6])

    def getUTCMilliseconds(self):
        p = self._utc_parts()
        return math.nan if p is None else float(p[7])

    def getFullYear(self):
        p = self._local_parts()
        return math.nan if p is None else float(p[0])

    def getMonth(self):
        p = self._local_parts()
        return math.nan if p is None else float(p[1])

    def getDate(self):
        p = self._local_parts()
        return math.nan if p is None else float(p[2])

    def getDay(self):
        p = self._local_parts()
        return math.nan if p is None else float(p[3])

    def getHours(self):
        p = self._local_parts()
        return math.nan if p is None else float(p[4])

    def getMinutes(self):
        p = self._local_parts()
        return math.nan if p is None else float(p[5])

    def getSeconds(self):
        p = self._local_parts()
        return math.nan if p is None else float(p[6])

    def getMilliseconds(self):
        p = self._local_parts()
        return math.nan if p is None else float(p[7])

    def getTimezoneOffset(self):
        if math.isnan(self._ms):
            return math.nan
        return -_local_offset_ms(self._ms) / 60_000.0

    def toISOString(self):
        p = self._utc_parts()
        if p is None:
            raise ValueError("Invalid time value")
        y, mo0, d, _w, h, mi, s, ms = p
        if 0 <= y <= 9999:
            ys = f"{y:04d}"
        elif y < 0:
            ys = f"-{-y:06d}"
        else:
            ys = f"+{y:06d}"
        return f"{ys}-{mo0 + 1:02d}-{d:02d}T{h:02d}:{mi:02d}:{s:02d}.{ms:03d}Z"

    def toUTCString(self):
        p = self._utc_parts()
        if p is None:
            return "Invalid Date"
        days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
        mons = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        y, mo0, d, w, h, mi, s, _ms = p
        return f"{days[w]}, {d:02d} {mons[mo0]} {y:04d} {h:02d}:{mi:02d}:{s:02d} GMT"

    def toDateString(self):
        p = self._local_parts()
        if p is None:
            return "Invalid Date"
        days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
        mons = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        y, mo0, d, w, *_ = p
        return f"{days[w]} {mons[mo0]} {d:02d} {y:04d}"

    def toTimeString(self):
        p = self._local_parts()
        if p is None:
            return "Invalid Date"
        _, _, _, _, h, mi, s, _ = p
        return f"{h:02d}:{mi:02d}:{s:02d} GMT"

    def toString(self):
        if math.isnan(self._ms):
            return "Invalid Date"
        return f"{self.toDateString()} {self.toTimeString()}"


def now():
    return _JSDate(time.time() * 1000.0)


def isValid(date):
    return not math.isnan(date._ms)


def toInstantImpl(just):
    return lambda nothing: lambda d: nothing if math.isnan(d._ms) else just(d._ms)


def fromInstant(instant):
    return _JSDate(instant)


def jsdate(parts):
    return _JSDate(
        _utc_ms(
            parts["year"],
            parts["month"],
            parts["day"],
            parts["hour"],
            parts["minute"],
            parts["second"],
            parts["millisecond"],
        )
    )


def jsdateLocal(parts):
    def _eff():
        utc = _utc_ms(
            parts["year"],
            parts["month"],
            parts["day"],
            parts["hour"],
            parts["minute"],
            parts["second"],
            parts["millisecond"],
        )
        if math.isnan(utc):
            return _JSDate(math.nan)
        return _JSDate(utc - _local_offset_ms(utc))

    return _eff


def dateMethod(method, date):
    return getattr(date, method)()


def dateMethodEff(method, date):
    return lambda: getattr(date, method)()


def parse(date_string):
    return lambda: _JSDate(_parse_date_string(date_string))


def fromTime(t):
    return _JSDate(t)


sys.modules["_pypurs_jsdate_cls"] = _JSDate
