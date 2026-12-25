"""TubeDrop Qt desktop. All widget and pixmap updates run on the GUI thread."""
import re
from time import monotonic
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QEvent, QObject, QRectF, QTimer, QSize, QUrl, QRect, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QPainter, QPainterPath, QRegion, QPen, QPixmap, QDesktopServices, QColor, QShortcut, QKeySequence
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPlainTextEdit, QComboBox, QMenu, QTableWidget, QTableWidgetItem,
    QStyledItemDelegate, QHeaderView, QAbstractItemView, QProgressBar, QFileDialog,
    QDialog, QListView, QWidget, QScrollArea, QSizePolicy, 
)

import engine
from controller import Controller, LANG, STATUS, ACTIVE
from transfer import clock, fmt_size, estimate
from style import icon, stylesheet


def clip_popup(panel):
    popup = panel.window()
    rect = QRect(panel.mapTo(popup, panel.rect().topLeft()), panel.size())
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), 10, 10)
    popup.setMask(QRegion(path.toFillPolygon().toPolygon()))


class MenuClip(QObject):
    def eventFilter(self, obj, event):
        if isinstance(obj, QMenu) and event.type() in (QEvent.Show, QEvent.Resize) and obj.isWindow():
            clip_popup(obj)
        return False


class Links(QPlainTextEdit):
    def insertFromMimeData(self, data):
        if data.hasUrls():
            self.insertPlainText("\n".join(u.toString() for u in data.urls())+"\n")
        else:
            self.insertPlainText(data.text())


class Choice(QComboBox):
    def __init__(self):
        super().__init__()
        view=QListView()
        view.setMouseTracking(True)
        view.setItemDelegate(QStyledItemDelegate(view))
        self.setView(view)
        view.setMinimumWidth(156)
        self.setCursor(Qt.PointingHandCursor)

    def showPopup(self):
        super().showPopup()
        if self.view().isVisible():
            clip_popup(self.view())

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#7992ba"), 2))
        x, y = self.width()-15, self.height()//2
        painter.drawLine(x-4,y-2,x,y+2)
        painter.drawLine(x,y+2,x+4,y-2)
        painter.end()


class FolderPath(QLabel):
    def setPath(self,path):
        self.setToolTip(path)
        self.setText(self.fontMetrics().elidedText(path,Qt.ElideMiddle,max(0,self.contentsRect().width()-8)))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.setPath(self.toolTip())


class VideoTable(QTableWidget):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = self.width()
        self.setColumnHidden(3, width < 610)
        self.setColumnHidden(2, width < 485)
        self.setColumnWidth(4, 84 if width < 610 else 98)


class VideoCell(QStyledItemDelegate):
    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def paint(self, painter, opt, index):
        w = self.window
        key = index.data(Qt.UserRole)
        rec = w.c.records.get(key, {})
        r = opt.rect
        painter.save()
        painter.setClipRect(r)
        if key in w.c.selected:
            painter.fillRect(r,QColor(w.tint))
        x = r.left()+6
        if r.width()>260:
            pix = w.images.get(key)
            if pix:
                painter.drawPixmap(QRect(x,r.center().y()-20,72,40),pix)
            else:
                icon("logo",w.dark).paint(painter,QRect(x+21,r.center().y()-14,28,28))
            x += 82
        subtitle = [rec.get("channel") or "—"]
        for col in (2,3):
            if w.table.isColumnHidden(col):
                subtitle.append(index.siblingAtColumn(col).data() or "—")
        font = opt.font
        for title, offset, text in [(True,-23,rec.get("title") or key or ""),
                                    (False,1," · ".join(subtitle))]:
            font.setPixelSize(15 if title else 13)
            font.setBold(title)
            painter.setFont(font)
            painter.setPen(QColor(w.ink if title else w.muted))
            box = QRect(x,r.center().y()+offset,r.right()-x-5,22)
            painter.drawText(box,Qt.AlignVCenter|Qt.AlignLeft,
                             painter.fontMetrics().elidedText(text,Qt.ElideRight,max(0,box.width())))
        painter.restore()


