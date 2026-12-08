"""audiosort: record what Windows is playing (or a mic), split it into separate sounds, name them.

Non-obvious constraint: WASAPI loopback delivers no packets while nothing is playing, so a
naive recorder collapses every silence and there is nothing left to split on. Recorder fills
idle time with zeros from the wall clock. See docs/loopback.md.
"""
import os
import re
import threading
import time
import traceback
import wave
import winsound
from datetime import datetime
from pathlib import Path

import numpy as np

OUT_ROOT = Path.home() / "Music" / "audiosort"
LOG = OUT_ROOT / "audiosort.log"
IDLE = 0.1  # seconds without a callback before we count the stream as idle and pad silence


def list_sources():
    """[(label, device index)] for every WASAPI output (as loopback) and input; default output first."""
    import pyaudiowpatch as pa
    p = pa.PyAudio()
    try:
        wasapi = p.get_host_api_info_by_type(pa.paWASAPI)
        default_out = p.get_default_wasapi_loopback()["index"]
        default_in = wasapi["defaultInputDevice"]
        outs, ins = [], []
        for i in range(p.get_device_count()):
            d = p.get_device_info_by_index(i)
            if d["hostApi"] != wasapi["index"] or d["maxInputChannels"] < 1:
                continue
            name = d["name"].removesuffix(" [Loopback]")
            if d.get("isLoopbackDevice"):
                outs.append((f"Output: {name}" + (" (default)" if i == default_out else ""), i))
            else:
                ins.append((f"Input: {name}" + (" (default)" if i == default_in else ""), i))
    finally:
        p.terminate()
    outs.sort(key=lambda s: s[1] != default_out)  # stable: default first, rest in Windows' order
    return outs + ins


class Recorder:
    """Streams a WASAPI capture device (default: the default output's loopback) into a 16-bit WAV."""

    def __init__(self, path, index=None):
        import pyaudiowpatch as pa  # imported here so splitting/tests work without it
        self.pa = pa.PyAudio()
        try:
            dev = (self.pa.get_default_wasapi_loopback() if index is None
                   else self.pa.get_device_info_by_index(index))
            self.rate, self.ch = int(dev["defaultSampleRate"]), dev["maxInputChannels"]
            self.name = dev["name"]
            self.wav = wave.open(str(path), "wb")  # noqa: SIM115 -- open for the whole recording, closed in stop()
            self.wav.setnchannels(self.ch)
            self.wav.setsampwidth(2)
            self.wav.setframerate(self.rate)
            self.lock = threading.Lock()
            self.last = time.perf_counter()  # wall time up to which the file is filled
            # never shorter than 3 buffers: at 8 kHz one 1024-frame buffer is 128 ms, and padding
            # between two real buffers would chop the audio
            self.idle = max(IDLE, 3 * 1024 / self.rate)
            self.peak = 0
            self.frames = 0
            self.error = None
            self.running = True
            self.stream = self.pa.open(format=pa.paInt16, channels=self.ch, rate=self.rate, input=True,
                                       input_device_index=dev["index"], frames_per_buffer=1024,
                                       stream_callback=self._cb)
        except Exception:  # noqa: BLE001 -- release the device and file, the caller reports it
            if getattr(self, "wav", None):
                self.wav.close()
            self.pa.terminate()
            raise
        with self.lock:  # opening a mic can take seconds; that time is not silence to pad
            self.last = time.perf_counter()
        threading.Thread(target=self._pad_loop, daemon=True).start()

    def _write(self, data, n):
        self.wav.writeframes(data)
        self.frames += n

    def _fail(self, e):
        # both writers run on background threads, where an exception would just end the thread
        # and the file would silently stop growing; keep it for the GUI to report instead
        self.error = self.error or e
        self.running = False

    def _cb(self, data, n, _info, _status):
        with self.lock:
            if self.running:
                try:
                    self._write(data, n)
                    self.peak = max(self.peak, int(np.abs(np.frombuffer(data, np.int16)).max(initial=0)))
                    self.last = time.perf_counter()
                except Exception as e:  # noqa: BLE001 -- reported by problem()
                    self._fail(e)
        return (None, 0)  # paContinue

    def _pad_loop(self):
        while self.running:
            time.sleep(0.05)
            with self.lock:
                now = time.perf_counter()
                if self.running and now - self.last > self.idle:
                    try:
                        n = int((now - self.last) * self.rate)
                        self._write(bytes(n * self.ch * 2), n)
                        self.last = now
                    except Exception as e:  # noqa: BLE001 -- reported by problem()
                        self._fail(e)

    def problem(self):
        """None while recording is healthy, else why it isn't."""
        if self.error:
            return f"Writing the recording failed: {self.error}"
        if not self.stream.is_active():
            return "The device stopped sending audio (unplugged, disabled, or its format changed)."
        return None

    def take_peak(self):
        p, self.peak = self.peak, 0
        return p

    def stop(self):
        got = self.lock.acquire(timeout=2)  # a writer stuck holding it must not freeze the GUI too
        self.running = False
        if got:
            self.lock.release()
        try:
            self.stream.stop_stream()
            self.stream.close()
            self.pa.terminate()
        except Exception:  # noqa: BLE001 -- a dead device can't be stopped; the file still gets closed
            pass
        finally:
            self.wav.close()


