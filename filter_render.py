import hou
import os
import time
import cv2
from PySide6 import QtWidgets, QtCore, QtGui
import subprocess

# --------------------------------- フィルタ関数 ---------------------------------
def stylization(img):
    return cv2.stylization(img, sigma_s=80, sigma_r=0.5)


class FilterTool(QtWidgets.QDialog):

    def __init__(self, filter_fn):
        super().__init__(hou.qt.mainWindow())
        self.setWindowTitle('Filter Render Tool')
        self.setMinimumWidth(530)
        self.setup_ui()
        self.filter_fn = filter_fn

        self.render_rop = None
        self.cancelled = False
        self.pixmap = None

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

        # プレビュー --------------------------------
        self.preview_label = QtWidgets.QLabel('Preview')
        self.preview_label.setFixedHeight(20)
        root.addWidget(self.preview_label)
        
        self.preview = QtWidgets.QLabel()
        self.preview.setAlignment(QtCore.Qt.AlignCenter)
        self.preview.setMinimumHeight(300)
        self.preview.setStyleSheet('background: #000000;')
        root.addWidget(self.preview)

        # ログ表示 --------------------------------
        self.log_label = QtWidgets.QLabel('Log')
        self.log_label.setFixedHeight(20)
        root.addWidget(self.log_label)

        self.log_display = QtWidgets.QTextEdit()
        self.log_display.setReadOnly(True)
        self.log_display.setFixedHeight(100)
        root.addWidget(self.log_display)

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

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.pixmap is not None:
            self.preview.setPixmap(self.pixmap.scaled(self.preview.size(), QtCore.Qt.KeepAspectRatio))

    def render(self):
        if not self.render_rop:
            hou.ui.displayMessage('Render ROP is not selected', severity=hou.severityType.Warning)
            return

        # ボタン状態の更新 --------------------------------
        self.render_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.cancelled = False

        # 出力ディレクトリ ---------------
        output_dir = os.path.expandvars('$HIP/temp')
        os.makedirs(output_dir, exist_ok=True)

        # ROP設定 --------------------------------
        rop = self.render_rop
        rop.parm('outputimage').set('$HIP/temp/karma_$F.png')

        trange = int(rop.parm('trange').eval())
        # print(trange)
        if trange == 0:
            start = end = int(hou.frame())
            inc = 1
        else:
            start = int(rop.parm('f1').eval())
            end   = int(rop.parm('f2').eval())
            inc   = int(rop.parm('f3').eval())

        # フレームループ --------------------------------
        filtered_path_list = []
        try:
            for f in range(start, end + 1, inc):
                self.log_display.append(f'Processing frame {f}')
                if self.cancelled:
                    break

                # レンダリング --------------------------------
                hou.setFrame(f)
                rop.render(frame_range=(f, f, 1))
                karma_path = os.path.expandvars(f'$HIP/temp/karma_{f}.png')
                
                while not os.path.exists(karma_path): # レンダリング完了まで待機
                    if self.cancelled:
                        break
                    time.sleep(0.1)
                    QtWidgets.QApplication.processEvents() # フリーズ防止

                self.log_display.append(f'Rendered frame {f}')

                # フィルター処理 --------------------------------
                filtered_path = os.path.expandvars(f'$HIP/temp/filtered_{f:04d}.png')

                for _ in range(100): # 画像が生成されるまで待機
                    if self.cancelled:
                        break
                    img = cv2.imread(karma_path)
                    if img is not None and img.size != 0:
                        break
                    time.sleep(0.1)
                    QtWidgets.QApplication.processEvents()

                if img is None or img.size == 0: # 画像読み込み失敗
                    hou.ui.displayMessage(f'Failed to read image: {karma_path}', severity=hou.severityType.Warning)
                    continue

                try:
                    filtered_img = self.filter_fn(img)
                except cv2.error as e:
                    hou.ui.displayMessage(f'Failed to process frame {f}: {e}', severity=hou.severityType.Warning)
                    continue

                cv2.imwrite(filtered_path, filtered_img)
                self.log_display.append(f'Finished frame {f}')

                # プレビュー更新 --------------------------------
                QtGui.QPixmapCache.remove(filtered_path) # キャッシュ削除
                # ウィンドウサイズに合わせる
                self.pixmap = QtGui.QPixmap(filtered_path)
                self.preview.setPixmap(self.pixmap.scaled(self.preview.size(), QtCore.Qt.KeepAspectRatio))
                self.preview.repaint()
                QtWidgets.QApplication.processEvents()

                os.remove(karma_path) # 元画像削除
                filtered_path_list.append(filtered_path)
                
        finally:
            self.render_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)

            subprocess.Popen(['mplay', '-r', str(24 // inc)] + filtered_path_list)



dialog = FilterTool(filter_fn=stylization) # <= ここでフィルタ関数を渡す
dialog.show()