# SPDX-License-Identifier: GPL-3.0-only
import base64
import ctypes
import io as streams
import json
import logging
import os
from pathlib import Path
import re
import time
import uuid

import av
from PIL import Image
import folder_paths
from comfy.model_management import throw_exception_if_processing_interrupted as interrupt
from comfy.utils import ProgressBar
from comfy_api.latest import ComfyExtension, InputImpl, io
from . import client
from .settings import HOME, config

LOCAL = "本地音频 · TOS"
LINK = "MP3 直链 · 读取本机配置"
RESUME = "续查已有任务"
LOG = logging.getLogger("VolcOmniHuman")
WEB_DIRECTORY = "./web"


def compose_prompt(prompt, negative_prompt=None):
    positive = prompt.strip()
    negative = (negative_prompt or "").strip()
    if not negative:
        return positive
    return "\n\n".join(filter(None, (positive, "请避免出现以下情况：\n" + negative)))


def portrait(tensor):
    if tensor is None or tensor.shape[0] != 1:
        raise ValueError("请连接一张人物图片。")
    h, w = tensor.shape[1:3]
    if not 0.4 <= w/h <= 2.5:
        raise ValueError("请先裁剪图片，宽高比需介于 0.4 和 2.5 之间。")
    image = Image.fromarray(tensor[0, :, :, :3].detach().cpu().mul(255).round().clamp(0, 255).byte().numpy())
    image.thumbnail((4095, 4095), Image.Resampling.LANCZOS)
    for quality in (96, 90, 82, 72, 60, 45):
        buf = streams.BytesIO()
        image.save(buf, "JPEG", quality=quality, optimize=True)
        if buf.tell() < 4700000:
            return base64.b64encode(buf.getvalue()).decode("ascii")
    raise ValueError("图片压缩后仍超过 4.7 MB，请先缩小尺寸。")


def mp3(audio):
    if audio is None or audio["waveform"].shape[0] != 1:
        raise ValueError("请连接一段配音，或切换到直链模式。")
    rate = int(audio["sample_rate"])
    samples = audio["waveform"][0].detach().float().cpu()
    seconds = samples.shape[-1] / rate
    if not 0 < seconds < 300:
        raise ValueError("配音需短于 300 秒，请用音频截取节点分段。")
    if samples.shape[0] > 2:
        samples = samples.mean(dim=0, keepdim=True)
    layout = "mono" if samples.shape[0] == 1 else "stereo"
    buf = streams.BytesIO()
    with av.open(buf, mode="w", format="mp3") as out:
        stream = out.add_stream("libmp3lame", rate=44100)
        stream.layout = layout
        stream.bit_rate = 160000
        for chunk in samples.split(65536, dim=-1):
            frame = av.AudioFrame.from_ndarray(chunk.clamp(-1, 1).contiguous().numpy(), format="fltp", layout=layout)
            frame.sample_rate = rate
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return buf.getvalue(), seconds


def confirm_upload(summary):
    if os.name != "nt":
        raise RuntimeError("此版本需要 Windows 桌面确认提交，已停止上传。")
    result = ctypes.windll.user32.MessageBoxW(
        None, f"将向火山引擎发送图片、提示词和{summary}。\n\n生成视频会使用火山账户额度，TOS 可能另行计费。是否继续？",
        "OmniHuman 2.0 · 确认提交", 0x4 | 0x100 | 0x20 | 0x10000)
    if result != 6:
        raise ValueError("已取消，未上传或提交任务。")


def wait_result(cfg, task_id, bar):
    deadline = time.monotonic() + 10800
    failures = 0
    while time.monotonic() < deadline:
        interrupt()
        try:
            data = client.api(cfg, client.POLL, {"task_id": task_id})
            failures = 0
        except client.RetryQuery:
            failures += 1
            if failures >= 6:
                raise
            data = {}
        state = data.get("status")
        if state == "done":
            if not data.get("video_url"):
                raise RuntimeError("任务结束但没有成片地址，请在火山引擎检查任务结果。")
            return data["video_url"]
        if state in ("not_found", "expired", "failed", "canceled"):
            raise RuntimeError(f"火山引擎任务状态为 {state}，请核对任务 ID 和有效期。")
        if state and state not in ("processing", "in_queue", "generating"):
            raise RuntimeError("收到未识别的任务状态，请稍后续查。")
        if not failures and not state:
            raise RuntimeError("查询结果缺少任务状态，请稍后续查。")
        bar.update_absolute(3 if state == "generating" else 2)
        for _ in range(min(60, 10 * (failures + 1))):
            time.sleep(1)
            interrupt()
    raise RuntimeError("等待超过 3 小时，可通过任务 ID 续查。")


def cleanup(cfg, key):
    try:
        client.object_request(cfg, key, "DELETE")
        return True
    except Exception:
        LOG.warning("未能删除 TOS 临时音频，请在桶内检查 %s", key)
        return False