def read_wav(path):
    # ponytail: whole file in memory (~700 MB per stereo hour, twice that while splitting);
    # stream it in blocks if hour-long recordings become normal
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("only 16-bit PCM WAV is supported")
        rate, ch = w.getframerate(), w.getnchannels()
        data = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, ch)
    return data, rate


def write_wav(path, data, rate):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(data.shape[1])
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())


def frame_db(data, rate):
    """RMS level in dBFS of each 10 ms frame (loudest channel)."""
    hop = max(1, rate // 100)
    n = len(data) // hop
    out = np.empty(n, np.float32)
    step = 60000  # frames (10 min) per block: float copies of a whole 2 h recording took 5.5 GB
    for i in range(0, n, step):
        j = min(n, i + step)
        x = np.abs(data[i * hop: j * hop].astype(np.float32)).max(axis=1).reshape(j - i, hop) / 32768.0
        out[i:j] = 20 * np.log10(np.sqrt((x * x).mean(axis=1)) + 1e-10)
    return out, hop


def auto_threshold(data, rate):
    """Otsu split of the frame-level histogram (quiet class vs loud class), clamped to [-60, -10].

    Two simpler rules each failed on a real recording: floor + 12 dB went above every frame
    when sound ran wall to wall, and the floor/peak midpoint sank into a background bed and
    merged sounds. See docs/loopback.md.
    """
    db, _ = frame_db(data, rate)
    if not db.size:
        return -50.0
    hist, edges = np.histogram(np.clip(db, -100, 0), bins=100, range=(-100, 0))
    w0 = np.cumsum(hist)[:-1].astype(float)          # frames at or below each cut
    m0 = np.cumsum(hist * (edges[:-1] + 0.5))[:-1]   # their summed level
    n, mt = w0[-1] + hist[-1], (hist * (edges[:-1] + 0.5)).sum()
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mt * w0 / n - m0) ** 2 / (w0 * (n - w0))
    return float(np.clip(edges[1 + np.nanargmax(np.where(np.isfinite(between), between, np.nan))], -60, -10)) \
        if np.isfinite(between).any() else -50.0


def find_sounds(data, rate, thresh_db=-50.0, min_gap_ms=300, min_len_ms=80, pad_ms=30):
    """Return [(start, end)] sample ranges of sounds separated by >= min_gap_ms below thresh_db."""
    db, hop = frame_db(data, rate)
    loud = np.flatnonzero(db > thresh_db)
    if loud.size == 0:
        return []
    # split wherever two loud frames are further apart than the minimum gap
    breaks = np.flatnonzero(np.diff(loud) > min_gap_ms / 10)
    starts = np.r_[loud[0], loud[breaks + 1]]
    ends = np.r_[loud[breaks], loud[-1]] + 1
    pad = int(pad_ms * rate / 1000)
    return [(max(0, s * hop - pad), min(len(data), e * hop + pad))
            for s, e in zip(starts, ends, strict=True) if (e - s) * 10 >= min_len_ms]


