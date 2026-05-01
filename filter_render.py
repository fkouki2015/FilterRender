import hou
import os
import time
import cv2
from PySide6 import QtWidgets, QtCore, QtGui
import subprocess

def stylization(img):
    return cv2.stylization(img, sigma_s=80, sigma_r=0.5)


class FilterTool(QtWidgets.QDialog):

    def __init__(self, filter_fn):
        super().__init__(hou.qt.mainWindow())
        self.setWindowTitle('OpenCV Filter Tool')
        self.setMinimumWidth(530)
        self.setup_ui()
        self.filter_fn = filter_fn

    def setup_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setSpacing(10)

        # ROP選択 -----------------------------------------
        self.rop_display = QtWidgets.QLineEdit('Not Selected')
        self.rop_display.setReadOnly(True)

        rop_btn = QtWidgets.QPushButton('Select Render ROP')
        rop_btn.clicked.connect(self.select_rop)

        rop_row = QtWidgets.QHBoxLayout()
        rop_row.addWidget(self.rop_display)
        rop_row.addWidget(rop_btn)
        root.addLayout(rop_row)

        # フレーム範囲 --------------------------------
        self.start_frame = QtWidgets.QSpinBox()
        self.start_frame.setRange(1, 1000)
        self.start_frame.setValue(243)
        self.end_frame = QtWidgets.QSpinBox()
        self.end_frame.setRange(1, 1000)
        self.end_frame.setValue(246)
        self.increment = QtWidgets.QSpinBox()
        self.increment.setRange(1, 100)
        self.increment.setValue(1)

        frame_row = QtWidgets.QHBoxLayout()
        frame_row.addWidget(QtWidgets.QLabel('Start:'))
        frame_row.addWidget(self.start_frame)
        frame_row.addWidget(QtWidgets.QLabel('End:'))
        frame_row.addWidget(self.end_frame)
        frame_row.addWidget(QtWidgets.QLabel('Inc:'))
        frame_row.addWidget(self.increment)
        root.addLayout(frame_row)

        # プレビュー --------------------------------
        self._preview = QtWidgets.QLabel()
        self._preview.setAlignment(QtCore.Qt.AlignCenter)
        self._preview.setMinimumHeight(300)
        self._preview.setStyleSheet('background: #000000;')
        root.addWidget(self._preview)

        # 実行/キャンセル --------------------------------
        self.render_btn = QtWidgets.QPushButton('Render')
        self.render_btn.clicked.connect(self.render)
        self.cancel_btn = QtWidgets.QPushButton('Cancel')
        self.cancel_btn.clicked.connect(self.cancel)
        self.cancel_btn.setEnabled(False)

        btn_row = QtWidgets.QHBoxLayout()
        btn_row.addWidget(self.render_btn)
        btn_row.addWidget(self.cancel_btn)
        root.addLayout(btn_row)

    def cancel(self):
        self.cancelled = True

    def select_rop(self):
        path = hou.ui.selectNode(title='Select Render ROP')
        if path:
            self.render_rop = hou.node(path)
            self.rop_display.setText(path)

    def render(self):
        if not self.render_rop:
            hou.ui.displayMessage('Render ROP is not selected', severity=hou.severityType.Warning)
            return

        # ボタン状態の更新 --------------------------------
        self.render_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.cancelled = False
        output_dir = os.path.expandvars('$HIP/temp')
        os.makedirs(output_dir, exist_ok=True)

        # ROP設定 --------------------------------
        rop = self.render_rop
        rop.parm('trange').set('off')
        rop.parm('outputimage').set('$HIP/temp/karma_$F.png')

        try:
            for f in range(self.start_frame.value(), self.end_frame.value() + 1, self.increment.value()):
                print(f'Processing frame {f}')
                if self.cancelled:
                    break

                # レンダリング --------------------------------
                hou.setFrame(f)
                rop.render(frame_range=(f, f, 1))
                karma_path = os.path.expandvars(f'$HIP/temp/karma_{f}.png')
                while not os.path.exists(karma_path):
                    if self.cancelled:
                        break
                    time.sleep(0.1)
                    QtWidgets.QApplication.processEvents() # フリーズ防止
                print(f'Rendered frame {f}')

                # フィルター処理 --------------------------------
                filtered_path = os.path.expandvars(f'$HIP/temp/filtered_{f:04d}.png')
                for _ in range(100):
                    img = cv2.imread(karma_path)
                    if img is not None and img.size != 0:
                        break
                    time.sleep(0.1)
                    QtWidgets.QApplication.processEvents()

                if img is None or img.size == 0:
                    hou.ui.displayMessage(f'Failed to read image: {karma_path}', severity=hou.severityType.Warning)
                    continue

                try:
                    filtered_img = self.filter_fn(img)
                except cv2.error as e:
                    hou.ui.displayMessage(f'Failed to process frame {f}: {e}', severity=hou.severityType.Warning)
                    continue

                cv2.imwrite(filtered_path, filtered_img)
                print(f'Processed frame {f}')

                # プレビュー更新 --------------------------------
                QtGui.QPixmapCache.remove(filtered_path) # キャッシュ削除
                pixmap = QtGui.QPixmap(filtered_path)
                self._preview.setPixmap(
                    pixmap.scaled(self._preview.size(), QtCore.Qt.KeepAspectRatio)
                )
                self._preview.repaint()
                QtWidgets.QApplication.processEvents()

                os.remove(karma_path) # 元画像削除
                
        finally:
            self.render_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)
            
            seq = os.path.expandvars('$HIP/temp/filtered_$F4.png')
            subprocess.Popen([
                'mplay', 
                '-f', str(self.start_frame.value()), str(self.end_frame.value()), str(self.increment.value()), 
                '-r', str(24//self.increment.value()),
                seq
            ])



dialog = FilterTool(filter_fn=stylization) # <= ここでフィルタ関数を渡す
dialog.show()