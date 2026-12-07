"""
build.py
用 PyInstaller 把 GUI 打包成 Windows exe
"""

import PyInstaller.__main__
import os

script_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(script_dir)

PyInstaller.__main__.run([
    'main.py',
    '--onefile',                              # 打包成單一 exe 檔
    '--windowed',                             # 執行時隱藏 console 視窗
    '--name=SpaceClaim SBT Stackup Builder',  # 輸出的 exe 檔名
    '--distpath=dist',                        # 輸出資料夾
    '--workpath=build',                       # 臨時編譯資料夾
    '--specpath=.',                           # spec 檔產生位置
    '--hidden-import=ttkbootstrap',           # UI 主題
    '--upx-dir=',                             # 禁用 UPX 壓縮（避免 DLL 問題）
    '--clean',                                # 打包前先清理暫存
])

print("\nBuild completed.")
print(f"EXE path: {os.path.join(script_dir, 'dist', 'SpaceClaim SBT Stackup Builder.exe')}")
