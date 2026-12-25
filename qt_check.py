"""Run in a fresh process per display scale. No user state or live video requests."""
import base64
import os
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtTest import QTest
import engine
from TubeDrop import Window, LANG, Choice
from PySide6.QtCore import QTimer, QPoint
from PySide6.QtWidgets import QMenu

def check_popup(popup, panel):
    QTest.qWait(60)
    assert popup.isVisible()
    rect=panel.rect().translated(panel.mapTo(popup,QPoint()))
    mask=popup.mask()
    print("popup bounds",popup.rect(),rect,mask.boundingRect(),flush=True)
    if os.environ["QT_SCALE_FACTOR"]=="1.25" and not hasattr(check_popup,"sample"):
        check_popup.sample=True
        buf=QBuffer()
        buf.open(QIODevice.WriteOnly)
        popup.grab().save(buf,"PNG")
        payload=base64.b64encode(bytes(buf.data())).decode()
        for i in range(0,len(payload),3000):
            print("POPCAP:",payload[i:i+3000])
    assert mask.boundingRect()==rect
    assert mask.contains(rect.center())
    for corner in (rect.topLeft(),rect.topRight(),rect.bottomLeft(),rect.bottomRight()):
        assert not mask.contains(corner)

app=QApplication([])
app.setStyle("Fusion")
w=Window(smoke=True)
w.resize(1020,660)
w.show()
c=w.c
app.processEvents()
assert not w.progress.isVisible() and not w.bar.isVisible()
workers=next(box for box in w.findChildren(Choice) if box.itemText(0)=="1")
workers.showPopup()
QTest.qWait(80)
view=workers.view()
assert view.isVisible()
check_popup(view.window(),view)
point=view.visualRect(view.model().index(1,0)).center()
QTest.mouseClick(view.viewport(),Qt.LeftButton,Qt.NoModifier,point)
assert w.p["workers"]=="2"
workers.setCurrentIndex(0)
observed=[]
def cancel_clear():
    modal=app.activeModalWidget()
    if modal:
        observed.extend(b.text() for b in modal.findChildren(QPushButton))
        QTest.keyClick(modal,Qt.Key_Escape)
QTimer.singleShot(80,cancel_clear)
w.clear_list()
assert w.t("취소|Cancel|取消") in observed and w.t("목록 비우기|Clear list|清空列表") in observed
engine.ROOT=Path("dist").resolve()
link="https://youtu.be/abcdefghijk"
w.links.setPlainText(link)
with patch.object(c.work,"add") as add:
    w.act("load")
    add.assert_called_once()
c.incoming.put(("error","","Sign in to confirm you’re not a bot"))
c.poll()
app.processEvents()
assert "본인 확인" in w.empty.text() and w.links.toPlainText()==link
c.lookup_errors.clear()
c.note=""
for i in range(560):
    key=f"{i:011d}"
    c.records[key]=dict(id=key,title=["현지화 품질을 높이는 번역 검수 과정","Designing a soundscape","게임 개발자의 AI 활용 사례","Building immersive worlds"][i%4],
                        channel="TubeDrop Studio",date="20261224",duration=10511+i,status="idle")
