# Package Substrate Stackup（SpaceClaim SBT 疊構工具）

產生 ANSYS SpaceClaim 2022 R2 SBT（基板）疊構建模腳本的 GUI：
輸入基板尺寸、層數與每層名稱 / 厚度 / 顏色，產生 SpaceClaim Script Editor 可直接執行的腳本，
一次完成「由下往上逐層長出實體 → 命名 → 上色」。

## 檔案

| 類別 | 檔案 | 在哪裡執行 |
| --- | --- | --- |
| GUI | `main.py`、`app.py`、`ui_theme.py` | 一般 Python 3.11+ |
| 共用核心 | `stackup_script.py`（層角色、驗證、腳本產生、讀回腳本）、`paths.py` | — |
| 打包 | `build.py`、`requirements.txt` | — |

## GUI 啟動

```bash
pip install -r requirements.txt
python main.py
```

## 使用流程

1. 首頁輸入 `Substrate / PCB Layers`（每側 build-up 層數 N，總層數 = 2N + 1）→ `Next`
2. 表格由上往下（L01 = 最上層）填名稱、厚度、SpaceClaim 顏色；可用 Quick Actions
   （`Auto Name Pattern` / `Mirror Symmetric` / `Fill Copper Thickness`）
3. 設定 `Substrate` X / Y (mm)、`Center at origin`、`Clear existing geometry`，下方即時預覽腳本
4. `Copy Script` 貼到 SpaceClaim Script Editor 執行，或 `Generate SpaceClaim Script (.py)` 存檔；
   之後可用 `Load Script` 讀回（含基板尺寸與選項；也可讀舊版 `sbt_name.py` / `sbt_slice.py` 的層清單）

輸出位置：程式（或 EXE）同層的 `SBT_Script_YYYYMMDD_HHMM\sbt_stackup_<層數>L_YYYYMMDD_HHMM.py`；
該位置不可寫入時會請你另選資料夾。

## 層規則

層角色由位置決定，優先序與表格底色一致：

| 位置 | 角色 | 預設名稱 | 預設厚度 (µm) | 預設顏色 | 底色 |
| --- | --- | --- | --- | --- | --- |
| 中央層 | Core | `Core` | 1280 | Blue | 淡藍 |
| L01 / LN | SR | `SR1` / `SR2` | 15 | DarkGreen | 淡綠 |
| 偶數層 | Cu | `CuL1`… | 18（Core 上下相鄰 25） | Yellow | 淡銅 |
| 其餘奇數層 | PP | `PP1`… | 35 | Magenta | 白 |

N = 4（9 層）時預設名稱、厚度、顏色與原本的 `sbt_name.py` 相同。

- **Auto Name Pattern**：名稱與顏色依上表重排，厚度不動。
- **Mirror Symmetric**：上半部厚度與顏色鏡射到下半部；名稱各層唯一，不鏡射。
- **Fill Copper Thickness**：Cu 層填共同厚度，center-1 / center+1 填特殊厚度（不會改到 Core）。
## 產生的腳本

- 第一行 `# Python Script, API Version = V22`（SpaceClaim 判斷 API 版本用）。
- 表格 L01 在最上層；腳本內 `layers_bottom_to_top` 由下到上，GUI 會自動反轉。
- 每層用 `BlockBody.Create(..., ExtrudeType.ForceIndependent)` 從 Z = 0 往上疊，
  每層都是獨立實體，不需要基準面 / Split Body，也不需要事先建模。
- 建好後立刻命名（`body.Name`）並上色（.NET 具名顏色，`Color.FromName`）。
- `center_at_origin`：XY 以原點為中心；否則從 (0, 0) 開始。
- `clear_existing_geometry`：執行前 `ClearAll()` 清空目前文件（預設關閉）。
- 結束時印出實際總厚度與 GUI 計算的預期總厚度，可對照。
- 寫法相容 SpaceClaim 的 IronPython 2.7（不用 f-string），內容全 ASCII。
- 名稱限英文字母、數字、`_ - .`，不可重複。

## 打包 EXE

```bash
python build.py
```

輸出 `dist/SpaceClaim SBT Stackup Builder.exe`。
