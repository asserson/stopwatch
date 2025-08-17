
#!/usr/bin/env python3
"""
Python 3 stopwatch with lap tracking (standard library only).
Saves a human-readable text log mirroring the console output.

Controls (no Enter needed):
  - SPACE : start (first press) / lap (after started)
  - p/P   : pause / resume
  - u/U   : undo last lap
  - q/Q   : quit and save

At exit, you'll be prompted for a filename (default: laps_TIMESTAMP.txt).
Works on Windows (msvcrt) and Linux/macOS (termios+tty).
"""
import os
import sys
import time
from datetime import datetime
from pathlib import Path

def format_duration(seconds: float) -> str:
    millis = int(round((seconds - int(seconds)) * 1000))
    total_seconds = int(seconds)
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    secs = total_seconds % 60
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"

class Stopwatch:
    def __init__(self):
        self._start_perf = None
        self._last_lap_perf = None
        self._paused = False
        self._pause_started = None
        self._accumulated_pause = 0.0
        self.laps = []  # (lap_no, lap_seconds, total_seconds, iso_timestamp)

    def start(self):
        now = time.perf_counter()
        self._start_perf = now
        self._last_lap_perf = now

    def pause(self):
        if self._paused or self._start_perf is None:
            return
        self._pause_started = time.perf_counter()
        self._paused = True

    def resume(self):
        if not self._paused:
            return
        now = time.perf_counter()
        paused_delta = now - self._pause_started
        self._accumulated_pause += paused_delta
        self._pause_started = None
        self._paused = False
        self._last_lap_perf += paused_delta
        self._start_perf += paused_delta

    def toggle_pause(self):
        if self._paused:
            self.resume()
        else:
            self.pause()

    def now_elapsed(self) -> float:
        if self._start_perf is None:
            return 0.0
        if self._paused:
            return self._pause_started - self._start_perf - self._accumulated_pause
        return time.perf_counter() - self._start_perf - self._accumulated_pause

    def lap(self):
        if self._start_perf is None:
            return None
        if self._paused:
            sys.stdout.write("\r(paused) — resume before taking a lap\n")
            sys.stdout.flush()
            return None
        now = time.perf_counter()
        lap_seconds = now - self._last_lap_perf - self._accumulated_pause
        total_seconds = now - self._start_perf - self._accumulated_pause
        self._last_lap_perf = now
        iso_ts = datetime.now().isoformat(timespec='seconds')
        lap_no = len(self.laps) + 1
        entry = (lap_no, lap_seconds, total_seconds, iso_ts)
        self.laps.append(entry)
        return entry

    def undo_lap(self):
        if not self.laps:
            sys.stdout.write("\rNo laps to undo.\n")
            sys.stdout.flush()
            return
        removed = self.laps.pop()
        if self.laps:
            prev_total = self.laps[-1][2]
            self._last_lap_perf = self._start_perf + prev_total + self._accumulated_pause
        else:
            self._last_lap_perf = self._start_perf + self._accumulated_pause
        sys.stdout.write(f"\rUndid lap {removed[0]} (lap={format_duration(removed[1])}).\n")
        sys.stdout.flush()

def lap_line(entry) -> str:
    lap_no, lap_seconds, total_seconds, iso_ts = entry
    return f"Lap {lap_no:02d}  |  lap: {format_duration(lap_seconds)}  |  total: {format_duration(total_seconds)}  |  {iso_ts}"

def print_entry(entry):
    # \r resets to column 0 so any echoed space isn't left in front.
    sys.stdout.write("\r" + lap_line(entry) + "\n")
    sys.stdout.flush()

def summary_lines(sw: Stopwatch):
    lines = []
    if not sw.laps:
        lines.append("No laps recorded.")
        return lines
    total = sw.laps[-1][2]
    avg = sum(l[1] for l in sw.laps) / len(sw.laps)
    best = min(sw.laps, key=lambda l: l[1])[1]
    worst = max(sw.laps, key=lambda l: l[1])[1]
    lines.append("Summary:")
    lines.append(f"  laps:   {len(sw.laps)}")
    lines.append(f"  total:  {format_duration(total)}")
    lines.append(f"  avg:    {format_duration(avg)}  (per lap)")
    lines.append(f"  best:   {format_duration(best)}")
    lines.append(f"  worst:  {format_duration(worst)}")
    return lines