class Window(QMainWindow):
    def __init__(self, smoke=False):
        super().__init__()
        self.menu_clip = MenuClip(self)
        QApplication.instance().installEventFilter(self.menu_clip)
        self.setWindowTitle("TubeDrop")
        self.setWindowIcon(icon("logo"))
        self.smoke = smoke
        self.c = Controller(self, smoke=smoke)
        self.p = self.c.prefs
        self.t = self.c.tr3
        self.images, self.requested = {}, set()
        self.failures = {}
        self.net = QNetworkAccessManager(self)
        self.pending = 0
        available=self.screen().availableGeometry()
        self.resize(min(1160,available.width()-20),min(710,available.height()-46))
        self.setMinimumSize(760,490)
        self.build()
        self.c.changed.connect(self.draw)
        self.thumbs = QTimer(self)
        self.thumbs.timeout.connect(self.request_images)
        if not smoke:
            self.thumbs.start(300)
        self.shortcut = QShortcut(QKeySequence("Ctrl+Return"),self)
        self.shortcut.activated.connect(lambda:self.act("load"))

    def request_images(self):
        first = max(0,self.table.rowAt(0))
        for key in self.keys[first:first+16]:
            if self.pending >= 4:
                break
            if key in self.images or monotonic() < self.failures.get(key,(0,0))[1]:
                continue
            if key in self.requested or not re.fullmatch(r"[\w-]{11}",key):
                continue
            self.requested.add(key)
            self.pending += 1
            req = QNetworkRequest(QUrl(f"https://i.ytimg.com/vi/{key}/mqdefault.jpg"))
            req.setTransferTimeout(8000)
            reply = self.net.get(req)
            reply.finished.connect(lambda k=key,r=reply:self.loaded(k,r))

    def loaded(self,key,reply):
        self.pending -= 1
        self.requested.discard(key)
        pix = QPixmap()
        if key in self.c.records and pix.loadFromData(reply.readAll()):
            self.failures.pop(key,None)
            if len(self.images) >= 128:
                self.images.pop(next(iter(self.images)))
            self.images[key] = pix.scaledToWidth(288, Qt.SmoothTransformation)
            self.table.viewport().update()
        elif key in self.c.records:
            count = min(4,self.failures.get(key,(0,0))[0]+1)
            self.failures[key] = (count,monotonic()+(2,8,30,300)[count-1])
        reply.deleteLater()

    def act(self,action):
        self.c.act(action,self.links.toPlainText())

    def pref(self,key,value):
        self.p[key]=value
        self.c.persist()
        if key in ("lang","dark"):
            QTimer.singleShot(0,self.build)
        else:
            self.draw()

    def folder(self):
        name=QFileDialog.getExistingDirectory(self,self.t("저장 폴더|Folder|文件夹"),self.p["dest"])
        if name:
            self.pref("dest",name)

    def open_folder(self):
        try:
            path=Path(self.p["dest"])
            path.mkdir(parents=True,exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        except OSError as exc:
            self.prompt("폴더 열기|Open folder|打开文件夹",str(exc))

    def prompt(self,title,message,actions=(),danger=False):
        dialog=QDialog(QApplication.activeModalWidget() or self)
        dialog.setWindowTitle("TubeDrop")
        layout=QVBoxLayout(dialog)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(16)
        heading=QLabel(self.t(title))
        heading.setObjectName("title")
        layout.addWidget(heading)
        body=QLabel()
        body.setTextFormat(Qt.PlainText)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.setWordWrap(True)
        body.setFixedWidth(380)
        body.setText(message)
        scroll=QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        height=body.heightForWidth(380)
        body.resize(380,height)
        scroll.setFixedSize(404,min(280,height+4))
        layout.addWidget(scroll)
        buttons=QHBoxLayout()
        buttons.addStretch()
        layout.addLayout(buttons)
        close=QPushButton(self.t("취소|Cancel|取消" if actions else "닫기|Close|关闭"))
        close.setObjectName("secondary")
        close.clicked.connect(dialog.reject)
        buttons.addWidget(close)
        for index,action in enumerate(actions,1):
            button=QPushButton(self.t(action))
            button.setObjectName("danger" if danger else "primary" if index==len(actions) else "quiet")
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False,result=index:dialog.done(result))
            buttons.addWidget(button)
        close.setDefault(True)
        close.setFocus()
        result=dialog.exec()
        dialog.deleteLater()
        return result

    def build(self):
        t,p=self.t,self.p
        saved=(self.links.toPlainText(),self.query.text(),self.minutes.text(),self.date.text()) if self.centralWidget() else ("","","","")
        self.dark=p["dark"]
        self.ink,self.muted,self.tint=("#f2f5ff","#a5b3c9","#233959") if self.dark else ("#16233b","#596a83","#e6efff")
        self.setStyleSheet(stylesheet(self.dark))
        if sys.platform=="win32" and sys.getwindowsversion().build>=22000:
            import ctypes
            caption=ctypes.c_uint(0x221510 if self.dark else 0xFAF5F2)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(self.winId())),35,
                                                      ctypes.byref(caption),ctypes.sizeof(caption))
            dark=ctypes.c_int(self.dark)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(self.winId())),20,
                                                      ctypes.byref(dark),ctypes.sizeof(dark))
        canvas=QWidget()
        canvas.setObjectName("central")
        self.setCentralWidget(canvas)
        main=QVBoxLayout(canvas)
        main.setContentsMargins(16,12,16,8)
        main.setSpacing(8)

        def row(layout):
            line=QHBoxLayout()
            line.setSpacing(8)
            layout.addLayout(line)
            return line

        def card(layout,weight=0):
            box=QFrame()
            box.setObjectName("card")
            layout.addWidget(box,weight)
            section=QVBoxLayout(box)
            section.setContentsMargins(12,12,12,12)
            section.setSpacing(8)
            return section

        def label(layout,text,name="muted",weight=0):
            obj=QLabel(t(text))
            obj.setObjectName(name)
            obj.setTextFormat(Qt.PlainText)
            layout.addWidget(obj,weight)
            return obj

        def button(layout,text,fn,symbol="",name="quiet"):
            b=QPushButton(t(text))
            b.setObjectName(name)
            if symbol:
                b.setIcon(icon(symbol,self.dark,name=="primary"))
                b.setIconSize(QSize(18,18))
            b.clicked.connect(lambda checked=False:fn())
            b.setFocusPolicy(Qt.TabFocus)
            b.setCursor(Qt.PointingHandCursor)
            layout.addWidget(b)
            return b

        def combo(layout,key,values,labels=None):
            obj=Choice()
            obj.addItems([t(x) for x in (labels or values)])
            obj.setMinimumContentsLength(4)
            obj.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            obj.setCurrentIndex(values.index(p[key]))
            obj.currentIndexChanged.connect(lambda i:self.pref(key,values[i]))
            layout.addWidget(obj,1)
            return obj

        head=row(main)
        logo=label(head,"")
        logo.setPixmap(icon("logo").pixmap(QSize(36,36),self.devicePixelRatioF()))
        label(head,"TubeDrop","brand")
        head.addStretch(10)
        combo(head,"lang",LANG).setMinimumWidth(118)
        button(head,"라이트|Light|浅色" if self.dark else "다크|Dark|深色",
               lambda:self.pref("dark",not self.dark),"sun" if self.dark else "moon")
        tools=button(head,"도구|Tools|工具",lambda:None,"settings")
        tools.setObjectName("tools")
        menu=QMenu(tools)
        for title,action in [("도구 준비|Get tools|获取工具","install"),
                             ("도구 업데이트|Update tools|更新工具","update"),
                             ("앱 버전 확인|Check version|检查版本","check")]:
            symbol={"install":"download","update":"update","check":"info"}[action]
            item=menu.addAction(icon(symbol,self.dark),t(title))
            item.triggered.connect(lambda checked=False,a=action:self.c.tools(a))
        menu.addSeparator()
        menu.addAction(icon("history",self.dark),t("다운로드 기록|Download history|下载记录")).triggered.connect(self.show_history)
        menu.addAction(icon("info",self.dark),t("이용 안내|Usage guide|使用说明")).triggered.connect(
            lambda:self.prompt("이용 안내|Usage guide|使用说明",t("저장 권한이 있는 영상만 이용하세요.\n링크를 한 줄에 하나씩 입력한 뒤 Ctrl+Enter로 목록에 추가하세요.|Only save videos you have permission to download.\nEnter one link per line and press Ctrl+Enter to add them.|请仅保存获授权的视频。\n每行输入一个链接，按 Ctrl+Enter 添加。")))
        menu.addSeparator()
        auto=menu.addAction(t("시작 시 업데이트 확인|Check on startup|启动时检查更新"))
        auto.setCheckable(True)
        auto.setChecked(p.get("updates",True))
        auto.toggled.connect(lambda value:self.pref("updates",value))
        tools.setMenu(menu)

        line=row(card(main))
        self.links=Links()
        self.links.setFixedHeight(52)
        self.links.setPlaceholderText(t("YouTube 영상 · 채널 · 재생목록 링크를 한 줄에 하나씩 입력하세요|Paste or drop one YouTube link per line|每行粘贴一个 YouTube 链接"))
        self.links.setPlainText(saved[0])
        self.links.setToolTip(t("Ctrl+Enter로 목록 추가|Ctrl+Enter to add links|Ctrl+Enter 添加链接"))
        line.addWidget(self.links,1)
        button(line,"붙여넣기|Paste|粘贴",lambda:self.links.appendPlainText(QApplication.clipboard().text().strip()),"paste")
        button(line,"목록 추가|Add links|添加列表",lambda:self.act("load"),"plus","primary")

        body=row(main)
        main.setStretchFactor(body,1)
        body.setSpacing(12)
        left=card(body,1)
        title=row(left)
        self.heading=label(title,"다운로드 목록|Downloads|下载列表","title",1)
        button(title,"상세 조회|Details|详情",lambda:self.act("details"),"","secondary")
        button(title,"선택|Select|选择",lambda:self.choose(True))
        button(title,"해제|Reset|取消",lambda:self.choose(False))
        button(title,"",self.clear_list,"trash").setToolTip(t("목록 비우기|Clear list|清空列表"))
        filters=row(left)
        self.query,self.minutes,self.date=QLineEdit(),QLineEdit(),QLineEdit()
        self.query.addAction(icon("search",self.dark),QLineEdit.LeadingPosition)
        for field,placeholder,width,value in zip((self.query,self.minutes,self.date),
                ("제목 또는 채널|Title or channel|标题或频道","최소 길이(분)|Min. minutes|最短时长(分)","시작일|From date|起始日期"),
                (0,116,128),saved[1:]):
            field.setPlaceholderText(t(placeholder))
            field.setText(value)
            field.setClearButtonEnabled(True)
            if width:
                field.setFixedWidth(width)
            filters.addWidget(field)
            field.textChanged.connect(self.draw)

        self.date.setToolTip(t("시작일|From date|起始日期")+" · 2026-01-31")
        table=self.table=VideoTable(0,5)
        table.setHorizontalHeaderLabels(["✓",t("영상  /  채널|Video  /  Channel|视频 / 频道"),t("길이|Length|时长"),t("게시일|Date|日期"),t("상태|Status|状态")])
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(64)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        for col,width in [(0,34),(2,76),(3,104),(4,98)]:
            table.setColumnWidth(col,width)
        table.setItemDelegateForColumn(1,VideoCell(self))
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.NoSelection)
        table.setShowGrid(False)
        table.cellClicked.connect(lambda r,col:self.toggle(r) if col else None)
        table.setContextMenuPolicy(Qt.CustomContextMenu)
        table.customContextMenuRequested.connect(self.manage)
        table.itemChanged.connect(self.check)
        table.horizontalHeader().sectionClicked.connect(lambda i:self.choose(True) if i==0 else None)
        left.addWidget(table,1)
        self.empty=label(left,"","muted",1)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        self.stats=label(left,"","metric")
        self.stats.setWordWrap(True)

        self.right=QFrame()
        self.right.setObjectName("card")
        self.right.setFixedWidth(272)
        body.addWidget(self.right)
        right=QVBoxLayout(self.right)
        right.setContentsMargins(12,12,12,8)
        label(right,"저장 설정|Output|保存设置","title")
        area=QScrollArea()
        area.setFrameShape(QFrame.NoFrame)
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; }")
        inner=QWidget()
        inner.setAutoFillBackground(False)
        output=QVBoxLayout(inner)
        output.setContentsMargins(0,0,3,0)
        output.setSpacing(4)
        area.setWidget(inner)
        right.addWidget(area,100)
        for name,key,values,labels in [
            ("형식|Format|格式","mode",list(engine.MODES),["1080p","720p","최고 화질|Best|最高画质","MP3","자막|Subtitles|字幕"]),
            ("파일명|Name|文件名","naming",["title","date","channel"],["제목|Title|标题","날짜 + 제목|Date + title|日期 + 标题","채널 + 제목|Channel + title|频道 + 标题"]),
            ("폴더 분류|Group|分类","group",["none","channel","year"],["없음|None|无","채널|Channel|频道","연도|Year|年份"]),
            ("동시 저장|Parallel|并发数","workers",["1","2","3"],None)]:
            f=row(output)
            label(f,name).setFixedWidth(68)
            combo(f,key,values,labels)
        area.setMaximumHeight(inner.sizeHint().height()+4)
        area.setMinimumHeight(44)
        loc=row(right)
        label(loc,"저장 폴더|Folder|保存目录","muted",1)
        button(loc,"열기|Open|打开",self.open_folder,"folder")
        button(loc,"변경|Change|更改",self.folder,"","secondary")
        self.dest=FolderPath()
        self.dest.setObjectName("muted")
        self.dest.setTextFormat(Qt.PlainText)
        right.addWidget(self.dest)
        self.dest.setMinimumHeight(20)
        self.dest.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.dest.setTextInteractionFlags(Qt.TextSelectableByMouse)
        right.addStretch(1)
        right.setSpacing(4)
        self.progress=label(right,"","metric")
        self.bar=QProgressBar()
        self.bar.setRange(0,1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.animate=QPropertyAnimation(self.bar,b"value",self.bar)
        self.animate.setDuration(140)
        self.animate.setEasingCurve(QEasingCurve.OutCubic)
        button(right,"선택 항목 저장|Save selected|下载所选",lambda:self.act("save"),"download","primary").setMinimumHeight(44)
        right.insertWidget(right.count()-1,self.bar)
        control=row(right)
        button(control,"실패 재시도|Retry failed|重试失败项",lambda:self.act("retry"),"retry")
        button(control,"중지|Stop|停止",self.c.cancel,"stop")
        footer=row(main)
        self.note=label(footer,"","muted",1)
        self.note.setMinimumWidth(0)
        self.note.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.verify=button(footer,"본인 확인|Verify|身份验证",self.c.verify,"","primary")
        button(footer,"오류 보기|Errors|查看错误",lambda:self.prompt("오류 내역|Errors|错误记录","\n".join(self.c.errors[-5:]) or t("오류 없음|No errors|暂无错误")))
        self.keys=[]
        self.cache={}
        table.verticalScrollBar().valueChanged.connect(self.render_rows)
        table.verticalScrollBar().rangeChanged.connect(self.render_rows, Qt.QueuedConnection)
        self.draw()

    def manage(self,pos):
        row=self.table.rowAt(pos.y())
        if row<0:
            return
        key=self.keys[row]
        state=self.c.records[key].get("status")
        menu=QMenu(self)
        if state in ACTIVE:
            action="resume" if state=="paused" else "pause"
            label="재개|Resume|继续" if action=="resume" else "일시정지|Pause|暂停"
            menu.addAction(self.t(label),lambda:self.c.work.control(key,action))
            menu.addAction(self.t("이 항목 중지|Stop item|停止此项"),lambda:self.c.work.control(key,"stop"))
        menu.addAction(self.t("다운로드 기록|Download history|下载记录"),self.show_history)
        menu.exec(self.table.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def show_history(self):
        t=self.t
        dialog=QDialog(self)
        dialog.setWindowTitle(t("다운로드 기록|Download history|下载记录"))
        layout=QVBoxLayout(dialog)
        rows=list(self.c.history)
        table=QTableWidget(len(rows),4)
        table.setHorizontalHeaderLabels([t(x) for x in ("날짜|Date|日期","형식|Format|格式","제목|Title|标题","파일|File|文件")])
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch)
        table.setColumnWidth(0,155)
        table.setColumnWidth(3,200)
        for i,(date,key,mode,title,path) in enumerate(rows):
            for j,value in enumerate((date,mode,title,Path(path).name)):
                cell=QTableWidgetItem(value)
                cell.setToolTip(path)
                table.setItem(i,j,cell)
        layout.addWidget(table)
        def reveal():
            i=table.currentRow()
            if i<0:
                return
            path=Path(rows[i][4])
            if path.is_file():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
            else:
                self.prompt("다운로드 기록|Download history|下载记录",t("파일을 찾을 수 없습니다.|File missing.|文件不存在。"))
        def forget():
            if self.prompt("기록 지우기|Clear history|清除记录",t("저장된 파일은 유지됩니다.|Saved files will be kept.|已保存的文件将保留。"),("기록 지우기|Clear history|清除记录",),True):
                self.c.history=[h for h in self.c.history if h not in rows]
                self.c.persist()
                dialog.accept()
        for title,slot in [("폴더 열기|Open folder|打开文件夹",reveal),("기록 지우기|Clear history|清除记录",forget)]:
            button=QPushButton(t(title))
            button.clicked.connect(slot)
            layout.addWidget(button)
        dialog.resize(740,420)
        dialog.exec()
        dialog.deleteLater()

    def clear_list(self):
        self.c.clear()
        if not self.c.records:
            self.images.clear()
            self.failures.clear()

    def choose(self,visible):
        self.c.selected.clear()
        if visible:
            self.c.selected.update(self.keys)
        self.c.persist()
        self.draw()

    def toggle(self,index):
        self.c.selected.symmetric_difference_update([self.keys[index]])
        self.c.persist()
        self.draw()

    def check(self,item):
        if item.column()==0 and (item.checkState()==Qt.Checked)!=(self.keys[item.row()] in self.c.selected):
            self.toggle(item.row())

    def render_rows(self):
        c,t=self.c,self.t
        table=self.table
        table.blockSignals(True)
        table.setUpdatesEnabled(False)
        try:
            first = max(0,table.rowAt(0))
            rows = range(max(0,first-5),min(len(self.keys),first+table.viewport().height()//64+12))
            for i in self.cache.keys()-set(rows):
                self.cache.pop(i)
                if i < table.rowCount():
                    for j in range(5):
                        table.takeItem(i,j)
            for i in rows:
                k=self.keys[i]
                r=c.records[k]
                length=r.get("duration") or 0
                d=r.get("date") or ""
                day=(("≈" if r.get("date_approx") else "")+d) if d else "—"
                state=r.get("status","idle")
                m=c.progress.get(k) if state in ACTIVE else None
                status=f"{m.pct:.1f}%" if m and state!="paused" else t(STATUS.get(state,state))
                title=r.get("title") or k
                channel=r.get("channel") or "—"
                tip="\n".join([title,channel,day,m.detail if m else status])
                signature=(k,tip,length,k in c.selected,status)
                if self.cache.get(i)==signature and table.item(i,0):
                    continue
                self.cache[i]=signature
                for j,value in enumerate(["",title,clock(length) if length else "—",day,status]):
                    cell=table.item(i,j)
                    if cell is None:
                        cell=QTableWidgetItem()
                        table.setItem(i,j,cell)
                    cell.setData(Qt.UserRole,k)
                    cell.setText(value)
                    cell.setTextAlignment(Qt.AlignCenter)
                    cell.setToolTip(tip)
                    cell.setBackground(QColor(self.tint) if k in c.selected else QColor(Qt.transparent))
                    if j==0:
                        cell.setCheckState(Qt.Checked if k in c.selected else Qt.Unchecked)
        finally:
            table.setUpdatesEnabled(True)
            table.blockSignals(False)

    def draw(self,*args):
        c,t=self.c,self.t
        query=self.query.text().strip().casefold()
        minutes=self.minutes.text()
        minimum=int(minutes)*60 if re.fullmatch("[0-9]{1,6}",minutes) else 0
        date=self.date.text().replace("-","").strip()
        keys=[k for k,r in c.records.items() if query in ((r.get("title") or k)+" "+(r.get("channel") or "")).casefold()
              and (r.get("date") or "")>=date and (r.get("duration") or 0)>=minimum]
        c.visible=set(keys)
        table=self.table
        if keys!=self.keys:
            self.keys=keys
            table.setRowCount(len(keys))
        self.render_rows()
        table.setVisible(bool(keys))
        self.empty.setVisible(not keys)
        if not keys:
            msg=t("아직 목록이 비어 있어요\n위 입력란에 링크를 붙여넣고 Ctrl+Enter를 누르세요|No videos yet\nPaste links above and press Ctrl+Enter|列表为空\n请在上方粘贴链接并按 Ctrl+Enter")
            if c.records:
                msg=t("조건에 맞는 영상이 없어요|No matches|没有匹配的视频")
            elif c.work.busy():
                msg=t("목록을 불러오는 중…|Reading links…|正在获取列表…")
            elif c.lookup_errors:
                msg=c.lookup_message()
            self.empty.setText(msg)
        sizes=[(c.progress[k].size if k in c.progress and c.progress[k].size and c.records[k].get("status") in ACTIVE
                else estimate(c.records[k],self.p["mode"])) for k in c.selected if k in c.records]
        known=sum(bool(x) for x in sizes)
        size=fmt_size(sum(sizes)) if known else "—"
        if 0<known<len(sizes):
            size+=f" ({known}/{len(sizes)})"
        self.stats.setText(t("표시|Shown|显示")+f" {len(keys)}/{len(c.records)}    "+t("선택|Selected|已选")+f" {len(sizes)}    ≈ {size}")
        done=sum(c.records[k].get("status") not in ACTIVE for k in c.session if k in c.records)
        fraction=sum(c.progress[k].pct/100 for k in c.session if k in c.progress and k in c.records and c.records[k].get("status") in ACTIVE)
        percent=100*(done+fraction)/max(1,len(c.session))
        self.stats.setVisible(bool(c.records))
        self.bar.setVisible(bool(c.session))
        self.progress.setVisible(bool(c.session))
        self.progress.setText(f"{percent:.1f}%     {done} / {len(c.session)}")
        target=round(percent*10)
        if self.animate.endValue()!=target:
            self.animate.stop()
            self.animate.setStartValue(self.bar.value())
            self.animate.setEndValue(target)
            self.animate.start()
        if self.dest.toolTip()!=self.p["dest"]:
            self.dest.setPath(self.p["dest"])
        self.verify.setVisible(bool(c.blocked))
        msg=c.note or ""
        self.note.setText(msg)
        self.note.setToolTip(msg)

    def closeEvent(self,event):
        if self.c.close_ok():
            event.accept()
        else:
            event.ignore()


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app=QApplication(sys.argv)
    app.setStyle("Fusion")
    smoke="--smoke" in sys.argv
    window=Window(smoke)
    window.show()
    if smoke:
        app.processEvents()
        key="abcdefghijk"
        window.c.records[key]=dict(id=key,title="UI 테스트",duration=120)
        window.draw()
        window.toggle(0)
        assert key in window.c.selected
        window.minutes.setText("3")
        assert not window.keys
        window.minutes.clear()
        for lang in LANG:
            window.p.update(lang=lang,dark=not window.dark)
            window.build()
            app.processEvents()
            assert window.keys==[key]
        window.close()
        return 0
    return app.exec()


if __name__=="__main__":
    sys.exit(main())
