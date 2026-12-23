import portable
import os
import json
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from engine import ROOT, VIDEO, MODES, parse_urls, listing, download
from pathlib import Path
import sys

events = queue.Queue()
stop = threading.Event()
current = None
busy = False
checked = set()
errors = []


def run(items, folder, mode):
    global current
    failed = 0
    try:
        for index, item in enumerate(items, 1):
            if stop.is_set():
                break
            args = download(item, folder, mode) if mode else listing(item)
            events.put(("state", item, "진행 중"))
            last = ""
            skipped = False
            with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  encoding="utf-8", errors="replace",
                                  creationflags=subprocess.CREATE_NO_WINDOW) as proc:
                current = proc
                if stop.is_set():
                    proc.terminate()
                for line in proc.stdout:
                    line = line.strip()
                    if not mode and line.startswith("{"):
                        data = json.loads(line)
                        key = data.get("id") or ""
                        if VIDEO.fullmatch(key):
                            events.put(("add", key, data.get("title") or key))
                    else:
                        last = line[:250]
                        skipped |= "already been recorded" in line
                        events.put(("info", f"{index}/{len(items)}   {last}"))
                result = proc.wait()
                current = None
            if stop.is_set():
                events.put(("state", item, "중지"))
                break
            status = "기록 있음" if skipped else "완료"
            if mode == "자막" and not any(f"[{item}] subs." in p.name for p in folder.glob("*.srt")):
                status = "자막 없음"
            if result:
                failed += 1
                status = "실패"
                events.put(("error", item + "  " + last))
            events.put(("state", item, status))
            events.put(("progress", index))
    except Exception as exc:
        failed += 1
        events.put(("error", str(exc)))
    finally:
        current = None
        events.put(("done", failed, mode))


def cancel():
    stop.set()
    proc = current
    if proc and proc.poll() is None:
        proc.terminate()


def setup_worker(resume):
    def report(msg):
        if stop.is_set():
            raise InterruptedError()
        events.put(("info", msg))
    try:
        portable.install(ROOT, report)
    except InterruptedError:
        pass
    except Exception as exc:
        events.put(("error", str(exc)))
    finally:
        events.put(("ready", resume))


def prepare(resume=None):
    global busy
    if busy:
        return
    names = portable.missing(ROOT)
    if not names:
        messagebox.showinfo("TubeDrop", "보조 파일 4개가 앱 폴더에 있습니다.")
        return
    if not messagebox.askokcancel("보조 도구 준비",
            "GitHub에서 yt-dlp, Deno, FFmpeg의 누락된 파일을 받아 앱 폴더에 저장합니다. 인터넷 연결이 필요합니다.\n\n"
            + ", ".join(names) + "\n\n" + str(ROOT) + "\n\n이 기기에서 허용된 경우에만 진행하세요."):
        return
    busy = True
    errors.clear()
    stop.clear()
    for widget in controls:
        widget.state(["disabled"])
    halt.state(["!disabled"])
    bar.configure(mode="indeterminate")
    bar.start()
    threading.Thread(target=setup_worker, args=(resume,), daemon=True).start()


def open_folder():
    try:
        Path(dest.get()).mkdir(parents=True, exist_ok=True)
        os.startfile(dest.get())
    except OSError as exc:
        messagebox.showerror("저장 폴더", str(exc))


def start(save):
    global busy
    if busy:
        return
    try:
        items = [i for i in table.get_children() if i in checked] if save else parse_urls(entry.get("1.0","end"))
        if not items:
            raise ValueError("저장할 영상을 선택해 주세요.")
        if portable.missing(ROOT):
            prepare(save)
            return
        folder = Path(dest.get())
        if save:
            folder.mkdir(parents=True, exist_ok=True)
        else:
            table.delete(*table.get_children())
            checked.clear()
    except (ValueError, OSError) as exc:
        messagebox.showwarning("TubeDrop", str(exc))
        return
    busy = True
    errors.clear()
    stop.clear()
    info.set("연결하는 중…")
    bar.configure(maximum=len(items), value=0)
    for widget in controls:
        widget.state(["disabled"])
    halt.state(["!disabled"])
    threading.Thread(target=run, args=(items, folder, fmt.get() if save else None), daemon=True).start()


def poll():
    global busy
    for _ in range(150):
        try:
            kind, *v = events.get_nowait()
        except queue.Empty:
            break
        if kind == "add" and not table.exists(v[0]):
            table.insert("", "end", iid=v[0], values=("☐", v[1], "대기"), tags=("odd" if len(table.get_children()) % 2 else "even",))
        elif kind == "state" and table.exists(v[0]):
            table.set(v[0], "status", v[1])
        elif kind == "info":
            info.set(v[0])
        elif kind == "progress":
            bar["value"] = v[0]
        elif kind == "error":
            errors.append(v[0])
        elif kind == "ready":
            busy = False
            bar.stop()
            bar.configure(mode="determinate", value=0)
            for widget in controls:
                widget.state(["!disabled"])
            halt.state(["disabled"])
            setup.configure(text=tool_label())
            if stop.is_set():
                info.set("준비 중지됨")
            elif errors or portable.missing(ROOT):
                info.set("도구 준비 실패  ·  오류 보기에서 확인하세요.")
            elif v[0] is not None:
                start(v[0])
            else:
                info.set("준비 완료  ·  YouTube 주소를 붙여넣어 주세요.")
        elif kind == "done":
            busy = False
            for widget in controls:
                widget.state(["!disabled"])
            halt.state(["disabled"])
            summary = "중지됨" if stop.is_set() else ("저장 작업 종료" if v[1] else "목록 조회 종료")
            info.set(f"{summary}  ·  실패 {v[0]}건" + ("  ·  오류 보기에서 확인하세요." if errors else ""))
    count.set(f"전체 {len(table.get_children())}개   /   선택 {len(checked)}개")
    root.after(100, poll)