def split_file(src, out_dir, **kw):
    """Write 1.wav, 2.wav... into out_dir. Returns [(path, start_s, length_s)]."""
    data, rate = read_wav(src)
    out_dir.mkdir(parents=True, exist_ok=True)
    clips = []
    for i, (s, e) in enumerate(find_sounds(data, rate, **kw), 1):
        p = out_dir / f"{i}.wav"
        write_wav(p, data[s:e], rate)
        clips.append((p, s / rate, (e - s) / rate))
    return clips


def clean_name(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().rstrip(". ")
    if name.lower().endswith(".wav"):
        name = name[:-4]
    return name


def unsplit_session():
    """Newest session whose recording was never split: the app was closed, killed or ran out of
    memory mid-recording. The WAV header is rewritten on every write, so the file is still valid."""
    if not OUT_ROOT.is_dir():
        return None
    recs = sorted(OUT_ROOT.glob("*/recording.wav"))
    if recs and not (recs[-1].parent / "clips").exists() and time.time() - recs[-1].stat().st_mtime > 10:
        return recs[-1].parent  # (not growing: another audiosort window isn't still recording it)
    return None


def log(msg):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg.rstrip()}\n")
    except OSError:
        pass  # logging must never take the app down


def parse_duration(text):
    """'' -> None (no timer); '45' -> 45 min; '3:30' -> 3 min 30 s; '1:02:00' -> 1 h 2 min. Seconds."""
    text = text.strip()
    if not text:
        return None
    parts = text.split(":")
    if len(parts) > 3 or not all(p.strip().replace(".", "", 1).isdigit() for p in parts):
        raise ValueError(f"'{text}' isn't a time. Use minutes (45), m:ss (3:30) or h:mm:ss.")
    nums = [float(p) for p in parts]
    secs = nums[0] * 60 if len(nums) == 1 else sum(n * 60 ** i for i, n in enumerate(reversed(nums)))
    if secs <= 0:
        raise ValueError("The timer has to be longer than zero. Leave it empty for no timer.")
    return secs


def fmt_time(secs):
    m, s = divmod(int(secs), 60)
    return f"{m // 60}:{m % 60:02d}:{s:02d}" if m >= 60 else f"{m}:{s:02d}"


# ---------------------------------------------------------------- GUI

