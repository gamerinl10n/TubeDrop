"""TubeDrop desktop. Only Tk's event loop owns UI and saved queue state."""
import io
import json
import os
import queue
import re
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from urllib.request import urlopen

import jobs
import portable
from engine import ROOT, VIDEO, MODES, parse_urls

try:
    from tkinterdnd2 import TkinterDnD, DND_TEXT
    root = TkinterDnD.Tk()
except (ImportError, RuntimeError, tk.TclError):
    root = tk.Tk()
try:
    from PIL import Image, ImageTk
except ImportError:
    Image = None

SMOKE = "--smoke" in sys.argv
STATE = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "TubeDrop" / "queue.json"
LANG = ["한국어", "English", "简体中文"]
STATUS = {
    "idle": "대기|Ready|待处理", "queued": "예약|Queued|排队中",
    "running": "저장 중|Saving|下载中", "failed": "실패|Failed|失败",
    "done": "완료|Saved|已保存", "exists": "파일 있음|On disk|已有文件",
    "stopped": "중지됨|Stopped|已停止", "nosubs": "자막 없음|No subtitles|无字幕",
}
ACTIVE = {"queued", "running"}


def read_state():
    if not SMOKE:
        try:
            obj = json.loads(STATE.read_text("utf-8"))
            if isinstance(obj, dict):
                return obj
        except (OSError, ValueError):
            pass
    return {}


data = read_state()
records = {x["id"]: x for x in data.get("items", []) if isinstance(x, dict)
           and VIDEO.fullmatch(str(x.get("id", "")))}
for row in records.values():
    if row.get("status") in ACTIVE:
        row["status"] = "stopped"
selected = set(data.get("checked", [])) & records.keys()
prefs = dict(lang="한국어", dark=False, mode="1080p", workers="1", naming="title",
             group="none", dest=str(Path.home() / "Downloads" / "TubeDrop"))
prefs.update({k: data[k] for k in prefs if k in data})
incoming = queue.Queue()
work = jobs.Queue(lambda *args: incoming.put(args))
progress, pictures, errors = {}, {}, []
session = set()
lookup_errors = []
thumb_requests = queue.Queue()
requested = set()
setup = closing = False
save_timer = None
search, start_date, length = (tk.StringVar() for _ in range(3))
note = tk.StringVar()
stats = tk.StringVar()
total = tk.StringVar()


def tr(s):
    parts = s.split("|")
    return parts[LANG.index(prefs["lang"])] if len(parts) == 3 else s


def alert(s):
    messagebox.showwarning("TubeDrop", tr(s))


def persist():
    global save_timer
    save_timer = None
    if SMOKE:
        return
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        temp = STATE.with_suffix(".tmp")
        temp.write_text(json.dumps(dict(prefs, items=list(records.values()),
                                        checked=list(selected)), ensure_ascii=False), "utf-8")
        temp.replace(STATE)
    except OSError as exc:
        note.set(str(exc))


def changed():
    global save_timer
    if save_timer is None:
        save_timer = root.after(900, persist)


def thumbnail_worker():
    while True:
        key, url = thumb_requests.get()
        try:
            with urlopen(url, timeout=6) as reply:
                raw = reply.read(2_000_000)
            with Image.open(io.BytesIO(raw)) as im:
                if im.width * im.height <= 8_000_000:
                    im.thumbnail((64, 36))
                    incoming.put(("image", key, im.convert("RGB")))
        except Exception:
            pass


def request_visible():
    if Image and not SMOKE:
        for y in range(24, tree.winfo_height(), 20):
            key = tree.identify_row(y)
            if key in records and key not in requested:
                url = str(records[key].get("thumbnail") or "")
                if re.fullmatch(r"https://(?:i\d*|img)\.ytimg\.com/[^\s]+", url):
                    requested.add(key)
                    thumb_requests.put((key, url))
    root.after(450, request_visible)