class VolcOmniHuman(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="VolcOmniHuman20",
            display_name="火山引擎 · OmniHuman 2.0",
            category="火山引擎/数字人",
            search_aliases=["OmniHuman", "Volcengine", "即梦", "数字人"],
            description="直连火山引擎即梦 API。首次使用请运行节点目录下的 配置火山引擎.cmd。按火山账户计费。",
            inputs=[
                io.Combo.Input("mode", display_name="音频来源 / 续查", options=[LOCAL, LINK, RESUME], default=LOCAL),
                io.String.Input("prompt", display_name="正面提示词", multiline=True, default="", dynamic_prompts=False,
                                placeholder="正面提示词 · 描述人物动作、表情与镜头"),
                io.Boolean.Input("watermark", display_name="火山水印", default=True),
                io.String.Input("task_id", display_name="续查任务 ID", default="", dynamic_prompts=False,
                                tooltip="填入 ID 后仅查询该任务。新建任务前请清空。"),
                io.Image.Input("image", display_name="人物图片", optional=True),
                io.Audio.Input("audio", display_name="本地音频", optional=True),
                # Append so older positional widget values keep their original meaning.
                io.String.Input("negative_prompt", display_name="负面提示词", optional=True,
                                multiline=True, default="", dynamic_prompts=False,
                                placeholder="负面提示词 · 例如口型错位、五官变形、镜头抖动",
                                tooltip="选填。提交时将此处内容写入提示词的“请避免”段落。"),
            ],
            outputs=[io.Video.Output(display_name="视频"), io.String.Output(display_name="任务 ID")],
        )

    @classmethod
    def fingerprint_inputs(cls, **kwargs):
        # The encrypted URL may change without any workflow widgets changing.
        return float("nan")

    @classmethod
    def execute(cls, mode, prompt, watermark, task_id, image=None, audio=None, negative_prompt=""):
        cfg = config()
        bar = ProgressBar(5)
        task_id = task_id.strip()
        key = None
        record = HOME / "tasks"
        record.mkdir(parents=True, exist_ok=True)
        if task_id or mode == RESUME:
            if not re.fullmatch(r"[0-9]{1,64}", task_id):
                raise ValueError("续查时请填写火山引擎返回的数字任务 ID。")
            saved = record / f"{task_id}.json"
            if saved.is_file():
                previous = json.loads(saved.read_text(encoding="utf-8"))
                if previous.get("bucket") == cfg.get("bucket") and previous.get("region") == cfg.get("region"):
                    key = previous.get("key")
        else:
            payload = {"binary_data_base64": [portrait(image)], "enable_watermark": watermark}
            instruction = compose_prompt(prompt, negative_prompt)
            if instruction:
                payload["prompt"] = instruction
            if mode == LOCAL:
                if not cfg.get("bucket"):
                    raise ValueError("本地音频需要配置 TOS 桶名和地域，或改用 MP3 直链。")
                data, seconds = mp3(audio)
                confirm_upload(f" {seconds:.2f} 秒的配音（上传到自己的 TOS 桶）")
                interrupt()
                key = f"omnihuman/{uuid.uuid4().hex}.mp3"
                LOG.info("本次 TOS 临时对象 %s", key)
                client.object_request(cfg, key, "PUT", data)
                payload["audio_url"] = client.tos_url(cfg, key, "GET")
            elif mode == LINK:
                if not cfg.get("url"):
                    raise ValueError("请先在 配置火山引擎.cmd 中填写可访问的 MP3 直链。")
                confirm_upload("配置中的整段 MP3 直链（不使用本地截取）")
                payload["audio_url"] = cfg["url"]
            else:
                raise ValueError("请选择有效的音频来源。")
            bar.update_absolute(1)
            try:
                result = client.api(cfg, client.SUBMIT, payload)
            except client.Rejected:
                if key:
                    cleanup(cfg, key)
                raise
            task_id = str(result.get("task_id", ""))
            if not re.fullmatch(r"[0-9]{1,64}", task_id):
                raise RuntimeError("提交后未收到有效任务 ID，请先检查火山引擎记录，避免重复提交。")
            LOG.info("OmniHuman 2.0 已提交，续查 ID %s", task_id)
            saved = record / f"{task_id}.json"
            saved.write_text(json.dumps({"key": key, "bucket": cfg.get("bucket"), "region": cfg.get("region")}), encoding="utf-8")
        try:
            url = wait_result(cfg, task_id, bar)
            bar.update_absolute(4)
            if key and cleanup(cfg, key):
                try:
                    saved.write_text("{}", encoding="utf-8")
                except OSError:
                    LOG.warning("已删除临时配音，但未能更新任务记录 %s", task_id)
            dest = Path(folder_paths.get_temp_directory()) / f"volc_omni_{uuid.uuid4().hex}.mp4"
            try:
                client.download(url, dest, interrupt)
                with av.open(str(dest), format="mp4") as container:
                    if not container.streams.video:
                        raise RuntimeError("下载内容缺少视频流。")
                video = InputImpl.VideoFromFile(str(dest))
            except BaseException:
                dest.unlink(missing_ok=True)
                raise
        except RuntimeError as e:
            raise RuntimeError(f"{e} 续查任务 ID 为 {task_id}。") from None
        bar.update_absolute(5)
        return io.NodeOutput(video, task_id)


class VolcExtension(ComfyExtension):
    async def get_node_list(self):
        return [VolcOmniHuman]


async def comfy_entrypoint():
    return VolcExtension()
