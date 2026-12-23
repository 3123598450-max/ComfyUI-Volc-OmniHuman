# ComfyUI-Volc-OmniHuman

在 Windows 桌面版 ComfyUI 里用一张人物图和一段配音生成 MP4。节点调用火山引擎即梦 OmniHuman 2.0，视频由云端生成。项目为社区开发，与火山引擎无隶属关系。

**源码开放，云端调用可能收费。** 请自备已开通 OmniHuman 2.0 的火山引擎账号。确认提交后，图片、提示词和音频地址会发送到火山引擎。本地音频还会上传至你的 TOS 私有桶，可能产生存储与流量费用。只用获得授权的肖像和声音。

**运行报错？** [查看排障实录和工单模板](TROUBLESHOOTING.md)，按操作名区分音频上传、模型提交和结果查询。

## 先选工作流

| 你手里的配音 | 拖入画布的文件 | 配置项 |
|---|---|---|
| 电脑里的音频 | [01 本地音频](workflows/01-本地音频.json) | AK、SK、私有桶名、桶地域，默认截取前 5 秒 |
| 已有云端能访问的 HTTPS MP3 链接 | [02 MP3 直链](workflows/02-MP3直链.json) | AK、SK、MP3 直链，使用整段录音 |

## 安装

开发环境为 Windows、ComfyUI 0.49.3、Python 3.13。需要支持 V3 节点、音频截取和保存视频的 ComfyUI，以及可用的 tkinter。仅支持能显示确认窗口的 Windows 桌面会话。

1. 解压 ZIP，将整个 ComfyUI-Volc-OmniHuman 文件夹放进 ComfyUI/custom_nodes。确认下一级就是 __init__.py，避免重复套一层文件夹。
2. 退出 ComfyUI，在整合包根目录打开 PowerShell。选择与你的安装方式对应的一行，使用运行 ComfyUI 的 Python 安装依赖。

~~~powershell
# 官方便携版
.\python_embeded\python.exe -m pip install -r .\ComfyUI\custom_nodes\ComfyUI-Volc-OmniHuman\requirements.txt

# 带 python 文件夹的整合包
.\python\python.exe -m pip install -r .\ComfyUI\custom_nodes\ComfyUI-Volc-OmniHuman\requirements.txt

# 源码版，在 ComfyUI 目录激活虚拟环境后执行
python -m pip install -r .\custom_nodes\ComfyUI-Volc-OmniHuman\requirements.txt
~~~

3. 在[即梦控制台](https://console.volcengine.com/ai/ability/detail/2)确认已开通 OmniHuman 2.0。双击插件目录的「配置火山引擎.cmd」。若整合包缺少 tkinter，可用装有 tkinter 和 pywin32 的 Windows Python 在该文件夹运行 python configure.py。
4. 用自己的子账号 AccessKey 填写 AK、SK。方舟 API Key 不适用。配置按 Windows 用户加密存放在 %LOCALAPPDATA%\ComfyUI-Volc-OmniHuman\account.dpapi，保存在同一用户下的其他安装也会读取它。请在可信电脑上使用。分享工作流前检查素材名、任务 ID 和提示词。
5. 重启 ComfyUI 并刷新浏览器。拖入上表中的 JSON，上传自己的素材。首次建议用 5 秒配音。把「续查任务 ID」留空，点击运行，核对弹窗后再确认。成片位于 output/video/VolcOmniHuman。

## 权限与临时音频

[视觉服务子账号授权指南](https://docs.volcengine.com/docs/aigc-ai-zhongtaigongyongwendang/1279666?lang=zh)列出了 CVFullAccess。该策略覆盖整个智能视觉服务，请让账号管理员核准范围。无需在工作流里填写主账号密钥。

本地路径需要已有的私有桶。桶名只填名称，北京地域填 cn-beijing。只对桶内 omnihuman/* 授予 tos:PutObject、tos:GetObject 和 tos:DeleteObject。节点为音频生成临时签名地址。正常取回结果后会尝试删除临时音频，中断或网络故障后请检查桶内残留。建议给此专用前缀设置合理的过期清理规则。直链模式不删除你的源文件。

## 提示词和续查

正面示例「镜头固定。人物微笑着说话，说到感谢时微微点头，随后抬手示意。」负面框可留空。[官方接口](https://docs.volcengine.com/docs/jimeng-ai/omni-human20-video-generation-interface-documentation?lang=zh)接收一个 prompt，节点会将负面内容附在“请避免”段落。它不能锁定角色外观。

- 音频短于 300 秒。直链须指向可下载的 MP3 文件，不要填网页分享页。
- 新建任务会重复提交。若已获得数字任务 ID，在终端或上述配置目录的 tasks 子目录找到它，填进「续查任务 ID」再运行。续查仍需保证画布上的加载节点有效。新任务前清空 ID。
- TOS 403 先查桶地域和对象权限。401 / 50400 请核对模型开通状态、账号及签名，保留请求 ID 交给技术支持。请求 ID 不能用来续查。
- 录屏或反馈问题时打码密钥、账号、桶名及签名地址。不要公开凭证文件、日志或任何真实用户的任务记录。

## 授权

本项目代码和示例工作流按 [GPL-3.0-only](LICENSE) 发布。分发修改版请保留许可、标明改动并依许可提供对应源码。模型、云端服务、第三方依赖及使用者素材各自适用其原有条款。