def fmt_size(n):
    return f"{n/2**30:.2f} GB" if n >= 2**30 else f"{n/2**20:.1f} MB"


def lookup_message():
    if not lookup_errors:
        return ""
    reason = lookup_errors[-1].casefold().replace("’", "'")
    if "sign in to confirm" in reason or "not a bot" in reason:
        return tr("YouTube 본인 확인 필요 · 브라우저에서 영상을 확인하세요.|YouTube requires verification. Check the video in a browser.|YouTube 要求身份验证，请在浏览器中查看视频。")
    return tr("링크와 네트워크를 확인하세요. 자세한 내용은 오류 보기를 눌러 주세요.|Check the URL and network. See Errors for details.|请检查链接和网络，点击查看错误了解详情。")


def show_empty():
    if tree.get_children():
        hint.place_forget()
        return
    if records:
        title = tr("조건에 맞는 영상이 없어요|No matching videos|没有匹配的视频")
        detail = tr("검색어나 날짜 필터를 조정해 보세요.|Try changing your search or date filter.|请调整搜索词或日期筛选条件。")
    elif work.busy():
        title, detail = tr("목록을 불러오는 중…|Reading links…|正在获取列表…"), ""
    elif lookup_errors:
        title, detail = tr("영상을 불러오지 못했어요|Could not load videos|无法加载视频"), lookup_message()
    else:
        title = tr("저장할 영상을 추가하세요|Add videos to get started|添加要保存的视频")
        detail = tr("위에 링크를 붙여넣고 ‘목록 추가’를 누르세요.|Paste a link above and choose Add links.|粘贴链接后点击“添加列表”。")
    headline.configure(text=title)
    explanation.configure(text=detail)
    hint.place(relx=.5, rely=.56, anchor="center")


def draw():
    needle = search.get().casefold().strip()
    after = start_date.get().replace("-", "").strip()
    seconds = int(length.get()) * 60 if re.fullmatch("[0-9]{1,6}", length.get()) else 0
    visible, estimate, known = [], 0, 0
    for key, item in records.items():
        title, channel = item.get("title") or key, item.get("channel") or ""
        date = str(item.get("date") or "")
        duration = int(item.get("duration") or 0)
        size = int(item.get("size") or 0)
        if key in selected and size:
            estimate += size
            known += 1
        if (needle not in (title + " " + channel).casefold() or date < after or duration < seconds):
            continue
        visible.append(key)
        status = item.get("status", "idle")
        value = progress.get(key) if status in ACTIVE else None
        values = ("☑" if key in selected else "☐", title, channel,
                  f"{duration//60}:{duration%60:02d}" if duration else "—", date or "—",
                  value or tr(STATUS.get(status, status)))
        if not tree.exists(key):
            tree.insert("", "end", iid=key)
        tree.item(key, values=values, image=pictures.get(key, ""),
                  tags=("selected" if key in selected else "plain",))
    tree.set_children("", *visible)
    show_empty()
    stats.set(tr("표시|Shown|显示") + f" {len(visible)}/{len(records)}    " +
              tr("선택|Selected|已选") + f" {len(selected)}    " +
              tr("예상|Estimate|预估") + (" ≈ " + fmt_size(estimate) if known else " —") +
              (f" ({known}/{len(selected)})" if known < len(selected) else ""))
    done = sum(records[k].get("status") not in ACTIVE for k in session if k in records)
    total.set(f"{done} / {len(session)}")
    bar.configure(maximum=max(len(session), 1), value=done)


def toggle(key):
    if key in records:
        selected.symmetric_difference_update([key])
        changed()
        draw()


def choose(all_visible):
    if all_visible:
        selected.clear()
        selected.update(tree.get_children())
    else:
        selected.clear()
    changed()
    draw()