def save_pretty_log(sw: Stopwatch, path: Path, session_meta):
    # session_meta is a dict with 'start_iso' and 'end_iso'
    with path.open("w", encoding="utf-8") as f:
        f.write("Stopwatch session\n")
        f.write(f"Started: {session_meta['start_iso']}\n")
        f.write(f"Ended:   {session_meta['end_iso']}\n")
        f.write("Controls: SPACE=start/lap, P=pause, U=undo, Q=quit (no Enter needed).\n\n")
        if session_meta.get('started_msg'):
            f.write("Timer started!\n")
        for entry in sw.laps:
            f.write(lap_line(entry) + "\n")
        f.write("\n" + "\n".join(summary_lines(sw)) + "\n")

# --- Cross-platform key reading without Enter ---

if os.name == 'nt':
    import msvcrt
    def read_key():
        ch = msvcrt.getwch()
        if ch in ('\x00', '\xe0'):
            _ = msvcrt.getwch()
            return ''
        return ch
    class RawTerminal:
        def __enter__(self): return self
        def __exit__(self, *exc): return False
else:
    import termios, tty
    class RawTerminal:
        def __init__(self):
            self.fd = sys.stdin.fileno()
            self.old = None
        def __enter__(self):
            self.old = termios.tcgetattr(self.fd)
            new = termios.tcgetattr(self.fd)
            new[3] = new[3] & ~(termios.ECHO | termios.ICANON)
            new[6][termios.VMIN] = 1
            new[6][termios.VTIME] = 0
            termios.tcsetattr(self.fd, termios.TCSADRAIN, new)
            return self
        def __exit__(self, exc_type, exc, tb):
            if self.old is not None:
                termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)
            return False
    def read_key():
        return sys.stdin.read(1)

def main():
    sw = Stopwatch()
    started = False
    session_meta = {
        'start_iso': None,
        'end_iso': None,
        'started_msg': False
    }

    print("Controls: SPACE=start/lap, P=pause, U=undo, Q=quit (no Enter needed).\n")

    try:
        with RawTerminal():
            while True:
                try:
                    ch = read_key()
                except KeyboardInterrupt:
                    ch = 'q'

                if not ch:
                    continue
                if ch == ' ':
                    if not started:
                        sw.start()
                        started = True
                        session_meta['start_iso'] = datetime.now().isoformat(timespec='seconds')
                        session_meta['started_msg'] = True
                        sys.stdout.write("\rTimer started!\n")
                        sys.stdout.flush()
                    else:
                        entry = sw.lap()
                        if entry:
                            print_entry(entry)
                else:
                    lower = ch.lower()
                    if lower == 'q':
                        break
                    elif lower == 'p' and started:
                        sw.toggle_pause()
                        state = "paused" if sw._paused else "resumed"
                        sys.stdout.write(f"\rTimer {state}. Elapsed: {format_duration(sw.now_elapsed())}\n")
                        sys.stdout.flush()
                    elif lower == 'u' and started:
                        sw.undo_lap()

    finally:
        pass

    print("\nStopped.")
    session_meta['end_iso'] = datetime.now().isoformat(timespec='seconds')
    # print summary to console
    lines = summary_lines(sw)
    print("\n".join(lines))

    # Ask for filename at the end
    try:
        filename = input("Enter filename to save laps (default: laps_TIMESTAMP.txt): ").strip()
    except EOFError:
        filename = ''
    if not filename:
        filename = f"laps_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    path = Path(filename)
    save_pretty_log(sw, path, session_meta)
    print(f"\nLog saved to: {path.resolve()}")

if __name__ == '__main__':
    main()
