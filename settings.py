# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

HOME = Path(os.getenv("LOCALAPPDATA", Path.home())) / "ComfyUI-Volc-OmniHuman"
CONFIG = HOME / "account.dpapi"


def validate(cfg):
    if not cfg.get("ak") or not cfg.get("sk"):
        raise ValueError("请先双击节点目录中的 配置火山引擎.cmd，填入火山引擎 AK 和 SK。")
    if cfg.get("bucket"):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", cfg["bucket"]):
            raise ValueError("请填写 TOS 桶名称，不含协议、域名或路径。")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)+", cfg["region"]):
            raise ValueError("请填写 TOS 地域 ID，例如 cn-beijing。")
    if cfg.get("url"):
        u = urlsplit(cfg["url"])
        if u.scheme != "https" or not u.hostname or u.username or u.fragment:
            raise ValueError("MP3 直链应为云端可以读取的 HTTPS 地址。")
    return cfg


def save_config(cfg):
    import win32crypt
    validate(cfg)
    HOME.mkdir(parents=True, exist_ok=True)
    blob = win32crypt.CryptProtectData(json.dumps(cfg).encode(), "OmniHuman", None, None, None, 1)
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_bytes(blob)
    tmp.replace(CONFIG)


def config():
    if CONFIG.exists():
        import win32crypt
        try:
            cfg = json.loads(win32crypt.CryptUnprotectData(CONFIG.read_bytes(), None, None, None, 1)[1])
        except Exception:
            raise ValueError("当前 Windows 账户无法解密设置，请重新配置火山引擎。") from None
    else:
        cfg = {k: os.getenv(v, "").strip() for k, v in {
            "ak": "VOLCENGINE_ACCESS_KEY", "sk": "VOLCENGINE_SECRET_KEY",
            "token": "VOLCENGINE_SESSION_TOKEN", "bucket": "OMNI_TOS_BUCKET",
            "region": "OMNI_TOS_REGION", "url": "OMNI_AUDIO_URL"
        }.items()}
        cfg["region"] = cfg["region"] or "cn-beijing"
    return validate(cfg)