def clear():
    if setup or work.busy():
        return
    if messagebox.askyesno("TubeDrop", tr("목록만 비울까요? 파일은 유지됩니다.|Clear the list and keep files?|清空列表并保留文件？")):
        for key in records:
            if tree.exists(key):
                tree.delete(key)
        for collection in (records, selected, pictures, requested, progress, session, errors, lookup_errors):
            collection.clear()
        note.set("")
        changed()
        draw()


def background(fn, resume=None):
    global setup
    if setup or work.busy():
        alert("작업이 끝난 뒤 다시 시도하세요.|Wait for current tasks to finish.|请等待当前任务结束。")
        return
    if fn != portable.check_app and not messagebox.askokcancel(
            "TubeDrop", tr("GitHub에서 yt-dlp, Deno, FFmpeg를 받아 앱 폴더에 준비합니다. 업데이트 시 기존 도구를 교체합니다.|Get yt-dlp, Deno and FFmpeg from GitHub in the app folder. Updates replace existing tools.|从 GitHub 获取 yt-dlp、Deno 和 FFmpeg。更新将替换已有工具。") + "\n" + str(ROOT)):
        return
    setup = True
    note.set(tr("확인 중…|Checking…|检查中…"))

    def worker():
        try:
            if fn == portable.check_app:
                incoming.put(("version", "", fn()))
            else:
                fn(ROOT, lambda s: incoming.put(("info", "", s)))
                incoming.put(("ready", "", resume))
        except Exception as exc:
            incoming.put(("setup_error", "", str(exc)))
    threading.Thread(target=worker, daemon=True).start()


def mark_started():
    global was_busy
    was_busy = True


def act(action):
    if setup or closing:
        return
    try:
        if action == "load":
            urls = parse_urls(entry.get("1.0", "end"))
        else:
            ids = [k for k, row in records.items() if
                   (row.get("status") == "failed" if action == "retry" else
                    k in selected and row.get("status") not in ACTIVE)]
            if not ids:
                alert("저장 대상이 없습니다.|No eligible items.|没有可下载的项目。")
                return
        if action == "save":
            hidden = len(set(ids) - set(tree.get_children()))
            if hidden and not messagebox.askokcancel("TubeDrop", str(hidden) + tr(
                    "개가 필터로 숨겨져 있습니다. 함께 저장할까요?| selected items hidden. Include them?| 个已选项目被隐藏。一起保存吗？")):
                return
        if portable.missing(ROOT):
            background(portable.install, action)
            return
        if action == "load":
            if not work.busy():
                errors.clear()
                lookup_errors.clear()
                session.clear()
            work.add(urls)
            mark_started()
            show_empty()
            note.set(tr("목록 조회 중…|Reading links…|正在获取列表…"))
        else:
            Path(prefs["dest"]).mkdir(parents=True, exist_ok=True)
            if not work.busy():
                session.clear()
                errors.clear()
                lookup_errors.clear()
            work.save([dict(records[k]) for k in ids], prefs["dest"], prefs["mode"],
                      int(prefs["workers"]), prefs["naming"], prefs["group"])
            session.update(ids)
            mark_started()
            for key in ids:
                records[key]["status"] = "queued"
                progress.pop(key, None)
            changed()
            draw()
    except Exception as exc:
        alert(str(exc))


def paste(value=None):
    try:
        value = value or root.clipboard_get()
        entry.insert("end", value.strip() + "\n")
    except tk.TclError:
        root.bell()


def folder(open_it=False):
    try:
        if open_it:
            Path(prefs["dest"]).mkdir(parents=True, exist_ok=True)
            os.startfile(prefs["dest"])
        else:
            path = filedialog.askdirectory(initialdir=prefs["dest"])
            if path:
                prefs["dest"] = path
                dest.set(path)
                changed()
    except OSError as e:
        alert(str(e))


was_busy = False


