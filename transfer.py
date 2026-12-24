"""Transfer estimates are input bytes, not the size after remux or conversion."""
import re


def clock(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return (f"{hours}:{minutes:02}" if hours else str(minutes)) + f":{seconds:02}"


def fmt_size(n):
    for power, unit in [(30,"GiB"), (20,"MiB"), (10,"KiB")]:
        if n >= 2**power:
            return f"{n/2**power:.2f} {unit}"
    return f"{n} B"


def estimate(item, mode):
    if mode == "자막":
        return 0
    if item.get("size_mode") == mode and item.get("size"):
        return item["size"]
    rate = {"720p": 2, "1080p": 4, "MP3": .16}.get(mode)
    return int((item.get("duration") or 0) * (rate or 0) * 125000)


def merge(old, new):
    row = dict(old)
    for field in ("title", "date", "channel", "duration", "thumbnail"):
        if new.get(field):
            if field == "date":
                if old.get("date") and not old.get("date_approx") and new.get("date_approx"):
                    continue
                row["date_approx"] = new.get("date_approx", False)
            row[field] = new[field]
    if new.get("size") and new.get("size_mode"):
        for field in ("size","size_mode","size_estimated"):
            row[field] = new.get(field)
    return row


class Meter:
    def __init__(self):
        self.parts = {}
        self.planned = self.size = self.pct = 0
        self.detail = ""

    def update(self, line):
        if line.startswith("TD|"):
            _, part, received, size, approx, speed, eta, planned = line.split("|",7)
            def num(value):
                try:
                    return max(0,int(float(value)))
                except (ValueError, OverflowError):
                    return 0
            got = num(received)
            self.parts[part] = (got, max(got,num(size) or num(approx)))
            self.planned = max(self.planned,num(planned))
            self.size = max(self.planned,sum(v[1] for v in self.parts.values()))
            received = sum(v[0] for v in self.parts.values())
            if self.size and (num(size) or num(approx) or self.planned):
                self.pct = max(self.pct,min(99.9,100*received/self.size))
            fields = [f"{self.pct:.1f}%",fmt_size(received)+" / "+(fmt_size(self.size) if self.size else "—")]
            if num(speed):
                fields.append(fmt_size(num(speed))+"/s")
            if num(eta):
                fields.append("ETA "+clock(num(eta)))
            self.detail = "   ·   ".join(fields)
        else:
            match = re.search(r"([\d.]+)%",line)
            if match:
                self.pct = max(self.pct,min(99.9,float(match[1])))
            self.detail = line
