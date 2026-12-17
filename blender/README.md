# 圓圓的 Blender 建模腳本

`build_pomeranian.py` 用 Blender Python 程式化建模做出圓圓（白色博美、圓臉大眼、紅愛心項圈+「圓」吊牌），不需要手動雕塑。

## 怎麼跑

需要 Blender 4.x：

```bash
blender --background --python build_pomeranian.py
```

- 預設是快速預覽模式（低取樣渲染）
- 正式渲染：`POM_FULL=1 blender --background --python build_pomeranian.py`
- 產出：三視圖渲染圖 + `pomeranian.glb`

試玩版用的輕量模型在 `../assets/pomeranian-lite.glb`（由完整模型減面而來，約 6 萬三角形）。

## 想改造型？

腳本裡的參數可以調整：頭身比、眼睛大小、耳朵、尾巴、項圈等。改完先跑預覽看圖，滿意再正式渲染。歡迎家人開 Issue 討論造型想法（附圓圓本尊的照片或手繪圖更好）。
