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
import engine
from transfer import Meter, merge, clock, fmt_size, estimate as estimate_size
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
blocked = {}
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
        size = estimate_size(item, prefs["mode"])
        if key in progress and item.get("status") in ACTIVE and progress[key].size:
            size = progress[key].size
        if key in selected and size:
            estimate += size
            known += 1
        if (needle not in (title + " " + channel).casefold() or date < after or duration < seconds):
            continue
        visible.append(key)
        status = item.get("status", "idle")
        value = progress.get(key) if status in ACTIVE else None
        if value:
            value = f"{value.pct:.1f}%"
        shown_date = ("≈" if item.get("date_approx") else "") + date
        values = ("☑" if key in selected else "☐", title, channel or "—",
                  clock(duration) if duration else "—", shown_date or "—",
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
    processed = sum(records[k].get("status") not in ACTIVE for k in session if k in records)
    current = sum(progress[k].pct / 100 for k in session if k in progress and
                  records[k].get("status") in ACTIVE)
    percent = 100 * (processed + current) / max(1,len(session))
    total.set(f"{percent:.1f}%   {processed}/{len(session)}")
    bar.configure(maximum=100, value=percent)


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
    if setup or work.busy() or work.paused:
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
            incoming.put(("setup_error", "", portable.tool_error(exc, prefs["lang"])))
    threading.Thread(target=worker, daemon=True).start()


def mark_started():
    global was_busy
    was_busy = True


def verification_dialog():
    if work.busy() or setup or not blocked:
        alert("실행 중인 작업이 끝나면 다시 시도하세요.|Wait for active jobs to finish.|请等待正在运行的任务结束。")
        return
    win = tk.Toplevel(root)
    win.title("YouTube")
    win.transient(root)
    win.grab_set()
    ttk.Label(win, padding=18, wraplength=440, text=tr(
        "YouTube에서 본인 확인을 요청해 대기열을 멈췄습니다. 브라우저에서 영상을 확인하세요. 로그인 상태는 앱에 전달되지 않으며 재시도가 실패할 수 있습니다."
        "|YouTube requires verification. Queue paused. Browser sign-in does not transfer to TubeDrop. Retrying may fail."
        "|YouTube 要求验证身份，队列已暂停。浏览器登录状态不会同步到本应用，重试可能仍会失败。")).pack()
    def retry():
        win.destroy()
        urls = [url for url, key in blocked.items() if not key]
        keys = [key for key in blocked.values() if key and key in records]
        blocked.clear()
        errors.clear()
        lookup_errors.clear()
        verify_btn.pack_forget()
        if urls:
            work.add(urls)
        if keys:
            work.save([records[k] for k in keys], prefs["dest"], prefs["mode"],
                      int(prefs["workers"]), prefs["naming"], prefs["group"])
        mark_started()
        work.resume()
    for title, fn in [("YouTube에서 열기|Open YouTube|在 YouTube 打开",lambda: webbrowser.open(next(iter(blocked)))),
                      ("다시 시도 및 계속|Retry and resume|重试并继续",retry),
                      ("닫기|Close|关闭",win.destroy)]:
        ttk.Button(win,text=tr(title),command=fn).pack(side="left",padx=8,pady=10)


def cancel_all():
    work.cancel()
    blocked.clear()
    verify_btn.pack_forget()


def act(action):
    if work.paused or blocked:
        verification_dialog()
        return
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
        if action in ("save","details"):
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
            if action == "details":
                if len(ids)>20 and not messagebox.askokcancel("TubeDrop",str(len(ids))+tr(
                        "개 개별 조회 · 시간이 걸릴 수 있습니다.| individual requests. Continue?| 个单独请求，继续吗？")):
                    return
                if not work.busy():
                    lookup_errors.clear()
                    errors.clear()
                work.details(ids)
                mark_started()
                note.set(tr("선택 영상 상세 조회 중…|Loading details…|正在获取详情…"))
                return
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
            row = merge(records.get(key,{}), value)
            row.setdefault("status","idle")
            records[key] = dict(row, id=key)
            changed()
            refresh = True
        elif kind == "status" and key in records:
            records[key]["status"] = value
            changed()
            refresh = True
        elif kind == "verify":
            blocked[value] = key
            verify_btn.pack(side="right",padx=3)
        elif kind == "plan":
            progress.setdefault(key,Meter()).planned = int(value or 0)
        elif kind == "progress":
            meter = progress.setdefault(key,Meter())
            meter.update(str(value))
            note.set(meter.detail)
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
            detail = (str(key) + " " + str(value)).strip()
            if not errors or errors[-1] != detail:
                errors.append(detail)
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
        if blocked:
            note.set(tr("YouTube 본인 확인 필요 · 대기열 일시 정지|Verification required · Queue paused|需要验证身份 · 队列已暂停"))
        elif lookup_errors:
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
    if work.busy() or work.paused or setup:
        if not messagebox.askokcancel("TubeDrop", tr("현재 다운로드를 멈추고 종료할까요? 도구 준비는 완료 후 종료됩니다.|Stop downloads and exit after setup?|停止下载并在工具准备完毕后退出？")):
            return
        work.cancel()
    closing = True


def set_pref(k, value):
    prefs[k] = value
    changed()
    if k == "mode":
        engine.MODE = value
        draw()
    if k in ("lang", "dark"):
        root.after_idle(lambda: build(entry.get("1.0", "end-1c")))


def icon(name, color, size=18):
    from PIL import Image, ImageDraw, ImageTk
    from math import cos, sin, pi
    im = Image.new("RGBA", (96, 96))
    d = ImageDraw.Draw(im)
    def line(*p):
        d.line(p, fill=color, width=8, joint="curve")
    def circle(box):
        d.ellipse(box, outline=color, width=8)
    if name == "logo":
        d.rounded_rectangle((2,2,93,93), 23, "#4355DC")
        d.polygon([(33,18),(70,40),(33,62)], "white")
        color = "#77F4CF"
        line(24,63,24,74,72,74,72,63)
    elif name in ("sun","settings"):
        circle((29,29,67,67))
        for i in range(8):
            x,y = cos(i*pi/4),sin(i*pi/4)
            a = 28 if name=="sun" else 32
            line(48+a*x,48+a*y,48+42*x,48+42*y)
        if name=="settings":
            circle((13,13,83,83))
    elif name=="moon":
        d.ellipse((9,9,87,87), fill=color)
        d.ellipse((33,-7,103,63), fill=(0,0,0,0))
    elif name=="paste":
        line(31,19,17,19,17,85,79,85,79,19,65,19)
        d.rounded_rectangle((29,7,67,31),7,outline=color,width=8)
    elif name=="folder":
        line(9,80,9,17,37,17,48,30,87,30,87,80,9,80)
    elif name=="link":
        d.arc((6,36,60,90),0,270,color,8)
        d.arc((36,6,90,60),180,450,color,8)
        line(33,63,63,33)
    elif name=="search":
        circle((8,8,68,68))
        line(59,59,87,87)
    elif name=="retry":
        d.arc((10,10,86,86),-40,255,color,8)
        line(37,1,48,13,32,24)
    elif name=="stop":
        d.rounded_rectangle((16,16,80,80),10,fill=color)
    else:
        line(10,59,10,80,86,80,86,59)
        if name=="download":
            line(48,8,48,59)
            line(25,38,48,61,71,38)
    return ImageTk.PhotoImage(im.resize((size,size), Image.Resampling.LANCZOS))


def build(saved=""):
    global verify_btn, entry, tree, bar, dest, hint, headline, explanation
    for widget in root.winfo_children():
        widget.destroy()
    engine.LANGUAGE, engine.MODE = prefs["lang"], prefs["mode"]
    dark = prefs["dark"]
    bg, card, ink, muted, tint, edge = (
        ("#10141f","#191f2e","#f1f4ff","#aab5cc","#27385c","#30394d") if dark else
        ("#f2f5fa","#ffffff","#19243c","#536581","#e8efff","#dce3ef"))
    accent = "#325bea"
    blue = "#95afff" if dark else "#234fd4"
    font = ("Malgun Gothic", 10)
    style = ttk.Style()
    style.theme_use("clam")
    style.configure(".", background=card, foreground=ink, font=font, fieldbackground=card,
                    bordercolor=edge, darkcolor=edge, lightcolor=edge, arrowcolor=muted)
    style.configure("TCombobox", padding=5, arrowsize=13)
    style.map("TCombobox", fieldbackground=[("readonly", bg)], foreground=[("readonly", ink)])
    style.configure("Treeview", rowheight=54, background=card, fieldbackground=card, borderwidth=0)
    style.configure("Treeview.Heading", padding=(3,7), background=bg, foreground=muted, borderwidth=0)
    style.map("Treeview", background=[("selected", tint)], foreground=[("selected", ink)])
    style.configure("Horizontal.TProgressbar", background=accent, troughcolor=edge, thickness=6, borderwidth=0)
    style.configure("Vertical.TScrollbar", background=edge, troughcolor=card, arrowsize=11)
    root.configure(bg=bg)

    def row(parent, pad=0, expand=False, color=card):
        f = tk.Frame(parent, bg=color)
        f.pack(fill="both" if expand else "x", expand=expand, pady=pad)
        return f

    def label(f, text, size=10, bold=False, fg=None, symbol=None):
        obj = tk.Label(f, text=tr(text), bg=f["bg"], fg=fg or muted, anchor="w",
                       font=("Malgun Gothic", size, "bold" if bold else "normal"))
        if symbol:
            obj.art = icon(symbol, fg or blue, 32 if symbol=="logo" else 17)
            obj.configure(image=obj.art, compound="left", text="  "+tr(text))
        obj.pack(side="left", padx=3)
        return obj

    def button(f, text, fn, symbol=None, go=False, side="left", wide=False):
        normal = accent if go else f["bg"]
        active = "#2045cd" if go else tint
        btn = tk.Button(f, text=tr(text), command=fn, font=("Malgun Gothic",10,"bold" if go else "normal"),
                        relief="flat", bd=0, highlightthickness=0, cursor="hand2", padx=9, pady=8,
                        bg=normal, activebackground=active, fg="white" if go else ink,
                        activeforeground="white" if go else blue)
        if symbol:
            btn.art = icon(symbol, "white" if go else blue)
            btn.configure(image=btn.art, compound="left", text="  "+tr(text))
        btn.bind("<Enter>", lambda _: btn.configure(bg=active))
        btn.bind("<Leave>", lambda _: btn.configure(bg=normal))
        btn.pack(side=side, padx=2, fill="x" if wide else "none", expand=wide)
        return btn

    def combo(f, key, keys, labels=None, width=10):
        c = ttk.Combobox(f, state="readonly", values=[tr(v) for v in (labels or keys)], width=width)
        c.pack(side="right", padx=3)
        c.current(keys.index(prefs[key]))
        c.bind("<<ComboboxSelected>>", lambda e: set_pref(key, keys[c.current()]))

    def tools_menu():
        menu = tk.Menu(settings, tearoff=False, bg=card, fg=ink, font=font)
        for name, fn in [("도구 준비|Get tools|获取工具",portable.install),
                         ("도구 업데이트|Update tools|更新工具",portable.update),
                         ("앱 업데이트 확인|Check app|检查版本",portable.check_app)]:
            menu.add_command(label=tr(name),command=lambda f=fn: background(f))
        menu.tk_popup(settings.winfo_rootx()-55, settings.winfo_rooty()+settings.winfo_height())

    head = row(root)
    head.configure(padx=16,pady=9)
    label(head, "TubeDrop", 17, True, ink, "logo")
    settings = button(head, "도구|Tools|工具", tools_menu, "settings", side="right")
    button(head,"라이트|Light|浅色" if dark else "다크|Dark|深色",lambda: set_pref("dark",not dark),
           "sun" if dark else "moon",side="right")
    combo(head,"lang",LANG,width=10)
    if portable.missing(ROOT):
        button(head,"도구 준비|Get tools|获取工具",lambda:background(portable.install),"download",side="right")

    panel = row(root, expand=True, color=bg)
    panel.configure(padx=16,pady=12)
    links = row(panel)
    links.configure(padx=10,pady=10)
    label(links, "YouTube",10,True,ink,"link")
    button(links,"목록 추가|Add links|添加列表",lambda:act("load"),go=True,side="right")
    button(links,"붙여넣기|Paste|粘贴",paste,"paste",side="right")
    entry = tk.Text(links,width=12,height=2,font=font,relief="flat",padx=10,pady=5,
                    bg=bg,fg=ink,insertbackground=ink,undo=True)
    entry.pack(side="left",expand=True,fill="x",padx=10)
    entry.insert("end", saved)
    entry.bind("<Control-Return>",lambda e: (act("load"),"break")[1])
    if hasattr(root, "TkdndVersion") and hasattr(entry, "drop_target_register"):
        entry.drop_target_register(DND_TEXT, "text/uri-list")
        entry.dnd_bind("<<Drop>>", lambda e: paste(e.data))

    footer = row(panel, color=bg)
    footer.pack_configure(side="bottom", pady=(6,0))
    button(footer,"오류 보기|Errors|查看错误",lambda:messagebox.showinfo("TubeDrop",
           "\n".join(errors[-5:]) or tr("오류 없음|No errors|暂无错误")),side="right")
    verify_btn = button(footer,"본인 확인|Verify|身份验证",verification_dialog,go=True,side="right")
    if not blocked:
        verify_btn.pack_forget()
    tk.Label(footer,textvariable=note,bg=bg,fg=muted,font=font,width=1,anchor="w").pack(fill="x",expand=True,side="left")
    body = row(panel, expand=True, color=bg)
    body.pack_configure(pady=(12,0))
    side = tk.Frame(body,bg=card,width=275)
    side.pack(side="right",fill="y",padx=(12,0))
    side.pack_propagate(False)
    settings_panel = row(side,expand=True)
    settings_panel.configure(padx=12,pady=10)
    label(row(settings_panel),"저장 설정|Output|保存设置",12,True,ink)
    def option(title,key,keys,labels=None):
        f=row(settings_panel,4)
        label(f,title)
        combo(f,key,keys,labels,14)
    option("형식|Format|格式","mode",list(MODES),["1080p","720p","최고 화질|Best|最高画质","MP3","자막|Subtitles|字幕"])
    option("파일명|Name|文件名","naming",["title","date","channel"],
           ["제목|Title|标题","날짜 + 제목|Date + title|日期 + 标题","채널 + 제목|Channel + title|频道 + 标题"])
    option("폴더 분류|Group|分类","group",["none","channel","year"],["없음|None|无","채널|Channel|频道","연도|Year|年份"])
    option("동시 저장|Parallel|并发数","workers",["1","2","3"])
    path=row(settings_panel)
    label(path,"저장 위치|Destination|保存位置",10,True,ink)
    button(path,"열기|Open|打开",lambda:folder(True),side="right")
    dest=tk.StringVar(value=prefs["dest"])
    ttk.Entry(settings_panel,textvariable=dest,state="readonly").pack(fill="x",ipady=4)
    button(row(settings_panel),"폴더 변경|Choose folder|选择目录",folder,"folder")
    actions=row(settings_panel)
    actions.pack_configure(side="bottom",before=settings_panel.winfo_children()[0])
    button(row(actions),"선택 항목 저장|Save selected|下载所选",lambda:act("save"),"download",True,wide=True)
    manage=row(actions,3)
    button(manage,"실패 재시도|Retry failed|重试失败项",lambda:act("retry"),"retry")
    button(manage,"중지|Stop|停止",cancel_all,"stop",side="right")
    line=row(actions)
    tk.Label(line,textvariable=total,bg=card,fg=muted,font=font).pack(side="right")
    bar=ttk.Progressbar(line,length=70)
    bar.pack(fill="x",expand=True,side="left",padx=4)

    left=tk.Frame(body,bg=card)
    left.pack(fill="both",expand=True)
    title=row(left,5)
    label(title,"다운로드 목록|Downloads|下载列表",12,True,ink,"tray")
    button(title,"비우기|Clear|清空",clear,side="right")
    button(title,"선택 해제|Deselect|取消选择",lambda:choose(False),side="right")
    button(title,"표시 항목 선택|Select shown|选择可见",lambda:choose(True),side="right")
    button(title,"상세 조회|Details|详情",lambda:act("details"),side="right")
    filters=row(left,4)
    label(filters,"제목 · 채널|Search|搜索",symbol="search")
    for var,caption,width in [(start_date,"시작일 YYYYMMDD|Since YYYYMMDD|起始 YYYYMMDD",10),(length,"최소 분|Min (m)|最少分钟",4)]:
        ttk.Entry(filters,textvariable=var,width=width).pack(side="right",padx=5,ipady=3)
        tk.Label(filters,text=tr(caption),bg=card,fg=muted,font=font).pack(side="right")
    ttk.Entry(filters,textvariable=search,width=6).pack(side="left",fill="x",expand=True,ipady=3,padx=5)
    summary=row(left,6)
    summary.pack_configure(side="bottom")
    tk.Label(summary,textvariable=stats,bg=card,fg=blue,font=font,anchor="w").pack(fill="x",padx=10)
    area = ttk.Frame(left)
    area.pack(fill="both", expand=True)
    cols = ["pick", "title", "channel", "duration", "date", "state"]
    tree = ttk.Treeview(area, columns=cols, height=4, selectmode="none")
    for col, name, w in zip(["#0"]+cols, ["", "✓", "제목|Title|标题", "채널|Channel|频道",
            "길이|Length|时长", "게시일|Date|日期", "상태|Status|状态"], [74, 36, 216, 92, 61, 82, 102]):
        tree.heading(col, text=tr(name))
        tree.column(col, width=w, minwidth=30, stretch=col in ("title", "state"),
                    anchor="w" if col in ("title", "channel", "state") else "center")
    def fit_columns(event):
        # Keep progress visible even at minimum width.
        fixed = 74 + 36 + 92 + 61 + 82
        remaining = max(160, event.width - fixed - 6)
        status_width = min(166, max(92, remaining // 3))
        tree.column("state", width=status_width, stretch=False)
        tree.column("title", width=remaining-status_width, stretch=True)

    tree.bind("<Configure>", fit_columns)
    tree.tag_configure("plain", background=card)
    tree.tag_configure("selected", background=tint)
    tree.bind("<Button-1>", lambda e: toggle(tree.identify_row(e.y)))
    tip = tk.Label(tree, bg=tint, fg=ink, font=font, padx=9, pady=7,
                   justify="left", relief="solid", borderwidth=1)

    def inspect_row(e):
        key = tree.identify_row(e.y)
        if key not in records:
            tip.place_forget()
            return
        item = records[key]
        lines = [item.get("title") or key, (item.get("channel") or "—") + "   ·   " +
                 str(tree.set(key,"date")) + "   ·   " + str(tree.set(key,"duration"))]
        if key in progress and item.get("status") in ACTIVE:
            lines.append(progress[key].detail)
        tip.configure(text="\n".join(lines), wraplength=max(220, tree.winfo_width()-54))
        tip.update_idletasks()
        y = e.y+20 if e.y+tip.winfo_reqheight()+24 < tree.winfo_height() else e.y-tip.winfo_reqheight()-12
        tip.place(x=8, y=max(0,y))
        tip.lift()

    def hide_tip(event=None):
        if getattr(tree,"tip_event",None):
            tree.after_cancel(tree.tip_event)
            tree.tip_event = None
        tip.place_forget()

    def hover(e):
        hide_tip()
        tree.tip_event=tree.after(380,lambda:inspect_row(e))

    tree.bind("<Motion>",hover)
    for event in ("<Leave>","<MouseWheel>","<ButtonPress-1>"):
        tree.bind(event,hide_tip,add="+")
    tree.bind("<space>", lambda e: toggle(tree.focus()))
    scroll = ttk.Scrollbar(area, command=tree.yview)
    scroll.pack(side="right", fill="y")
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(expand=True, fill="both")
    hint = tk.Frame(tree, bg=card)
    badge = tk.Label(hint,bg=card)
    badge.art = icon("logo",blue,42)
    badge.configure(image=badge.art)
    badge.pack(pady=5)
    headline = tk.Label(hint, bg=card, fg=ink, font=("Malgun Gothic", 13, "bold"))
    headline.pack()
    explanation = tk.Label(hint, bg=card, fg=muted, font=font)
    explanation.pack(pady=4)
    if lookup_errors and not work.busy():
        note.set(tr("조회 실패|Lookup failures|加载失败") + f" {len(lookup_errors)}  ·  " + lookup_message())
    if not note.get() or "Ctrl+Enter" in note.get():
        note.set(tr("저장 권한이 있는 영상만 이용하세요.   ·   Ctrl+Enter  목록 추가|Save authorized videos only.   ·   Ctrl+Enter  Add links|请仅保存获授权的视频。   ·   Ctrl+Enter  添加列表"))
    draw()


root.title("TubeDrop")
root.geometry("1120x668")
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