def select(ids, value):
    if busy:
        return
    for key in ids:
        (checked.add if value else checked.discard)(key)
        table.set(key, "pick", "☑" if value else "☐")


def toggle(event):
    key = table.identify_row(event.y)
    if key:
        select([key], key not in checked)


def choose():
    path = filedialog.askdirectory()
    if path:
        dest.set(path)


def close():
    if busy:
        if messagebox.askyesno("TubeDrop", "현재 작업을 중지하고 닫을까요?"):
            cancel()
            def wait():
                if busy:
                    root.after(150, wait)
                else:
                    root.destroy()
            wait()
    else:
        root.destroy()


root = tk.Tk()
root.title("TubeDrop")
root.geometry("980x740")
root.minsize(830, 630)
root.protocol("WM_DELETE_WINDOW", close)
root.option_add("*Font", "{Malgun Gothic} 10")
style = ttk.Style()
style.theme_use("clam")
style.configure(".", font=("Malgun Gothic", 10), background="#f1f5fb", foreground="#17233b")
style.configure("Treeview", rowheight=38, fieldbackground="white")
style.configure("TButton", padding=(12,7), borderwidth=0, background="#e6ebf4")
style.configure("Main.TButton", background="#2656db", foreground="white")
style.map("Main.TButton", background=[("disabled","#8593b5"),("active","#233da8")])
style.configure("TProgressbar", background="#2656db")
style.configure("Treeview.Heading", background="#e4ecfa", foreground="#304668", padding=7, borderwidth=0)
style.map("Treeview", background=[("selected", "#dce9ff")], foreground=[("selected","#143478")])
panel = ttk.Frame(root, padding=22)
panel.pack(fill="both", expand=True)


def row():
    f = ttk.Frame(panel)
    f.pack(fill="x", pady=5)
    return f


def button(parent, title, action, main=False):
    b = ttk.Button(parent, text=title, command=action, style="Main.TButton" if main else "TButton")
    b.pack(side="left", padx=3)
    return b


def tool_label():
    return "도구 준비" if portable.missing(ROOT) else "✓  도구 준비됨"


top = row()
ttk.Label(top, text="TubeDrop", font=("Segoe UI", 22, "bold"), foreground="#2656db").pack(side="left")
ttk.Label(top, text="  /   0.2   WINDOWS", foreground="#526683").pack(side="left")
setup = ttk.Button(top, text=tool_label(), command=prepare)
setup.pack(side="right")
ttk.Label(panel, text="01    링크 추가      영상 · 재생목록 · 채널 주소를 한 줄에 하나씩 입력하세요.").pack(anchor="w")
links = row()
entry = tk.Text(links, height=3, padx=8, pady=6, relief="flat", undo=True)
entry.pack(side="left", expand=True, fill="x")
load = button(links, "목록 불러오기", lambda: start(False), True)
tools = row()
ttk.Label(tools, text="02    영상 선택      ").pack(side="left")
count = tk.StringVar()
ttk.Label(tools, textvariable=count).pack(side="right")
all_btn = button(tools, "전체 선택", lambda: select(table.get_children(), True))
none_btn = button(tools, "선택 해제", lambda: select(table.get_children(), False))
area = ttk.Frame(panel)
area.pack(fill="both", expand=True)
table = ttk.Treeview(area, columns=("pick","title","status"), show="headings", height=4)
for col, name, width in [("pick","선택",60),("title","영상 제목",430),("status","상태",110)]:
    table.heading(col, text=name)
    table.column(col, width=width, stretch=col=="title", anchor="w" if col=="title" else "center")
scroll = ttk.Scrollbar(area, command=table.yview)
scroll.pack(side="right", fill="y")
table.configure(yscrollcommand=scroll.set)
table.pack(fill="both", expand=True)
table.tag_configure("odd", background="#f6f9ff")
table.bind("<Button-1>", toggle)
settings = row()
ttk.Label(settings, text="03    저장 설정     ").pack(side="left")
fmt = ttk.Combobox(settings, values=list(MODES), state="readonly", width=11)
fmt.current(0)
fmt.pack(side="left")
dest = tk.StringVar(value=str(Path.home() / "Downloads" / "TubeDrop"))
ttk.Entry(settings, textvariable=dest, state="readonly").pack(side="left", fill="x", expand=True, padx=8)
browse = button(settings, "폴더 선택", choose)
button(settings, "폴더 열기", open_folder)
bar = ttk.Progressbar(panel)
bar.pack(fill="x", pady=5)
info = tk.StringVar(value="목록을 불러온 뒤 저장할 영상을 클릭하세요.")
ttk.Label(panel, textvariable=info, width=1).pack(fill="x")
bottom = row()
save = button(bottom, "선택 항목 저장", lambda: start(True), True)
halt = button(bottom, "중지", cancel)
halt.state(["disabled"])
button(bottom, "오류 보기", lambda: messagebox.showinfo("TubeDrop", "\n".join(errors[-5:]) or "오류가 없습니다."))
ttk.Label(bottom, text="저장 권한이 있는 콘텐츠만 이용하세요.", foreground="#546781").pack(side="right")
controls = [setup, load, save, browse, fmt, all_btn, none_btn]
poll()
if "--smoke" in sys.argv:
    events.put(("add","abcdefghijk","테스트"))
    def smoke():
        select(["abcdefghijk"], True)
        if "abcdefghijk" not in checked or table.set("abcdefghijk","pick") != "☑":
            raise RuntimeError("Selection failed")
        root.destroy()
    root.after(400, smoke)
root.mainloop()