def main():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("audiosort")
    root.geometry("620x520")
    root.minsize(520, 400)

    st = {"rec": None, "session": None, "src": None, "t0": 0.0, "limit": None, "frames": 0, "grew": 0.0,
          "auto": set()}

    # --- top bar
    top = ttk.Frame(root, padding=8)
    top.pack(fill="x")
    rec_btn = ttk.Button(top, text="● Record", width=12)
    rec_btn.pack(side="left")
    open_btn = ttk.Button(top, text="Open WAV…")
    open_btn.pack(side="left", padx=6)
    status = tk.StringVar(value="Ready.")
    ttk.Label(top, textvariable=status).pack(side="left", padx=6)

    # --- source picker: outputs are recorded through loopback, inputs directly
    src_row = ttk.Frame(root, padding=(8, 0, 8, 8))
    src_row.pack(fill="x")
    ttk.Label(src_row, text="Source").pack(side="left")
    sources = {}  # label -> device index
    source = tk.StringVar()

    def refresh_sources():
        try:
            found = list_sources()
        except Exception:  # noqa: BLE001 -- no WASAPI / driver trouble: fall back to the default output
            found = []
        sources.clear()
        sources.update(found)
        src_box.configure(values=list(sources))
        if source.get() not in sources:
            source.set(next(iter(sources), ""))

    src_box = ttk.Combobox(src_row, textvariable=source, state="readonly", postcommand=refresh_sources)
    src_box.pack(side="left", fill="x", expand=True, padx=6)
    ttk.Label(src_row, text="Stop after").pack(side="left")
    timer = tk.StringVar()  # empty = record until Stop
    timer_ent = ttk.Entry(src_row, textvariable=timer, width=8)
    timer_ent.pack(side="left", padx=(4, 0))
    ttk.Label(src_row, text="min (or m:ss)", foreground="gray").pack(side="left", padx=(4, 0))

    # --- split settings
    opts = ttk.LabelFrame(root, text="Split", padding=6)
    opts.pack(fill="x", padx=8)
    thresh = tk.DoubleVar(value=-50)
    gap = tk.IntVar(value=300)  # real gaps between tracks measured 440 ms and up; 1000 merged songs
    minlen = tk.IntVar(value=80)
    for label, var, lo, hi, inc in (("Silence below dB", thresh, -90, -10, 1),
                                    ("Min gap ms", gap, 20, 5000, 50),
                                    ("Min sound ms", minlen, 10, 5000, 10)):
        ttk.Label(opts, text=label).pack(side="left")
        ttk.Spinbox(opts, textvariable=var, from_=lo, to=hi, increment=inc, width=6).pack(side="left", padx=(2, 10))
    resplit_btn = ttk.Button(opts, text="Re-split", state="disabled")
    resplit_btn.pack(side="right")
    auto_btn = ttk.Button(opts, text="Auto", width=5, state="disabled")
    auto_btn.pack(side="right", padx=4)

    # --- clip list
    mid = ttk.Frame(root, padding=(8, 8, 8, 0))
    mid.pack(fill="both", expand=True)
    tree = ttk.Treeview(mid, columns=("name", "len", "at"), show="headings", selectmode="browse")
    for col, text, w, anchor in (("name", "Name", 320, "w"), ("len", "Length", 80, "e"), ("at", "At", 80, "e")):
        tree.heading(col, text=text)
        tree.column(col, width=w, anchor=anchor, stretch=(col == "name"))
    sb = ttk.Scrollbar(mid, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")

    # --- rename bar
    bot = ttk.Frame(root, padding=8)
    bot.pack(fill="x")
    ttk.Label(bot, text="Name").pack(side="left")
    name_var = tk.StringVar()
    name_ent = ttk.Entry(bot, textvariable=name_var)
    name_ent.pack(side="left", fill="x", expand=True, padx=6)
    play_btn = ttk.Button(bot, text="▶ Play")
    play_btn.pack(side="left")
    del_btn = ttk.Button(bot, text="Delete")
    del_btn.pack(side="left", padx=6)
    folder_btn = ttk.Button(bot, text="Open folder")
    folder_btn.pack(side="left")
    ttk.Label(root, text="Enter = rename and go to next   ·   Ctrl+Space or double-click = play",
              foreground="gray").pack(pady=(0, 6))

    def clip_dir():
        return st["session"] / "clips"

    def load_clips(clips):
        tree.delete(*tree.get_children())
        st["auto"] = {p.name for p, _, _ in clips}
        for p, at, length in clips:
            tree.insert("", "end", iid=str(p), values=(p.stem, f"{length:.2f}s", f"{at:.1f}s"))
        kids = tree.get_children()
        if kids:
            tree.selection_set(kids[0])
            tree.focus(kids[0])
        name_ent.focus_set()
        status.set(f"{len(kids)} sounds → {clip_dir()}")

    def do_split():
        if not st["src"]:
            return
        renamed = [i for i in tree.get_children() if Path(i).name not in st["auto"]]
        if renamed and not messagebox.askyesno("Re-split", f"{len(renamed)} renamed clip(s) will be "
                                               "deleted and replaced. Continue?"):
            return
        winsound.PlaySound(None, 0)
        for i in tree.get_children():
            Path(i).unlink(missing_ok=True)
        try:
            clips = split_file(st["src"], clip_dir(), thresh_db=thresh.get(), min_gap_ms=gap.get(),
                               min_len_ms=minlen.get())
        except (ValueError, tk.TclError, wave.Error) as e:
            messagebox.showerror("Split failed", str(e))
            return
        load_clips(clips)
        resplit_btn.configure(state="normal")
        auto_btn.configure(state="normal")
        if len(clips) > 1:
            return
        db, _ = frame_db(*read_wav(st["src"]))
        if not db.size or db.max() < -90:
            messagebox.showinfo("Nothing recorded", "The recording is silent. Check that the sound "
                                "is playing through the default output device.")
        elif not clips:
            messagebox.showinfo("No sounds found", f"Nothing got louder than {db.max():.0f} dB, "
                                f"so no frame passed the {thresh.get():.0f} dB threshold. "
                                "Lower 'Silence below dB' and Re-split.")
        else:
            messagebox.showinfo("One sound", "The audio never went quiet for long enough to split: "
                                f"its quiet parts sit around {np.percentile(db[db > -90], 5):.0f} dB. "
                                "If that's background audio under the sounds, raise 'Silence below "
                                "dB' above it, or lower 'Min gap ms', and Re-split.")

    def auto():
        try:
            thresh.set(round(auto_threshold(*read_wav(st["src"]))))
        except (ValueError, wave.Error, OSError) as e:
            messagebox.showerror("Can't read WAV", str(e))
            return
        do_split()

    def new_session():
        st["session"] = OUT_ROOT / datetime.now().strftime("%Y-%m-%d_%H%M%S")
        st["session"].mkdir(parents=True, exist_ok=True)

    def tick():
        r = st["rec"]
        if not r:
            return
        now = time.perf_counter()
        elapsed = now - st["t0"]
        if st["limit"] and elapsed >= st["limit"]:
            toggle_rec()  # timer ran out: stop and split, same as pressing Stop
            return
        if r.frames != st["frames"]:
            st["frames"], st["grew"] = r.frames, now
        why = r.problem() or (now - st["grew"] > 3 and "The recording stopped growing.")
        if why:
            log(f"recording stopped at {fmt_time(elapsed)}: {why}")
            toggle_rec()  # keep and split what was recorded
            messagebox.showerror("Recording stopped", f"Recording stopped at {fmt_time(elapsed)}.\n{why}\n\n"
                                 "What was recorded up to then is kept and has been split.")
            return
        p = r.take_peak()
        db = 20 * np.log10(p / 32768) if p else -99
        left = f" of {fmt_time(st['limit'])}" if st["limit"] else ""
        status.set(f"Recording {fmt_time(elapsed)}{left}   level {db:5.1f} dB   ({r.name})")
        root.after(200, tick)

    def toggle_rec():
        if st["rec"]:
            st["rec"].stop()
            log(f"stopped after {fmt_time(time.perf_counter() - st['t0'])}: {st['src']}")
            st["rec"] = None
            rec_btn.configure(text="● Record")
            open_btn.configure(state="normal")
            src_box.configure(state="readonly")
            timer_ent.configure(state="normal")
            auto()  # first split picks its own threshold; the user tunes from there
            return
        try:
            st["limit"] = parse_duration(timer.get())
        except ValueError as e:
            messagebox.showerror("Stop after", str(e))
            return
        new_session()
        st["src"] = st["session"] / "recording.wav"
        try:
            st["rec"] = Recorder(st["src"], sources.get(source.get()))
        except Exception as e:  # noqa: BLE001 -- shown to the user; no device, device in exclusive mode, driver errors
            st["src"].unlink(missing_ok=True)  # leave no empty session behind
            st["session"].rmdir()
            messagebox.showerror("Can't record", f"Could not open {source.get() or 'the default output'}:\n{e}")
            return
        log(f"recording {st['rec'].name}, timer {fmt_time(st['limit']) if st['limit'] else 'off'}: {st['src']}")
        tree.delete(*tree.get_children())
        st["t0"] = st["grew"] = time.perf_counter()
        st["frames"] = 0
        rec_btn.configure(text="■ Stop")
        open_btn.configure(state="disabled")
        src_box.configure(state="disabled")
        timer_ent.configure(state="disabled")
        tick()

    def open_wav():
        f = filedialog.askopenfilename(filetypes=[("WAV", "*.wav")])
        if not f:
            return
        new_session()
        st["src"] = Path(f)
        tree.delete(*tree.get_children())
        auto()

    def selected():
        s = tree.selection()
        return Path(s[0]) if s else None

    def on_select(_=None):
        p = selected()
        name_var.set(p.stem if p else "")
        name_ent.select_range(0, "end")

    def play(_=None):
        p = selected()
        if p and p.exists():
            winsound.PlaySound(str(p), winsound.SND_FILENAME | winsound.SND_ASYNC)
        return "break"

    def rename(_=None):
        p = selected()
        if not p:
            return
        new = clean_name(name_var.get())
        if not new:
            return
        dst = p.with_name(new + ".wav")
        if dst != p:
            if dst.exists():
                messagebox.showwarning("Rename", f"{dst.name} already exists.")
                return
            winsound.PlaySound(None, 0)  # release the file if it's playing
            p.rename(dst)
            idx = tree.index(str(p))
            vals = list(tree.item(str(p), "values"))
            tree.delete(str(p))
            vals[0] = new
            tree.insert("", idx, iid=str(dst), values=vals)
            tree.selection_set(str(dst))
        nxt = tree.next(str(dst))
        if nxt:
            tree.selection_set(nxt)
            tree.see(nxt)
        name_ent.focus_set()

    def delete(_=None):
        p = selected()
        if not p:
            return
        winsound.PlaySound(None, 0)
        nxt = tree.next(str(p)) or tree.prev(str(p))
        p.unlink(missing_ok=True)
        tree.delete(str(p))
        if nxt:
            tree.selection_set(nxt)

    def open_folder():
        if st["session"]:
            os.startfile(clip_dir() if clip_dir().exists() else st["session"])
        else:
            OUT_ROOT.mkdir(parents=True, exist_ok=True)
            os.startfile(OUT_ROOT)

    rec_btn.configure(command=toggle_rec)
    open_btn.configure(command=open_wav)
    resplit_btn.configure(command=do_split)
    auto_btn.configure(command=auto)
    play_btn.configure(command=play)
    del_btn.configure(command=delete)
    folder_btn.configure(command=open_folder)
    tree.bind("<<TreeviewSelect>>", on_select)
    tree.bind("<Double-1>", play)
    tree.bind("<Delete>", delete)
    name_ent.bind("<Return>", rename)
    root.bind("<Control-space>", play)
    def step(move):
        s = tree.selection()
        if s and move(s[0]):
            tree.selection_set(move(s[0]))
            tree.see(move(s[0]))
        return "break"

    name_ent.bind("<Up>", lambda e: step(tree.prev))
    name_ent.bind("<Down>", lambda e: step(tree.next))

    def on_close():
        if st["rec"]:
            if not messagebox.askyesno("Recording", "A recording is running. Stop it and quit?\n\n"
                                       f"What was recorded so far stays in {st['session']}; "
                                       "use Open WAV… to split it later."):
                return
            st["rec"].stop()
            log(f"closed while recording: {st['src']}")
        root.destroy()

    def on_error(*exc):
        # pythonw has no console, so Tk's default (print the traceback) shows nothing
        log("".join(traceback.format_exception(*exc)))
        messagebox.showerror("audiosort error", f"{exc[1]!r}\n\nDetails are in {LOG}")

    root.report_callback_exception = on_error

    def recover():
        s = unsplit_session()
        if not s:
            return
        try:
            with wave.open(str(s / "recording.wav"), "rb") as w:
                length = fmt_time(w.getnframes() / w.getframerate())
        except (wave.Error, EOFError, OSError, ZeroDivisionError):
            return  # not a usable WAV; nothing to offer
        if messagebox.askyesno("Unfinished recording", f"The recording in {s.name} ({length}) "
                               "was never split: audiosort closed or was stopped while it was recording. "
                               "Split it now?\n\nNo leaves it alone and doesn't ask again."):
            log(f"recovering {s}")
            st["session"], st["src"] = s, s / "recording.wav"
            auto()
        else:
            (s / "clips").mkdir(exist_ok=True)  # marks it as seen

    refresh_sources()
    root.after(100, recover)
    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
