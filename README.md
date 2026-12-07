# Package Substrate Stackup（SpaceClaim SBT 疊構工具）

ANSYS SpaceClaim 2022 R2 的 SBT（基板）疊構腳本，以及產生腳本用的 GUI：
輸入基板層數與每層名稱 / 厚度 / 顏色，產生 SpaceClaim Script Editor 可直接執行的命名腳本。

## 檔案

| 類別 | 檔案 | 在哪裡執行 |
| --- | --- | --- |
| SpaceClaim 腳本 | `sbt_name.py`：Body 命名 + 上色 + Named Selection | SpaceClaim Script Editor |
| | `sbt_slice.py`：依各層厚度建立基準面 | SpaceClaim Script Editor |
| GUI | `main.py`、`app.py`、`ui_theme.py` | 一般 Python 3.11+ |
| 共用核心 | `stackup_script.py`（層角色、驗證、腳本產生）、`paths.py` | — |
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
3. 選 `Body Order`，下方即時預覽腳本
4. `Copy Script` 貼到 SpaceClaim Script Editor 執行，或 `Generate SpaceClaim Script (.py)` 存檔；
   之後可用 `Load Script` 讀回（也可讀 `sbt_name.py` / `sbt_slice.py`）

輸出位置：程式（或 EXE）同層的 `SBT_Script_YYYYMMDD_HHMM\sbt_name_<層數>L_YYYYMMDD_HHMM.py`；
該位置不可寫入時會請你另選資料夾。

## 層規則

層角色由位置決定，優先序與表格底色一致：

| 位置 | 角色 | 預設名稱 | 預設厚度 (µm) | 預設顏色 | 底色 |
| --- | --- | --- | --- | --- | --- |
| 中央層 | Core | `Core` | 1280 | Blue | 淡藍 |
| L01 / LN | SR | `SR1` / `SR2` | 15 | DarkGreen | 淡綠 |
| 偶數層 | Cu | `CuL1`… | 18（Core 上下相鄰 25） | Yellow | 淡銅 |
| 其餘奇數層 | PP | `PP1`… | 35 | Magenta | 白 |

N = 4 時預設值與 `sbt_name.py` 完全相同。

- **Auto Name Pattern**：名稱與顏色依上表重排，厚度不動。
- **Mirror Symmetric**：上半部厚度與顏色鏡射到下半部；名稱各層唯一，不鏡射。
- **Fill Copper Thickness**：Cu 層填共同厚度，center-1 / center+1 填特殊厚度（不會改到 Core）。
- **Body Order**：
  - `Body list order`：依模型 Body 清單順序（同 `sbt_name.py`）
  - `Reversed list`：命名上下顛倒時用
  - `Sort by Z height`：依 Body 的 Z 中心高度排序，最高 = L01

## 產生的腳本

- 邏輯與 `sbt_name.py` 相同，寫法相容 SpaceClaim 的 IronPython 2.7（不用 f-string）。
- 模型 Body 數量與層數不符時只印訊息、不改名。
- 名稱限英文字母、數字、`_ - .`，不可重複；顏色為 .NET 具名顏色（`Color.FromName`）。

## 打包 EXE

```bash
python build.py
```

輸出 `dist/SpaceClaim SBT Stackup Builder.exe`。