key="00000000000"
c.records[key]["status"]="running"
c.session.add(key)
c.incoming.put(("progress",key,"TD|v|1050|10000|0|200|42|0"))
c.poll()
w.draw()
QTest.qWait(240)
assert w.table.rowCount()==560 and w.table.item(0,2).text()=="2:55:11"
assert w.bar.value()==105
QTest.mouseClick(w.table.viewport(),Qt.LeftButton,Qt.NoModifier,w.table.visualItemRect(w.table.item(0,1)).center())
assert key in c.selected
w.query.setText("soundscape")
assert len(w.keys)==140
w.query.clear()
scale=float(os.environ["QT_SCALE_FACTOR"])
for lang in LANG:
    w.p.update(lang=lang,dark=lang=="English")
    w.build()
    assert w.links.toPlainText()==link
    QTest.qWait(200)
    choices=w.centralWidget().findChildren(Choice)
    assert len(choices)==5
    for choice in choices:
        choice.showPopup()
        check_popup(choice.view().window(),choice.view())
        choice.hidePopup()
    tools=w.centralWidget().findChild(QPushButton,"tools")
    menu=tools.menu()
    menu.popup(tools.mapToGlobal(tools.rect().bottomLeft()))
    check_popup(menu,menu)
    menu.hide()
    for editor in (w.links,w.query,w.minutes,w.date):
        edit_menu=editor.createStandardContextMenu()
        edit_menu.popup(editor.mapToGlobal(QPoint()))
        check_popup(edit_menu,edit_menu)
        edit_menu.close()
        edit_menu.deleteLater()
    opened=[]
    def close_menu():
        popup=app.activePopupWidget()
        if isinstance(popup,QMenu):
            opened.append(popup.mask().contains(popup.rect().center()) and not popup.mask().contains(QPoint()))
            popup.close()
    QTimer.singleShot(120,close_menu)
    w.manage(w.table.visualItemRect(w.table.item(0,1)).center())
    assert opened==[True]
    assert w.table.rowCount()==560
    assert w.table.columnWidth(1)>100
    for button in w.findChildren(QPushButton):
        if button.isVisible():
            assert button.width()>=button.minimumSizeHint().width()-1,button.text()
    if (scale==1.25 and lang=="한국어") or (scale==1.5 and lang=="English"):
        pix=w.grab()
        assert pix.width()>=w.width()*scale-1
        buf=QBuffer()
        buf.open(QIODevice.WriteOnly)
        pix.scaledToWidth(1000,Qt.SmoothTransformation).save(buf,"JPG",79)
        data=base64.b64encode(bytes(buf.data())).decode()
        tag="A" if lang=="한국어" else "B"
        for i in range(0,len(data),3000):
            print(f"FRAME{tag}:",data[i:i+3000])
w.resize(850,540)
app.processEvents()
assert w.table.viewport().width()>320
assert w.dest.isVisible() and w.dest.visibleRegion().boundingRect().height()==w.dest.height()
for i in range(560,5000):
    item=f"{i:011d}"
    c.records[item]=dict(id=item,title=f"Clip {i}")
w.draw()
w.table.scrollToBottom()
QTest.qWait(100)
assert w.table.item(4999,1).text()=="Clip 4999" and len(w.cache)<60
w.query.setText("Clip 4999")
assert len(w.keys)==1 and w.table.item(0,1).text()=="Clip 4999"
w.toggle(0)
assert item in c.selected
from unittest.mock import Mock
reply=Mock()
reply.readAll.return_value=b""
w.pending=1
w.requested.add(item)
w.loaded(item,reply)
with patch.object(w.net,"get") as get:
    w.request_images()
    get.assert_not_called()
    with patch("TubeDrop.monotonic",return_value=w.failures[item][1]+1):
        w.request_images()
        get.assert_called_once()
print("PASS 5000 rows and thumbnail retry")
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    c.prefs.update(dest=tmp,mode="720p")
    saved=Path(tmp)/"old"/f"Video [{item}] 720p.mp4"
    saved.parent.mkdir()
    saved.write_bytes(b"test")
    c.incoming.put(("saved",item,("720p",str(saved))))
    c.poll()
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QTableWidget
    observed=[]
    def inspect_history():
        dialog=app.activeModalWidget()
        try:
            observed.append(dialog.findChild(QTableWidget).item(0,3).text())
        finally:
            dialog.accept()
    QTimer.singleShot(100,inspect_history)
    w.show_history()
    assert observed==[saved.name]
    with patch.object(c.work,"save") as save:
        c._save([item])
        assert not save.call_args.args[0], (c.history,c.prefs,item, saved.resolve(),Path(tmp).resolve())
        saved.unlink()
        c._save([item])
        assert save.call_args.args[0][0]["id"]==item
print("PASS history, regroup, missing file")
w.close()
print("PASS: Qt",scale,"560 items, localized error, filters, check, progress, resize")
