"""Native desktop entry point."""

import ctypes
import sys
from pathlib import Path
from tkinter import messagebox


def main():
    if sys.platform == "win32":
        ctypes.windll.user32.SetProcessDPIAware()
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel.CreateMutexW(
            None,
            False,
            "Local\\MerlinDesktop_" + str(Path(__file__).resolve()).replace("\\", "_"),
        )
        if handle and ctypes.get_last_error() == 183:
            user = ctypes.windll.user32
            user.FindWindowW.restype = ctypes.c_void_p
            window = user.FindWindowW(None, "AJA  ·  启程助手")
            if window:
                user.ShowWindow(ctypes.c_void_p(window), 9)
                user.SetForegroundWindow(ctypes.c_void_p(window))
            return
    import update_aja

    if (update_aja.ROOT / update_aja.WORK).exists():
        try:
            update_aja.apply_pending()
        except update_aja.RejectedUpdate as exc:
            messagebox.showwarning("AJA 更新未安装", str(exc))
        except Exception as exc:
            messagebox.showwarning(
                "AJA 更新未完成",
                f"{exc}\n请关闭占用文件的程序后重试。若仍失败，请将完整包解压至新目录。",
            )
    from merlin.ui.desktop import Desktop

    Desktop().mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        messagebox.showerror("AJA 启动失败", str(error))
        raise
