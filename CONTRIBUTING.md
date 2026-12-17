# 一起做圓圓 🐾 家人參與指南

謝謝你想一起做！不管你會不會寫程式，這裡都有你的位置。圓圓是我們家共同的作品，每個人的想法都算數。

## 💬 不寫程式的參與方式（最重要！）

### 試玩回報
玩完圓圓後，開一個「💬 試玩感想」Issue，寫下：
- 你用什麼手機玩、操作順不順
- 哪個互動最喜歡、哪裡看不懂
- 長輩（或小孩）玩的時候卡在哪

範例：「媽媽用 Android 手機，餵食按鈕找得到，但不知道可以拖曳旋轉圓圓，建議加提示。」

### 提新想法
開一個「💡 新想法」Issue，寫下你想要的互動/場景/裝扮/對白。畫圖拍照貼上來也可以！

範例：「想幫圓圓加一個『散步』互動：她在公園草地上跑，家人打卡散步時觸發。」

### 回報問題
看到畫面壞掉、按了沒反應，開「🐛 問題回報」Issue，附上截圖和你按了什麼，幫助最大。

## ✍️ 改對白和文案（入門第一步）

圓圓說的話、按鈕文字、日記文案都在 `src/template.html` 裡。用 GitHub 網頁直接編輯就可以：

1. 打開 `src/template.html`，按鉛筆圖示編輯
2. 找到想改的那句話，改掉
3. 送出時選「Create a new branch」並開 Pull Request，Lu 會看過再合併

改完記得在 PR 說明寫一句改了什麼。不確定怎麼改，先開 Issue 討論也很好。

## 🛠️ 寫程式的參與方式

```bash
git clone https://github.com/luyisean/yuanyuan.git
cd yuanyuan/src
npm install
node build.mjs     # 打包出根目錄 index.html
```

- 介面/邏輯/對白：`src/template.html`
- 3D 圓圓/互動/劇場：`src/pet3d.js`
- 模型：`assets/pomeranian-lite.glb`（Blender 腳本在 `blender/`）

改完重跑 `node build.mjs`，確認根目錄 `index.html` 更新，用瀏覽器打開試玩沒問題再送 PR。

### 提交流程
1. 從 `main` 開一個新 branch（例如 `feature/walk-animation`、`fix/button-size`）
2. 修改、build、自己試玩確認
3. 開 Pull Request，說明改了什麼、怎麼試的（有截圖更好）
4. Lu 審核合併後，GitHub Pages 會自動更新試玩連結

### 小約定
- 一次 PR 做一件事，比較好審核
- 長輩友善優先：大按鈕、少打字、文字看得懂
- 不懲罰玩家：圓圓不會死、不會生病責備家人，只有想念和撒嬌
- 不確定就先開 Issue 聊聊，不用怕想法不成熟

## ❓ 卡住了？

在 Issue 裡留言或家庭群組問都可以。第一次用 GitHub 的家人，開 Issue 只要按綠色「New issue」按鈕，選一個模板，照欄位填就好。
