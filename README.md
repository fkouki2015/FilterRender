# Filter Render Tool

HoudiniのROPノードでレンダリングと同時に、OpenCV等のフィルターを適用してリアルタイムでプレビューするツールです\
レンダリングが完了したらMPlayで開きます

## 機能

- レンダー設定を自動インポート
- ドロップダウンから複数のフィルターを選択可能
- `FilterFunction` クラスにメソッドを追加するだけで独自のフィルターを適用可能

## 必要要件

- SideFX Houdini（21.0.631で動作確認済み）
- `opencv-contrib-python`（HoudiniのPython環境にインストールが必要）

## インストール

1. 以下のコマンドをコマンドプロンプトで実行して、OpenCVをインストールしてください
```bash
cd C:\Program Files\Side Effects Software\Houdini 21.0.XXX\python311
python.exe -m pip install opencv-contrib-python
```

2. シェルフに `filter_render.py` をスクリプトとして登録してください

## 使い方

1. ネットワーク上のROPノードを選択した状態でツールを起動
2. ダイアログが開いたら、ドロップダウンからフィルターを選択
3. Renderボタンをクリックしてレンダリング開始
4. 処理済みフレームがリアルタイムでプレビューされ、完了後にMPlayで開きます

## フィルターの追加

`FilterFunction` クラスにstaticメソッドを追加するだけでドロップダウンに自動追加されます

```python
class FilterFunction():
    @staticmethod
    def my_filter(img):
        # img は OpenCV 形式の BGR numpy 配列
        return cv2.bilateralFilter(img, 9, 75, 75)
```

## 初期フィルター

| 名前 | 説明 |
|---|---|
| `stylization` | スタイライズ（絵画風） |
| `pencil_sketch` | 鉛筆スケッチ |
| `detail_enhance` | エッジ強調 |
| `oil_painting` | 油絵風 |
