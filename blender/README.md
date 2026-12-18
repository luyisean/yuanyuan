# 寵物的 Blender 建模腳本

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

## 狐狸、倉鼠、兔子、貓咪（v6.4-pets）

四隻新寵物共用 `common.py`（從博美腳本整理出來的參數化建模：毛球頭身、大眼睛、愛心項圈和愛心吊牌），
每隻只有一個參數檔：`build_fox.py`、`build_hamster.py`、`build_rabbit.py`、`build_cat.py`。
它們會 `import` **同一個資料夾**裡的 `common.py`，所以請在 `blender/` 底下執行：

```bash
cd blender
blender -b --factory-startup -P build_fox.py               # 快速預覽（preview_*.png）
PET_FULL=1 blender -b --factory-startup -P build_fox.py    # 正式：render_*.png + fox.glb + fox-lite.glb
```

- 需要 Blender 4.2 LTS 以上（Cycles CPU 即可）。
- 產出寫到 `blender/out/<物種>/`（已在 `.gitignore`，不會被提交）。
- 確認造型 OK 後，把 `out/<物種>/<物種>-lite.glb` 複製到 `../assets/` 覆蓋，網頁就會用新模型（不用重跑 build，四隻是執行時外部載入）。
- mesh 名稱（`Eye_L/R`、`Pupil_*`、`EyeHL*`、`Mouth_-1/1`、`Mouth_Philtrum`、`Collar`、`Tag`）是網頁眨眼/嘴巴/吊牌名字辨識用的，改造型時請保持這些名字。