def poll():
    global setup, was_busy
    refresh = False
    for _ in range(300):
        try:
            kind, key, value = incoming.get_nowait()
        except queue.Empty:
            break
        if kind == "item" and VIDEO.fullmatch(key):
            records[key] = dict(value, id=key, status=records.get(key, {}).get("status", "idle"))
            changed()
            refresh = True
        elif kind == "status" and key in records:
            records[key]["status"] = value
            changed()
            refresh = True
        elif kind == "progress":
            progress[key] = str(value)
            note.set(str(value))
            refresh = True
        elif kind == "image" and key in records:
            pictures[key] = ImageTk.PhotoImage(value)
            refresh = True
        elif kind == "info":
            note.set(str(value))
        elif kind in ("error", "setup_error"):
            if kind == "setup_error":
                setup = False
            if kind == "error" and not key:
                lookup_errors.append(str(value))
            errors.append(str(key) + " " + str(value))
            note.set(errors[-1])
        elif kind == "ready":
            setup = False
            note.set(tr("도구 준비 완료|Tools ready|工具已就绪"))
            if value and not closing:
                act(value)
        elif kind == "version":
            setup = False
            note.set("")
            if not value:
                alert("최신 버전입니다.|Up to date.|已是最新版本。")
            elif messagebox.askyesno("TubeDrop", str(value) + "\n" + tr("릴리스 열기|Open release page?|打开发布页？")):
                webbrowser.open("https://github.com/gamerinl10n/TubeDrop/releases/latest")
    if refresh:
        draw()
    busy = work.busy() or not incoming.empty()
    if was_busy and not busy and not closing:
        root.bell()
        failed = sum(records[k].get("status") == "failed" for k in session if k in records)
        if lookup_errors:
            note.set(tr("조회 실패|Lookup failures|加载失败") + f" {len(lookup_errors)}  ·  " + lookup_message())
        else:
            note.set(tr("처리 종료 · 저장 실패|Finished · Save failures|任务结束 · 保存失败") + f" {failed}")
        show_empty()
    was_busy = busy
    if closing and not busy and not setup:
        persist()
        root.destroy()
        return
    root.after(120, poll)


def close():
    global closing
    if work.busy() or setup:
        if not messagebox.askokcancel("TubeDrop", tr("현재 다운로드를 멈추고 종료할까요? 도구 준비는 완료 후 종료됩니다.|Stop downloads and exit after setup?|停止下载并在工具准备完毕后退出？")):
            return
        work.cancel()
    closing = True


def set_pref(k, value):
    prefs[k] = value
    changed()
    if k in ("lang", "dark"):
        root.after_idle(lambda: build(entry.get("1.0", "end-1c")))


