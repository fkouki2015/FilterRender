import hou
import os
import time
import cv2
from PySide6 import QtWidgets, QtCore, QtGui
import subprocess

# --------------------------------- フィルタ関数 ---------------------------------
class FilterFunction():
    """フィルタ関数をここに追加"""
    @staticmethod
    def stylization(img): # スタイライズ
        return cv2.stylization(img, sigma_s=80, sigma_r=0.5)

    @staticmethod
    def pencil_sketch(img): # 鉛筆スケッチ
        gray, color = cv2.pencilSketch(img, sigma_s=60, sigma_r=0.07, shade_factor=0.05)
        return color

    @staticmethod
    def detail_enhance(img): # ディテール強調
        return cv2.detailEnhance(img, sigma_s=10, sigma_r=0.15)

    @staticmethod
    def oil_painting(img): # 油絵風
        size = 5
        dynRatio = 4
        return cv2.xphoto.oilPainting(img, size, dynRatio)



class Worker(QtCore.QThread):
    """別スレッド処理用クラス"""
    log_signal = QtCore.Signal(str)
    preview_signal = QtCore.Signal(str)

    def __init__(self, render_rop, filter_fn, current_frame):
        super().__init__()
        self.rop = render_rop
        self.filter_fn = filter_fn
        self.current_frame = current_frame
        self.cancelled = False

    def run(self):
        output_dir = os.path.expandvars('$HIP/temp')
        os.makedirs(output_dir, exist_ok=True)

        # ROP設定 --------------------------------
        self.rop.parm('outputimage').set('$HIP/temp/karma_$F.png')

        trange = int(self.rop.parm('trange').eval())
        if trange == 0:
            start = end = self.current_frame
            inc = 1
        else:
            start = int(self.rop.parm('f1').eval())
            end   = int(self.rop.parm('f2').eval())
            inc   = int(self.rop.parm('f3').eval())

        # フレームループ --------------------------------
        filtered_path_list = []
        try:
            for f in range(start, end + 1, inc):
                if self.cancelled:
                    break
                self.log_signal.emit(f'Processing frame {f}')

                # レンダリング --------------------------------
                karma_path = os.path.expandvars(f'$HIP/temp/karma_{f}.png')
                if not os.path.exists(karma_path):
                    self.rop.render(frame_range=(f, f, 1))
                
                while not os.path.exists(karma_path): # レンダリング完了まで待機
                    if self.cancelled:
                        break
                    time.sleep(0.1)
                self.log_signal.emit(f'Rendered frame {f}')

                # フィルター処理 --------------------------------
                filtered_path = os.path.expandvars(f'$HIP/temp/filtered_{f:04d}.png')

                for _ in range(100): # 画像が生成されるまで待機
                    if self.cancelled:
                        break
                    img = cv2.imread(karma_path)
                    if img is not None and img.size != 0:
                        break
                    time.sleep(0.1)

                if img is None or img.size == 0: # 画像読み込み失敗
                    self.log_signal.emit(f'Failed to read image: {karma_path}')
                    continue

                try:
                    filtered_img = self.filter_fn(img)
                except cv2.error as e:
                    self.log_signal.emit(f'Failed to process frame {f}: {e}')
                    continue

                cv2.imwrite(filtered_path, filtered_img)
                while not os.path.exists(filtered_path): # フィルタ処理完了まで待機
                    if self.cancelled:
                        break
                    time.sleep(0.1)
                self.log_signal.emit(f'Finished frame {f}')

                # プレビュー更新 --------------------------------
                self.preview_signal.emit(filtered_path)

                os.remove(karma_path) # 元画像削除
                filtered_path_list.append(filtered_path)
                
        finally:
            subprocess.Popen(['mplay', '-r', str(24 // inc)] + filtered_path_list)



class FilterTool(QtWidgets.QDialog):

    def __init__(self):
        super().__init__(hou.qt.mainWindow())
        self.setWindowTitle('Filter Render Tool')
        self.setMinimumWidth(530)
        
        self.render_rop = None
        self.rop_path = None
        self.pixmap = None
        self.worker = None
        self.setup_ui()

    def setup_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setSpacing(10)

        # ROP選択 -----------------------------------------
        self.rop_display = QtWidgets.QLineEdit()
        self.rop_display.setReadOnly(True)
        # ROPが選択されていれば表示
        self.rop_path = hou.selectedNodes()[0].path() if hou.selectedNodes() else None
        if self.rop_path and 'rop' in hou.node(self.rop_path).type().name():
            self.render_rop = hou.node(self.rop_path)
            self.rop_display.setText(self.rop_path)
        else:
            self.rop_display.setText('Not Selected')

        rop_btn = QtWidgets.QPushButton('Select Render ROP')
        rop_btn.clicked.connect(self.select_rop)

        rop_row = QtWidgets.QHBoxLayout()
        rop_row.addWidget(self.rop_display)
        rop_row.addWidget(rop_btn)
        root.addLayout(rop_row)

        # フィルタ選択 --------------------------------
        filter_label = QtWidgets.QLabel('Filter')
        filter_label.setFixedHeight(20)
        root.addWidget(filter_label)

        self.filter_combo = QtWidgets.QComboBox()
        for fn in dir(FilterFunction):
            if not fn.startswith('_'):
                self.filter_combo.addItem(fn)
        root.addWidget(self.filter_combo)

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
        if self.worker:
            self.worker.cancelled = True
            self.log_display.append('Cancelled')

    def select_rop(self):
        self.rop_path = hou.ui.selectNode(title='Select Render ROP')
        if self.rop_path:
            self.render_rop = hou.node(self.rop_path)
            self.rop_display.setText(self.rop_path)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.pixmap is not None:
            self.preview.setPixmap(self.pixmap.scaled(self.preview.size(), QtCore.Qt.KeepAspectRatio))

    def update_preview(self, path):
        QtGui.QPixmapCache.remove(path) # キャッシュ削除
        self.pixmap = QtGui.QPixmap(path)
        self.preview.setPixmap(self.pixmap.scaled(self.preview.size(), QtCore.Qt.KeepAspectRatio))
        self.preview.repaint()
    
    def on_render_finished(self, worker):
        self.render_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)

        self.log_display.append('All done!')
        self.log_display.append('Opening MPlay...')
        
    def render(self):
        if not self.render_rop or 'rop' not in self.render_rop.type().name():
            hou.ui.displayMessage('Render ROP is not selected', severity=hou.severityType.Warning)
            return

        # ボタン状態の更新 --------------------------------
        self.render_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        
        # 別スレッドでレンダリング --------------------------------
        filter_fn = getattr(FilterFunction, self.filter_combo.currentText())
        self.worker = Worker(self.render_rop, filter_fn, int(hou.frame()))
        self.worker.log_signal.connect(lambda msg: self.log_display.append(msg))
        self.worker.preview_signal.connect(lambda path: self.update_preview(path))
        self.worker.finished.connect(lambda: self.on_render_finished(self.worker))
        self.worker.start()



dialog = FilterTool()
dialog.show()