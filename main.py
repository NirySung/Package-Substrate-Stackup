import ttkbootstrap as tb

from ui_theme import THEME_NAME
from app import App

if __name__ == "__main__":
    root = tb.Window(themename=THEME_NAME)
    App(root)
    root.mainloop()