def build(saved=""):
    global entry, tree, bar, dest, hint, headline, explanation
    for widget in root.winfo_children():
        widget.destroy()
    dark = prefs["dark"]
    bg, card, ink, muted, tint = (
        ("#101521", "#1b2334", "#f3f7ff", "#a3b3d2", "#213e71") if dark else
        ("#f2f5fb", "#ffffff", "#142540", "#526783", "#dce9ff"))
    accent = "#3363e0"
    font = ("Malgun Gothic", 10)
    style = ttk.Style()
    style.theme_use("clam")
    style.configure(".", background=bg, foreground=ink, font=font, fieldbackground=card,
                    bordercolor=bg, darkcolor=bg, lightcolor=bg)
    style.configure("TButton", background=card, padding=(10, 7), borderwidth=0)
    style.map("TButton", background=[("active", tint)])
    style.configure("Go.TButton", background=accent, foreground="white")
    style.map("Go.TButton", background=[("active", "#244fcc")])
    style.configure("TCombobox", padding=5, arrowcolor=ink)
    style.map("TCombobox", fieldbackground=[("readonly", card)], foreground=[("readonly", ink)])
    style.configure("Treeview", rowheight=42, background=card, fieldbackground=card)
    style.configure("Treeview.Heading", padding=6, background=bg, foreground=muted)
    style.map("Treeview", background=[("selected", tint)], foreground=[("selected", ink)])
    style.configure("Horizontal.TProgressbar", background=accent, troughcolor=tint)
    root.configure(bg=bg)
    panel = ttk.Frame(root, padding=14)
    panel.pack(fill="both", expand=True)

    def row():
        f = ttk.Frame(panel)
        f.pack(fill="x", pady=5)
        return f

    def put(widget, grow=False):
        widget.pack(side="left", padx=3, expand=grow, fill="x" if grow else "none")
        return widget

    def label(f, text):
        put(ttk.Label(f, text=tr(text), foreground=muted))

    def button(f, text, fn, go=False):
        put(ttk.Button(f, text=tr(text), command=fn, width=-1, style="Go.TButton" if go else "TButton"))

    def combo(f, key, keys, labels=None, width=10):
        c = put(ttk.Combobox(f, state="readonly", values=[tr(v) for v in (labels or keys)], width=width))
        c.current(keys.index(prefs[key]))
        c.bind("<<ComboboxSelected>>", lambda e: set_pref(key, keys[c.current()]))

    head = row()
    put(ttk.Label(head, text="TubeDrop", font=("Segoe UI", 22, "bold"),
                  foreground="#82a6ff" if dark else accent))
    put(ttk.Label(head, text="  1.0", foreground=muted), True)
    button(head, "도구 준비|Get tools|获取工具", lambda: background(portable.install))
    button(head, "도구 업데이트|Update tools|更新工具", lambda: background(portable.update))
    button(head, "앱 업데이트 확인|Check app|检查版本", lambda: background(portable.check_app))
    combo(head, "lang", LANG, width=9)
    button(head, "라이트|Light|浅色" if dark else "다크|Dark|深色", lambda: set_pref("dark", not dark))
    label(row(), "01   YouTube 링크    ·    영상, 채널, 재생목록을 한 줄에 하나씩 추가하세요.|01   YouTube links    ·    Drop or paste one video, channel or playlist per line.|01   YouTube 链接    ·    每行一个视频、频道或播放列表。")
    links = row()
    entry = put(tk.Text(links, width=25, height=2, font=font, relief="flat", padx=10,
                        pady=7, bg=card, fg=ink, insertbackground=ink, undo=True), True)
    entry.insert("end", saved)
    if hasattr(root, "TkdndVersion") and hasattr(entry, "drop_target_register"):
        entry.drop_target_register(DND_TEXT, "text/uri-list")
        entry.dnd_bind("<<Drop>>", lambda e: paste(e.data))
    button(links, "붙여넣기|Paste|粘贴", paste)
    button(links, "목록 추가|Add links|添加列表", lambda: act("load"), True)

    filters = row()
    label(filters, "02   제목 · 채널|02   Title / channel|02   标题 · 频道")
    put(ttk.Entry(filters, textvariable=search, width=13), True)
    label(filters, "최소 분|Min minutes|最少分钟")
    put(ttk.Entry(filters, textvariable=length, width=5))
    label(filters, "시작일|Since|起始日期")
    put(ttk.Entry(filters, textvariable=start_date, width=11))
    label(filters, "YYYYMMDD")
    button(filters, "표시 항목 선택|Select shown|选择可见", lambda: choose(True))
    button(filters, "선택 해제|Deselect all|取消全选", lambda: choose(False))
    button(filters, "비우기|Clear|清空", clear)

    area = ttk.Frame(panel)
    area.pack(fill="both", expand=True)
    cols = ["pick", "title", "channel", "duration", "date", "state"]
    tree = ttk.Treeview(area, columns=cols, height=4, selectmode="none")
    for col, name, w in zip(["#0"]+cols, ["", "✓", "제목|Title|标题", "채널|Channel|频道",
            "길이|Length|时长", "게시일|Date|日期", "상태|Status|状态"], [85, 40, 260, 125, 74, 100, 165]):
        tree.heading(col, text=tr(name))
        tree.column(col, width=w, minwidth=30, stretch=col in ("title", "state"),
                    anchor="w" if col in ("title", "channel", "state") else "center")
    tree.tag_configure("plain", background=card)
    tree.tag_configure("selected", background=tint)
    tree.bind("<Button-1>", lambda e: toggle(tree.identify_row(e.y)))
    tree.bind("<space>", lambda e: toggle(tree.focus()))
    scroll = ttk.Scrollbar(area, command=tree.yview)
    scroll.pack(side="right", fill="y")
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(expand=True, fill="both")
    hint = tk.Frame(tree, bg=card)
    headline = tk.Label(hint, bg=card, fg=ink, font=("Malgun Gothic", 13, "bold"))
    headline.pack()
    explanation = tk.Label(hint, bg=card, fg=muted, font=font)
    explanation.pack(pady=4)
    if lookup_errors and not work.busy():
        note.set(tr("조회 실패|Lookup failures|加载失败") + f" {len(lookup_errors)}  ·  " + lookup_message())
    summary = row()
    put(ttk.Label(summary, textvariable=stats), True)
    label(summary, "파일 저장 권한을 확인하세요.|Save authorized content only.|请仅保存获授权的内容。")
    options = row()
    label(options, "03   형식|03   Format|03   格式")
    combo(options, "mode", list(MODES), ["1080p", "720p", "최고 화질|Best|最高画质", "MP3", "자막|Subtitles|字幕"])
    label(options, "파일명|Name|文件名")
    combo(options, "naming", ["title", "date", "channel"],
          ["제목|Title|标题", "날짜 + 제목|Date + title|日期 + 标题", "채널 + 제목|Channel + title|频道 + 标题"], 16)
    label(options, "폴더 분류|Group|分类")
    combo(options, "group", ["none", "channel", "year"], ["없음|None|无", "채널|Channel|频道", "연도|Year|年份"])
    label(options, "동시 저장|Parallel|并发数")
    combo(options, "workers", ["1","2","3"], width=4)
    path = row()
    dest = tk.StringVar(value=prefs["dest"])
    put(ttk.Entry(path, textvariable=dest, state="readonly"), True)
    button(path, "폴더 변경|Choose folder|选择目录", folder)
    button(path, "열기|Open|打开", lambda: folder(True))
    footer = row()
    put(ttk.Label(footer, textvariable=total))
    bar = put(ttk.Progressbar(footer, length=90), True)
    button(footer, "오류 보기|Errors|查看错误", lambda: messagebox.showinfo("TubeDrop",
           "\n".join(errors[-5:]) or tr("오류 없음|No errors|暂无错误")))
    button(footer, "실패 재시도|Retry failed|重试失败项", lambda: act("retry"))
    button(footer, "중지|Stop|停止", work.cancel)
    button(footer, "선택 항목 저장|Save selected|下载所选", lambda: act("save"), True)
    ttk.Label(panel, textvariable=note, foreground=muted, width=1).pack(fill="x")
    draw()


root.title("TubeDrop")
root.geometry("1080x660")
root.minsize(940, 620)
root.protocol("WM_DELETE_WINDOW", close)
try:
    root.iconbitmap(str(Path(__file__).with_name("icon.ico")))
except tk.TclError:
    pass
build()
for var in (search, start_date, length):
    var.trace_add("write", lambda *_: draw())
if Image and not SMOKE:
    threading.Thread(target=thumbnail_worker, daemon=True).start()
    request_visible()
poll()
if SMOKE:
    def exercise():
        key = "abcdefghijk"
        records[key] = dict(id=key, title="UI 테스트", duration=120)
        draw()
        toggle(key)
        assert key in selected and tree.set(key, "pick") == "☑"
        length.set("3")
        assert not tree.get_children()
        length.set("")
        for lang in LANG:
            prefs.update(lang=lang, dark=not prefs["dark"])
            build()
            root.update_idletasks()
            assert tree.get_children() == (key,)
        close()
    root.after(300, exercise)
root.mainloop()
