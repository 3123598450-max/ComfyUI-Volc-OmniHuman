# SPDX-License-Identifier: GPL-3.0-only
import tkinter as tk
from tkinter import messagebox, ttk
from settings import CONFIG, config, save_config

root = tk.Tk()
root.title("OmniHuman 2.0  ·  火山引擎账户")
root.resizable(False, False)
panel = ttk.Frame(root, padding=22)
panel.grid()
try:
    old = config() if CONFIG.exists() else {}
except ValueError:
    old = {}
ttk.Label(panel, text="火山引擎访问密钥", font=("Microsoft YaHei UI", 13, "bold")).grid(
    row=0, columnspan=2, sticky="w", pady=(0, 8))
ttk.Label(panel, text="使用已开通即梦 OmniHuman 2.0 的 AK / SK。密钥按当前 Windows 用户加密保存。").grid(
    row=1, columnspan=2, sticky="w", pady=(0, 12))
boxes = {}
for i, (name, label) in enumerate([("ak", "Access Key ID"), ("sk", "Secret Access Key"),
                                    ("bucket", "私有桶名称"), ("region", "桶地域 ID"),
                                    ("url", "或使用 MP3 直链")], 2):
    ttk.Label(panel, text=label).grid(row=i, column=0, sticky="w", padx=(0, 16))
    box = ttk.Entry(panel, width=48, show="*" if name in ("ak", "sk", "url") else "")
    box.grid(row=i, column=1, pady=6, sticky="ew")
    box.insert(0, old.get(name, "cn-beijing" if name == "region" else ""))
    boxes[name] = box
ttk.Label(panel, text="本地音频需填 TOS 桶和地域。使用直链时请在节点中切换模式，整段音频将参与计费。\n保存仅在本机完成，未验证权限。重新配置无需重启。", justify="left").grid(
    row=7, columnspan=2, sticky="w", pady=(14, 18))


def submit():
    cfg = {k: e.get().strip() for k, e in boxes.items()}
    try:
        save_config(cfg)
    except ValueError as error:
        messagebox.showerror("请检查输入", str(error))
        return
    except Exception:
        messagebox.showerror("未保存", "无法写入 Windows 加密配置，请检查当前用户目录和 pywin32。")
        return
    messagebox.showinfo("已保存", "账户配置已加密保存在本机。可返回 ComfyUI。")
    root.destroy()


ttk.Button(panel, text="保存配置", command=submit).grid(row=8, column=1, sticky="e")
boxes["ak"].focus_set()
root.mainloop()
