"""Qt owner of the queue, desktop session state and asynchronous tool lifecycle."""
import json
from datetime import datetime
import os
import queue
import threading
import webbrowser
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal, QSaveFile, QIODevice
from PySide6.QtWidgets import QApplication

import engine
import jobs
import portable
from transfer import Meter, merge

STATE = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "TubeDrop" / "queue.json"
LANG = ["한국어", "English", "简体中文"]
STATUS = {
    "paused":"일시정지|Paused|已暂停",
    "idle": "대기|Ready|待处理", "queued": "예약|Queued|排队中",
    "running": "저장 중|Saving|下载中", "failed": "실패|Failed|失败",
    "done": "완료|Saved|已保存", "exists": "파일 있음|On disk|已有文件",
    "stopped": "중지됨|Stopped|已停止", "nosubs": "자막 없음|No subtitles|无字幕",
}
ACTIVE = {"queued", "running", "paused"}


class Controller(QObject):
    changed = Signal()

    def __init__(self, parent, smoke=False):
        super().__init__(parent)
        self.smoke = smoke
        self.visible = None
        self.progress, self.blocked = {}, {}
        self.lookup_errors, self.errors = [], []
        self.history = []
        self.session = set()
        self.note = ""
        self.setup = self.closing = self.was_busy = False
        self.incoming = queue.Queue()
        self.work = jobs.Queue(lambda *args: self.incoming.put(args))
        self.prefs = dict(lang="한국어", dark=False, mode="1080p", workers="1", naming="title",
                          group="none", dest=str(Path.home() / "Downloads" / "TubeDrop"))
        self.records, self.selected = {}, set()
        if not smoke:
            self._restore()
        self._sync()
        self.flush = QTimer(self, singleShot=True, interval=500)
        self.flush.timeout.connect(self.persist)
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self.poll)
        self.timer.start()
        if not smoke and self.prefs.get("updates",True):
            QTimer.singleShot(1800,self.check_background)

    def check_background(self):
        def check():
            try:
                tag = portable.check_app()
                if tag:
                    self.incoming.put(("available","",tag))
            except Exception:
                return
        if not self.closing:
            threading.Thread(target=check,daemon=True).start()

    def offer_update(self,tag):
        if self.closing or self.setup:
            return
        if not self._ask(tag+" "+self.tr3("전체판 ZIP을 다운로드 폴더에 받을까요?|Download Full ZIP to Downloads?|将完整版下载到下载文件夹？")):
            return
        self.setup=True
        self.note=self.tr3("업데이트 다운로드 중…|Downloading update…|正在下载更新…")
        def download():
            try:
                self.incoming.put(("package","",portable.fetch_app(tag,Path.home()/"Downloads")))
            except Exception as exc:
                self.incoming.put(("setup_error","",str(exc)))
        threading.Thread(target=download,daemon=True).start()

    def _sync(self):
        engine.LANGUAGE = self.prefs["lang"]
        engine.MODE = self.prefs["mode"]

    def _restore(self):
        try:
            data = json.loads(STATE.read_text("utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        for key, choices in dict(lang=LANG, mode=engine.MODES, workers=["1","2","3"],
                                 naming=["title","date","channel"], group=["none","channel","year"]).items():
            value = data.get(key)
            if isinstance(value,str) and value in choices:
                self.prefs[key] = value
        self.prefs["updates"] = data.get("updates",True) is True
        if isinstance(data.get("history"),list):
            self.history=[h for h in data["history"][:1000] if isinstance(h,list) and len(h)==5 and all(isinstance(x,str) for x in h)]
        self.prefs["dark"] = data.get("dark") is True
        dest = data.get("dest")
        if isinstance(dest,str) and Path(dest).is_absolute():
            self.prefs["dest"] = dest
        if isinstance(data.get("items"),list):
            for item in data["items"]:
                key = item.get("id") if isinstance(item,dict) else None
                if isinstance(key,str) and engine.VIDEO.fullmatch(key):
                    for field in ("title", "channel", "date", "thumbnail"):
                        if not isinstance(item.get(field), str):
                            item.pop(field, None)
                    for field in ("duration", "size"):
                        if field in item and not isinstance(item[field], int):
                            item[field] = jobs.number(item[field])
                    status = item.get("status")
                    if not isinstance(status, str) or status not in STATUS:
                        item["status"] = "idle"
                    elif status in ACTIVE:
                        item["status"] = "stopped"
                    self.records[key] = item
        if isinstance(data.get("checked"),list):
            self.selected.update(key for key in data["checked"] if isinstance(key,str) and key in self.records)

    def tr3(self, text):
        parts = text.split("|")
        return parts[LANG.index(self.prefs["lang"])] if len(parts)==3 else text

    def persist(self):
        self._sync()
        if self.smoke:
            return
        self.flush.stop()
        try:
            STATE.parent.mkdir(parents=True, exist_ok=True)
            data = dict(self.prefs, history=self.history, items=list(self.records.values()), checked=list(self.selected))
            payload = json.dumps(data,ensure_ascii=False).encode("utf-8")
            file = QSaveFile(str(STATE))
            if not file.open(QIODevice.OpenModeFlag.WriteOnly) or file.write(payload)!=len(payload) or not file.commit():
                raise OSError(file.errorString())
        except OSError as exc:
            self.note = str(exc)

    def _ask(self, text):
        return bool(self.parent().prompt("확인|Confirm|确认",self.tr3(text),("계속|Continue|继续",)))

    def _warn(self, text):
        self.parent().prompt("알림|Notice|提示",self.tr3(text))

    def clear(self):
        if self.setup or self.work.busy() or self.work.held or self.work.paused:
            return
        if self.parent().prompt("목록 비우기|Clear list|清空列表",
                self.tr3("목록에서 모든 항목을 지웁니다. 저장된 파일은 유지됩니다.|Remove all entries? Saved files will be kept.|将清空列表，已保存的文件会保留。"),
                ("목록 비우기|Clear list|清空列表",),True):
            for collection in (self.records, self.selected, self.progress, self.session, self.errors, self.lookup_errors):
                collection.clear()
            self.note = ""
            self.persist()
            self.changed.emit()

    def tools(self, action, resume=None):
        if self.setup or self.work.busy() or self.closing:
            self._warn("작업이 끝난 뒤 다시 시도하세요.|Wait for current tasks to finish.|请等待当前任务结束。")
            return
        fn = {"install":portable.install,"update":portable.update,"check":portable.check_app}[action]
        if action!="check" and not self._ask(self.tr3(
                "GitHub에서 yt-dlp, Deno, FFmpeg를 받습니다. 업데이트 시 기존 도구를 교체합니다."
                "|Get yt-dlp, Deno and FFmpeg from GitHub. Updates replace existing tools."
                "|从 GitHub 获取 yt-dlp、Deno 和 FFmpeg。更新将替换已有工具。") + "\n" + str(engine.ROOT)):
            return
        self.setup = True
        self.note = self.tr3("확인 중…|Checking…|检查中…")
        self.changed.emit()
        lang = self.prefs["lang"]

        def worker():
            try:
                if action=="check":
                    self.incoming.put(("version","",fn()))
                else:
                    fn(engine.ROOT,lambda msg:self.incoming.put(("info","",msg)))
                    self.incoming.put(("ready","",resume))
            except Exception as exc:
                self.incoming.put(("setup_error","",portable.tool_error(exc,lang)))
        threading.Thread(target=worker,daemon=True).start()

    def verify(self):
        if self.work.busy() or self.setup or not self.blocked:
            self._warn("실행 중인 작업이 끝나면 다시 시도하세요.|Wait for active jobs to finish.|请等待当前任务结束。")
            return
        result = self.parent().prompt("YouTube",self.tr3("YouTube 본인 확인이 필요합니다. 브라우저 로그인 상태는 앱으로 전달되지 않습니다."
                                "|YouTube requires verification. Browser sign-in does not transfer to TubeDrop."
                                "|YouTube 要求验证身份。浏览器登录状态不会同步到本应用。"),
                ("YouTube에서 열기|Open YouTube|在 YouTube 打开","재시도 및 계속|Retry and resume|重试并继续"))
        if result==1 and self.blocked:
            webbrowser.open(engine.normalize(next(iter(self.blocked))))
        elif result==2:
            urls = [url for url,key in self.blocked.items() if not key]
            keys = [key for key in self.blocked.values() if key in self.records]
            self._sync()
            self.errors.clear()
            self.lookup_errors.clear()
            if urls:
                self.work.add(urls)
            if keys:
                self._save(keys)
            self.blocked.clear()
            self.was_busy = True
            self.work.resume()
            self.changed.emit()

    def cancel(self):
        self.work.cancel()
        self.blocked.clear()
        self.changed.emit()

    def _save(self, ids):
        p = self.prefs
        history = {}
        for _,key,mode,_,path in self.history:
            if mode==p["mode"]:
                history.setdefault(key,[]).append(Path(path))
        root=Path(p["dest"]).resolve()
        self.session.update(ids)
        pending=[]
        for key in ids:
            if any(jobs.matches_output(path,key,p["mode"]) and path.resolve().is_relative_to(root)
                   for path in history.get(key,[])):
                self.records[key]["status"]="exists"
            else:
                pending.append(key)
        ids=pending
        self.work.save([dict(self.records[k]) for k in ids],p["dest"],p["mode"],
                       int(p["workers"]),p["naming"],p["group"])
        for key in ids:
            self.records[key]["status"] = "queued"
            self.progress.pop(key,None)
        self.flush.start()

    def act(self, action, text=""):
        if self.setup or self.closing:
            return
        if self.work.paused or self.blocked:
            self.verify()
            return
        self._sync()
        try:
            if action=="load":
                urls = engine.parse_urls(text)
            else:
                ids = [k for k,r in self.records.items() if
                       (r.get("status")=="failed" if action=="retry" else
                        k in self.selected and r.get("status") not in ACTIVE)]
                if not ids:
                    self._warn("저장 대상이 없습니다.|No eligible items.|没有可下载的项目。")
                    return
                if action!="retry" and self.visible is not None:
                    hidden = len(set(ids)-set(self.visible))
                    if hidden and not self._ask(str(hidden)+self.tr3(
                            "개가 필터로 숨겨져 있습니다. 포함할까요?| hidden items. Include them?| 个已选项目被隐藏。一起处理吗？")):
                        return
                if action=="details" and len(ids)>20 and not self._ask(str(len(ids))+self.tr3(
                        "개 개별 조회 · 시간이 걸릴 수 있습니다.| individual requests. Continue?| 个单独请求，继续吗？")):
                    return
            if portable.missing(engine.ROOT):
                self.tools("install",(action,text))
                return
            if not self.work.busy() and not self.work.held:
                self.session.clear()
                self.lookup_errors.clear()
                self.errors.clear()
            if action=="load":
                self.work.add(urls)
                self.note = self.tr3("목록 조회 중…|Reading links…|正在获取列表…")
            elif action=="details":
                self.work.details(ids)
                self.note = self.tr3("선택 영상 상세 조회 중…|Loading details…|正在获取详情…")
            else:
                Path(self.prefs["dest"]).mkdir(parents=True,exist_ok=True)
                self._save(ids)
            self.was_busy = True
            self.changed.emit()
        except Exception as exc:
            self._warn(str(exc))

    def lookup_message(self):
        if not self.lookup_errors:
            return ""
        reason = self.lookup_errors[-1].casefold().replace("’", "'")
        if "sign in to confirm" in reason or "not a bot" in reason:
            return self.tr3("YouTube 본인 확인 필요 · 브라우저에서 영상을 확인하세요.|YouTube requires verification. Check the video in a browser.|YouTube 要求身份验证，请在浏览器中查看视频。")
        return self.tr3("링크와 네트워크를 확인하세요. 자세한 내용은 오류 보기를 눌러 주세요.|Check the URL and network. See Errors for details.|请检查链接和网络，点击查看错误了解详情。")


    def poll(self):
        dirty = False
        for _ in range(300):
            try:
                kind,key,value = self.incoming.get_nowait()
            except queue.Empty:
                break
            dirty = True
            if kind=="item" and engine.VIDEO.fullmatch(key):
                row = merge(self.records.get(key,{}),value)
                row.setdefault("status","idle")
                self.records[key] = dict(row,id=key)
                if not self.flush.isActive():
                    self.flush.start()
            elif kind=="saved" and key in self.records:
                mode,path=value
                entry=[datetime.now().strftime("%Y-%m-%d %H:%M"),key,mode,str(self.records[key].get("title") or key),path]
                self.history=[entry]+[h for h in self.history if h[4]!=path][:999]
                self.flush.start()
            elif kind=="package":
                self.setup=False
                self.note=str(value)
                if not self.closing:
                    webbrowser.open(value.parent.as_uri())
            elif kind=="available":
                self.offer_update(value)
            elif kind=="status" and key in self.records:
                self.records[key]["status"] = value
                if not self.flush.isActive():
                    self.flush.start()
            elif kind=="verify":
                self.blocked[value] = key
            elif kind=="plan":
                self.progress.setdefault(key,Meter()).planned = int(value or 0)
            elif kind=="progress":
                meter = self.progress.setdefault(key,Meter())
                meter.update(str(value))
                self.note = meter.detail
            elif kind=="info":
                self.note = str(value)
            elif kind in ("error","setup_error"):
                if kind=="setup_error":
                    self.setup = False
                elif not key:
                    self.lookup_errors.append(str(value))
                self.note = f"{key} {value}".strip()
                if not self.errors or self.errors[-1]!=self.note:
                    self.errors.append(self.note)
            elif kind=="ready":
                self.setup = False
                self.note = self.tr3("도구 준비 완료|Tools ready|工具已就绪")
                if value and not self.closing:
                    self.act(*value)
            elif kind=="version":
                self.setup = False
                self.note = ""
                if not self.closing:
                    if not value:
                        self.note = self.tr3("최신 버전입니다.|Up to date.|已是最新版本。")
                    else:
                        self.offer_update(value)
        busy = self.work.busy() or not self.incoming.empty()
        if self.was_busy and not busy and not self.closing:
            dirty = True
            if not self.smoke:
                QApplication.beep()
            failed = sum(self.records[k].get("status")=="failed" for k in self.session if k in self.records)
            if self.blocked:
                self.note = self.tr3("YouTube 본인 확인 필요 · 대기열 일시 정지|Verification required · Queue paused|需要验证身份 · 队列已暂停")
            elif self.work.held:
                self.note=self.tr3("일시정지된 항목 있음|Items paused|有已暂停的项目")
            elif self.lookup_errors:
                self.note = self.tr3("조회 실패|Lookup failures|加载失败")+f" {len(self.lookup_errors)}  ·  "+self.lookup_message()
            else:
                self.note = self.tr3("처리 종료 · 저장 실패|Finished · Save failures|任务结束 · 保存失败")+f" {failed}"
        self.was_busy = busy
        if dirty:
            self.changed.emit()
        if self.closing and not busy and not self.setup:
            self.parent().close()

    def close_ok(self):
        if self.work.busy() or self.work.held or self.work.paused or self.setup or not self.incoming.empty():
            if not self.closing:
                if (self.work.busy() or self.work.held or self.work.paused or self.setup) and not self._ask(
                        "다운로드를 멈추고 종료할까요? 도구 준비는 완료 후 종료됩니다."
                        "|Stop downloads and exit after setup?|停止下载并在工具准备完毕后退出？"):
                    return False
                self.closing = True
                self.cancel()
            return False
        self.timer.stop()
        self.persist()
        return True
