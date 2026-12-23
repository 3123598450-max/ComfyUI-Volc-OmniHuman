# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import hmac
import json
import re
from datetime import datetime, timezone
from urllib.parse import quote, urlencode, urlsplit

import requests

HOST = "visual.volcengineapi.com"
MODEL = "realman_avatar_picture_omni20_cvtob"
SUBMIT = "CVSync2AsyncSubmitTask"
POLL = "CVSync2AsyncGetResult"


class RetryQuery(RuntimeError):
    pass


class Rejected(RuntimeError):
    """The service explicitly refused the request before creating a task."""


def utc():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def digest(body):
    return hashlib.sha256(body).hexdigest()


def signature(cfg, when, region, service, algorithm, canonical):
    scope = f"{when[:8]}/{region}/{service}/request"
    key = cfg["sk"].encode()
    for part in scope.split("/"):
        key = hmac.digest(key, part.encode(), "sha256")
    msg = "\n".join([algorithm, when, scope, digest(canonical.encode())])
    return hmac.new(key, msg.encode(), "sha256").hexdigest()


def signed_api(cfg, action, body):
    date = utc()
    query = urlencode({"Action": action, "Version": "2022-08-31"})
    headers = {"Content-Type": "application/json", "Host": HOST,
               "X-Date": date, "X-Content-Sha256": digest(body)}
    if cfg.get("token"):
        headers["X-Security-Token"] = cfg["token"]
    fields = sorted((k.lower(), v) for k, v in headers.items())
    names = ";".join(k for k, _ in fields)
    lines = "".join(f"{k}:{v}\n" for k, v in fields)
    canonical = "\n".join(["POST", "/", query, lines, names, digest(body)])
    sig = signature(cfg, date, "cn-north-1", "cv", "HMAC-SHA256", canonical)
    headers["Authorization"] = (f"HMAC-SHA256 Credential={cfg['ak']}/{date[:8]}/cn-north-1/cv/request, "
                                f"SignedHeaders={names}, Signature={sig}")
    return f"https://{HOST}/?{query}", headers


def tos_url(cfg, key, method):
    if not re.fullmatch(r"omnihuman/[a-f0-9]{32}\.mp3", key):
        raise ValueError("临时音频路径错误。")
    date = utc()
    region = cfg["region"]
    host = f"{cfg['bucket']}.tos-{region}.volces.com"
    params = {"X-Tos-Algorithm": "TOS4-HMAC-SHA256",
              "X-Tos-Credential": f"{cfg['ak']}/{date[:8]}/{region}/tos/request",
              "X-Tos-Date": date, "X-Tos-Expires": 43200 if method == "GET" else 900,
              "X-Tos-SignedHeaders": "host"}
    if cfg.get("token"):
        params["X-Tos-Security-Token"] = cfg["token"]
    query = urlencode(sorted(params.items()), safe="", quote_via=quote)
    canonical = "\n".join([method, f"/{key}", query, f"host:{host}\n", "host", "UNSIGNED-PAYLOAD"])
    sig = signature(cfg, date, region, "tos", "TOS4-HMAC-SHA256", canonical)
    return f"https://{host}/{key}?{query}&X-Tos-Signature={sig}"


def object_request(cfg, key, method, audio=None):
    headers = {"Content-Type": "audio/mpeg"} if audio else {}
    try:
        r = requests.request(method, tos_url(cfg, key, method), data=audio, headers=headers,
                             timeout=(12, 120), allow_redirects=False)
    except requests.RequestException:
        raise RuntimeError(f"TOS {method} 连接失败，请检查网络、桶地域和权限。") from None
    if not 200 <= r.status_code < 300:
        ec = r.headers.get("x-tos-ec", "")
        if ec == "0003-00000012":
            action = {"PUT": "PutObject", "DELETE": "DeleteObject"}[method]
            raise RuntimeError(
                f"TOS {method} 返回 HTTP {r.status_code}（{ec}）。请检查子账号对 "
                f"{cfg['bucket']}/omnihuman/* 的 tos:{action} 权限。"
            )
        raise RuntimeError(f"TOS {method} 返回 HTTP {r.status_code}，请检查桶名、地域和对象权限。")


def api(cfg, action, payload):
    body = json.dumps({"req_key": MODEL, **payload}, ensure_ascii=False, separators=(",", ":")).encode()
    url, headers = signed_api(cfg, action, body)
    try:
        r = requests.post(url, data=body, headers=headers, timeout=(12, 90), allow_redirects=False)
        result = r.json()
    except (requests.RequestException, ValueError):
        if action == POLL:
            raise RetryQuery("查询连接异常。") from None
        raise RuntimeError("提交结果未知，请在火山引擎核实后再操作，避免重复付费。") from None
    if not isinstance(result, dict):
        raise RuntimeError("火山引擎返回格式异常，请先核实任务状态。")
    if r.status_code == 200 and str(result.get("code")) == "10000":
        return result.get("data") or {}
    meta = result.get("ResponseMetadata") or {}
    err = meta.get("Error") or {}
    code = str(result.get("code") or err.get("Code") or r.status_code)
    rid = str(result.get("request_id") or meta.get("RequestId") or "-")
    if action == POLL and (r.status_code >= 500 or r.status_code == 429 or code in ("50429","50430","50500","50501")):
        raise RetryQuery(f"查询暂不可用，错误码 {code}。")
    hint = {
        "50411": "图片未通过审核", "50412": "提示词未通过审核", "50413": "文本未通过审核",
        "50511": "输出图像未通过审核", "50512": "输出文本未通过审核",
        "50400": (
            f"OmniHuman 2.0 鉴权失败（{MODEL}）。请核对当前账号的模型调用权限和请求签名。"
            "若已授权，请将请求 ID 提供给火山引擎技术支持"
        ),
        "50429": "请求频率超限", "50430": "并发任务超限",
        "SignatureDoesNotMatch": "请核对 AK、SK 和系统时间",
        "InvalidAccessKeyId": "请检查访问密钥",
        "AccessDenied": f"视觉服务拒绝访问，请核对子账号的 cv:{action} 权限及即梦服务开通状态",
    }.get(code, "请核对服务开通状态、密钥权限、余额和素材格式")
    error = Rejected if action == SUBMIT and 400 <= r.status_code < 500 and r.status_code != 408 else RuntimeError
    raise error(f"火山引擎 {action} 失败（HTTP {r.status_code}，{code}）。{hint}。请求 ID {rid}")


def download(url, dest, interrupt):
    # The API's temporary download URL must never receive the account headers.
    if url.startswith("http://"):
        url = "https://" + url[7:]
    if urlsplit(url).scheme != "https":
        raise ValueError("火山引擎未返回有效的成片地址。")
    try:
        with requests.get(url, stream=True, timeout=(15, 120), allow_redirects=False) as r:
            if r.status_code != 200:
                raise RuntimeError(f"成片下载失败（HTTP {r.status_code}），请续查任务。")
            with dest.open("wb") as f:
                for chunk in r.iter_content(1024 * 512):
                    interrupt()
                    f.write(chunk)
    except requests.RequestException:
        raise RuntimeError("成片下载中断，请使用任务 ID 续查。") from None
