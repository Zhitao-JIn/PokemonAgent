"""能打通任意 OpenAI 兼容 `chat/completions` 端点的 Provider 实现——**brain 的接线层**。

**为什么它住在 brain**（0913 定案）：这三个类是 `build_llm_providers()` 的产物，
`Brain` 拿到的四个 provider 实例全是它们。**谁消费，归谁**——跟 `LLMProvider`/
`JudgeProvider` 两个协议搬进 `brain/interface/` 是同一条判据，只是这次搬的是
实现。此后 `pokemon_agent/providers/` 这个包**不再存在**。

文本与多模态补全都由 brain 自己的 `LLMProvider` / `JudgeProvider` 协议消费；
provider 的选择由 `build_llm_providers()` 完成。

**全项目只有这个文件直连模型服务**（CLAUDE.md 第六节）——"直连层"从
`providers/` 这个物理包变成"这一份文件"，铁律本身没变。加一个新供应商 =
在这个文件里加一个新的 `_OpenAICompatibleBase` 子类，再改装配处一行，
其余代码不动。

## 三条设计决定

1. **一个供应商一个 Provider 类，不按用途（text/vision）分类。** 当前在用的
   `qwen3.8-max`/`doubao-seed-2-1-pro`/`doubao-seed-2-1-turbo` 全是原生多模态
   模型，一个类 `.complete()`/`.describe()` 两个方法都实现，用哪个方法取决于
   调用方（`Brain` 按输入走 `LLMProvider.complete` 或
   `JudgeProvider.describe`），跟"这个类打的是哪个供应商"是两件事。哪怕
   塞进去的 `model` 是纯文本模型（比如 `qwen-plus`），类本身仍然两个方法都有
   ——只是永远不会被调 `.describe()`。
2. **换供应商 = 换类，换模型 = 换 `model=` 参数，url/key 不用跟着变。** 每个
   `_OpenAICompatibleBase` 子类用类属性钉死自己的 `BASE_URL` 和 `API_KEY_ENVS`
   （按顺序尝试的环境变量名，第一个非空的生效），同一供应商下换模型只是构造时
   传不同的字符串，不查任何跨供应商的名字表。
3. **没有图像预处理插件机制**——`describe()` 直接把原始 PNG 编码发出去
   （该机制被判定为死重量删除，见 `CHANGELOG.md` 2026-09-05 条目）。

## 一个不能偷懒复用的地方：关不掉"思考模式"的请求体字段，各家不一样

`enable_thinking: false` 是 DashScope（Qwen）的写法；火山方舟（Ark）关思考模式
用的是 `thinking: {"type": "disabled"}`，一个嵌套对象，字段名和结构完全不同
（各家文档可查证）。所以这一个字段**不能**放进共享的 `_post()` 里，
`_OpenAICompatibleBase` 把它做成一个必须被子类覆盖的钩子方法
`_disable_thinking_payload()`，`_post()` 只负责把钩子返回的字典 merge 进请求体。

走 OpenAI 兼容端点而不是各家自己的原生/Anthropic 兼容端点：后者实测会**静默
丢弃图片**（见 `ImageNotDelivered`，这条是 Qwen 上踩出来的坑，Ark 未验证过，
但两家反正都提供 OpenAI 兼容端点，没必要冒险走原生协议）。

只用标准库，不引第三方 HTTP 依赖（也不引各家官方 SDK，比如火山的 `arkruntime`）
——都是走同一套 `POST /chat/completions`，不值得为它们各加一个 requirement。
"""

from __future__ import annotations

import base64
import inspect
import io
import json
import math
import os
import pathlib
import time
import urllib.error
import urllib.request

from PIL import Image

from pokemon_agent.brain.schemas import (
    LlmCompleteReq,
    LlmCompleteResp,
    VisionDescribeReq,
    VisionDescribeResp,
)

from .errors import EmptyCompletion, ImageNotDelivered, ProviderRejected, ToolTimeout

# 一张 160x144 的 GB 截图真被当图处理时，输入至少是这个量级。
# 实测静默丢图时输入会塌到 30 上下（纯提示词的量），两者差着一个数量级，
# 所以这个阈值取在哪都行，不需要精调。
IMAGE_TOKEN_FLOOR = 100


class _OpenAICompatibleBase:
    """共用的鉴权与 POST。key 只从环境变量读，任何情况下都不落盘、不进日志。

    子类必须覆盖 `BASE_URL`（这个供应商的接入点，末尾带不带 `/` 都行，
    `__init__` 会自己 `rstrip`）和 `API_KEY_ENVS`（按顺序尝试的环境变量名
    元组，第一个取到非空值的生效——`("DASHSCOPE_API_KEY", "ANTHROPIC_AUTH_TOKEN")`
    这种"主 key 名 + 兜底名"的写法就是靠这个元组的顺序表达的）。
    """

    PROVIDER_NAME: str = ""
    BASE_URL: str = ""
    API_KEY_ENVS: tuple[str, ...] = ()

    def __init__(
        self,
        model: str,
        *,
        temperature: float,
        max_tokens: int = 1024,
        timeout: float = 45,
        multimodal: bool = True,
        json_mode: bool = False,
        thinking: bool = False,
        vision_dump_dir: str | None = None,
    ) -> None:
        """`temperature` 没有默认值，**必须由调用方显式给出**。

        走服务端默认值等于把一个影响全部实验结果的变量交给别人管，
        而那个值是什么、会不会变，你我都不知道。**不由子类定死**——一个类
        两种用途都要服务，同一个类的两个实例温度经常不一样（决策要 0.7，
        感知要 0），默认值定在类这一级反而会悄悄用错，所以收紧成"每次构造
        都必须传"。

        `multimodal`：**这个型号看不看得见图**——`Brain` 分派 describe/complete
        的转发表就查它（0915 129）。默认 `True`：当前在用的全部型号
        （`qwen3.8-max`/`doubao-seed-2-*`/`deepseek-flash`）都原生多模态；
        哪天接纯文本型号（`qwen-plus` 那类），装配处要显式传 `False`，
        否则带图的链路会把图发进一个不认图的端点。

        `json_mode`：**要不要让服务端约束输出为合法 JSON**——为真时请求体带
        `response_format: {"type": "json_object"}`（三家都是 OpenAI 兼容写法，
        `_post()` 一处加，所以三个厂商类都有这个开关）。默认 `False` = 行为与从前一致，
        靠 prompt 要求 + 本地解析兜底。打开的前提（DeepSeek 官方文档）：prompt 里必须
        出现 `json` 字样并给出输出样例；`max_tokens` 要够大以免 JSON 被截断；服务端
        **有概率返回空 content**，调用方的重试循环要能吃下这种情况。**只对"正文必须是
        一个 JSON 对象"的链路打开**——一个 provider 实例上的开关管这个实例发的每一次
        请求，同一实例还兼做别的输出形状（自由文本）时不要开。Qwen / Ark 是否接受该
        字段、思考模式关闭时是否照常生效，尚未逐家验证。

        `thinking`：**要不要开思考模式**。默认 `False`——请求体带各家的"关思考"字段
        （`_disable_thinking_payload()`）；为真时改带"开思考"字段
        （`_enable_thinking_payload()`）。**必须显式发其中一个**：DeepSeek 与 Qwen
        商业版 `qwen3.8-max` 的服务端默认都是开，不发就等于开。开了之后注意四点：
        思考 token 计入 `reasoning_tokens` 并可能耗掉 `max_tokens`，正文会变空；
        单次请求明显变慢，调用方要把 `timeout` 放宽（硬闸是 `timeout+15`）；
        DeepSeek 思考模式下 `temperature` 不生效；DeepSeek 思考模式能否与
        `json_mode` 同用，官方文档没写，未验证。

        记下型号与温度，此后不再变。base_url/api_key 从子类的类属性拿，
        不接受调用方覆盖——见模块 docstring 第 2 条设计决定。

        **没有 `max_attempts`**（0915 起）：provider 一次都不重发——一次调用
        就是一次 HTTP 请求，重试的循环与预算全在调用方（`BrainTool._attempt_loop`）。
        provider 层偷偷重试会让账上一条
        `ModelCall` 藏最多 3 次真实请求，耗费与失败计数全部失真。
        """
        if not model:
            raise ValueError("model must not be empty")
        assert self.BASE_URL, f"{type(self).__name__} 没有设置 BASE_URL 类属性"
        assert self.API_KEY_ENVS, f"{type(self).__name__} 没有设置 API_KEY_ENVS 类属性"
        if not 0.0 <= temperature <= 2.0:
            raise ValueError(f"temperature out of range: {temperature}")

        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        self.multimodal = multimodal
        self._json_mode = json_mode
        self._thinking = thinking
        self._vision_dump_dir = vision_dump_dir
        self._base = self.BASE_URL.rstrip("/")
        self._timeout = timeout
        self._key = next(
            (os.environ[name] for name in self.API_KEY_ENVS if os.environ.get(name)),
            None,
        )
        if not self._key:
            raise RuntimeError(f"{' / '.join(self.API_KEY_ENVS)} 均未设置")

    @property
    def model_name(self) -> str:
        """返回构造时的型号；只读，不触发模型请求。"""
        return self._model

    def _disable_thinking_payload(self) -> dict[str, object]:
        """关掉"思考模式"要合并进请求体的字段——**各家格式不同，子类必须覆盖**。

        为什么要关：不管哪家，思考模式都可能先把输出额度花在
        reasoning_content/思考过程上，`content` 可能整段为空——决策/判定链路
        的契约是"正文必须是可解析的 JSON"，这个模式跟契约冲突，token 也白烧。

        返回一个要 merge 进请求体顶层的字典片段。
        """
        raise NotImplementedError(f"{type(self).__name__} 必须覆盖 _disable_thinking_payload()")

    def _enable_thinking_payload(self) -> dict[str, object]:
        """打开"思考模式"要合并进请求体的字段——与 `_disable_thinking_payload()` 成对，
        **各家格式不同，子类必须覆盖**。返回一个要 merge 进请求体顶层的字典片段。"""
        raise NotImplementedError(f"{type(self).__name__} 必须覆盖 _enable_thinking_payload()")

    def _build_request(
        self, content: list[dict] | str, think: bool
    ) -> tuple[str, dict[str, str], dict]:
        """构造请求三件套；调用方提供内容与思考开关，不执行网络操作。"""
        body = {
            "model": self._model,
            "temperature": self._temperature,
            "max_tokens": self._max_tokens,
            "messages": [{"role": "user", "content": content}],
        }
        body.update(self._enable_thinking_payload() if think else self._disable_thinking_payload())
        if self._json_mode:
            body["response_format"] = {"type": "json_object"}
        return (
            f"{self._base}/chat/completions",
            {
                "content-type": "application/json",
                "authorization": f"Bearer {self._key}",
            },
            body,
        )

    def _post(
        self,
        content: list[dict] | str,
        thinking: bool | None = None,
        *,
        timeout_s: float | None = None,
    ) -> dict:
        """POST **一次**，失败按类别立即上抛。**不重试**——重试的循环与预算
        全在调用方（`BrainTool._attempt_loop`），
        见 `__init__` docstring 里"没有 `max_attempts`"那段。

        `thinking`：这一次的思考开关覆盖（`LlmCompleteReq.thinking`）；
        `None` 沿用构造时的 `thinking`。

        **本层只负责把失败分类**，三类三种抛法：

        - **4xx → `ProviderRejected`**：服务端读了请求并明确拒绝（401 密钥、
          403 配额、400 格式、404 型号），重试改变不了任何东西，让循环
          **立即耗尽**而不是烧满预算。**429 例外**：限流是瞬时的，等一等
          往往能成功，按 `ToolTimeout` 处理（值得在预算内重试）。
        - **5xx / 网络层 → `ToolTimeout`**：传输侧没调通，调用方值得再试。
        - **单请求总时长超闸 → 同样 `ToolTimeout`**：慢滴网关被硬闸掐掉，
          也算"没调通"。

        最坏总耗时为 `total_timeout + socket_timeout`：最后一次 `read1`
        可能阻塞到 socket 超时，然后下一轮检查总截止时刻并关闭连接。
        """
        socket_timeout = self._timeout if timeout_s is None else timeout_s
        total_timeout = self._timeout + 15 if timeout_s is None else timeout_s
        if socket_timeout <= 0:
            raise ValueError("timeout_s must be positive")
        think = self._thinking if thinking is None else thinking
        url, headers, body = self._build_request(content, think)

        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode(),
            headers=headers,
        )

        try:
            started_at = time.monotonic()
            deadline = started_at + total_timeout
            chunks: list[bytes] = []
            with urllib.request.urlopen(req, timeout=socket_timeout) as response:
                while True:
                    if time.monotonic() > deadline:
                        raise ToolTimeout(f"{type(self).__name__} 总时限超时（{total_timeout:g}s）")
                    chunk = response.read1(65536)
                    if not chunk:
                        break
                    chunks.append(chunk)
            try:
                return json.loads(b"".join(chunks))
            except (json.JSONDecodeError, UnicodeDecodeError) as error:
                raise ToolTimeout(f"{type(self).__name__} 响应不是合法 JSON") from error
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8", "ignore")
            if e.code == 429:
                # 429 是瞬时限流，等一等往往能成功——与 5xx 同属"值得再试"。
                raise ToolTimeout(f"{type(self).__name__} HTTP {e.code}: {error_body}") from e
            if 400 <= e.code < 500:
                # 4xx 是配置/请求错误——重试注定无用，当场崩（装配期就该暴露）。
                raise ProviderRejected(f"{type(self).__name__} HTTP {e.code}: {error_body}") from e
            # 5xx 是服务端抖动：一次即抛，重试与否归调用方。
            raise ToolTimeout(f"{type(self).__name__} HTTP {e.code}: {error_body}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            raise ToolTimeout(f"{type(self).__name__} 调用不通：{type(e).__name__}: {e}") from e

    def config(self) -> dict[str, str]:
        """自报配置，进 run manifest。

        实验可复现的前提是配置**被记下来**，而不是"当时应该是默认值吧"。
        不含 key —— 它永远不进任何会被写出去的东西。
        """
        return {
            "provider": type(self).__name__,
            "model": self._model,
            "temperature": str(self._temperature),
            "max_tokens": str(self._max_tokens),
            "json_mode": str(self._json_mode).lower(),
            "thinking": str(self._thinking).lower(),
            "base_url": self._base,
        }

    @staticmethod
    def _unpack(resp: dict) -> tuple[str, int, int, int, int, bool]:
        """取出正文、两个 token 数、命中缓存与思考（reasoning）的 token 数，
        以及**是否被截断**。

        截断判据用 `finish_reason == "length"`，不用 `completion_tokens == max_tokens`：
        后者是巧合（正好写满也可能是自然结束），前者是服务端的明确答复。

        `cached_tokens` 读 `usage.prompt_tokens_details.cached_tokens`——
        DashScope（Qwen）和火山方舟（doubao-seed-2.x 起）字段名完全一致，
        两家都是"隐式缓存默认开、不可关"（各家文档可查证：见
        `docs/ROADMAP.md`"缓存命中率怎么统计"一条），调用方不用做任何事就
        可能命中，这个字段是唯一能看出命中了多少的地方——没有它，`input_tokens`
        看起来降不下来时分不清是"根本没命中"还是"命中了但没算进省下来的钱"。
        取不到就是 0（老响应没有这个字段，或者本来就没命中），不是异常。

        从响应里取出正文、两个 token 数、缓存命中 token 数和截断标记。
        """
        choices = resp.get("choices") or [{}]
        text = (choices[0].get("message") or {}).get("content") or ""
        truncated = choices[0].get("finish_reason") == "length"
        finish = str(choices[0].get("finish_reason") or "")
        usage = resp.get("usage") or {}
        prompt_details = usage.get("prompt_tokens_details") or {}
        completion_details = usage.get("completion_tokens_details") or {}
        if not str(text).strip():
            # 正文为空：抛独立错误（`EmptyCompletion`），由 tool 层的重试循环原样重问。
            # complete()/describe() 共用这里，两条链路一份检查。
            raise EmptyCompletion(
                int(usage.get("completion_tokens", 0)),
                int(completion_details.get("reasoning_tokens", 0)),
                finish,
            )
        return (
            str(text),
            int(usage.get("prompt_tokens", 0)),
            int(usage.get("completion_tokens", 0)),
            int(prompt_details.get("cached_tokens", 0)),
            # 思考模型（doubao-seed-2.x 等）把推理 token 计入 completion_tokens，
            # 且**不受 max_tokens 约束**（实测：max_tokens=8 时 reasoning 也能跑
            # 到 1.9k）。不带这个字段（非思考模型/老响应）就是 0。
            int(completion_details.get("reasoning_tokens", 0)),
            truncated,
        )


_dump_seq = 0


def _png_bytes(image: str) -> bytes:
    """帧字符串 → PNG 原始字节。

    前置条件：`image` 是完整 data URI（`data:image/png;base64,…`）——
    0915 起这是**唯一**的帧格式（`world/frame_encoding.png_data_uri` 产出），
    裸 base64 不再被认。需要字节的只有两处：拼网格图（PIL 只吃像素）和
    排查落盘（写 .png 文件）——这两处绕不开"文本 → 字节"这一跳。
    """
    assert image.startswith("data:image/png;base64,"), (
        f"帧不是 data URI 格式（0915 起唯一格式）：{image[:40]!r}…"
    )
    return base64.b64decode(image.removeprefix("data:image/png;base64,"))


def _dump(image_b64: str, directory: str) -> None:
    """写一张图，文件名按序号递增。**出错就算了，不能影响这一局。**

    入参是帧字符串（跟 `VisionDescribeReq.images` 类型一致），落盘前
    先解码回字节——这个函数存在的意义就是让人肉眼能直接打开看，存 base64
    文本没有这个用处。
    """
    global _dump_seq
    try:
        _dump_seq += 1
        d = pathlib.Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{_dump_seq:04d}.png").write_bytes(_png_bytes(image_b64))
    except Exception:  # noqa: BLE001  排查工具不该让实验挂掉
        pass


class _MultimodalMixin:
    """`.complete()`/`.describe()` 的共同实现，混进各供应商类。

    两个方法都只调 `self._post()`/`self._unpack()`（`_OpenAICompatibleBase`
    提供），差别只是要不要带图、以及 `describe()` 多一步"静默丢图"检测——
    这部分逻辑跟"打的是哪个供应商"无关，抽出来避免每个供应商类各写一遍。
    """

    _floor: int  # 由 __init__ 设置，见各 Provider 类

    def _image_part(self, image_b64: str) -> dict:
        """把调用方的完整图片 URI 转为请求块，默认保持 OpenAI 图片形状。"""
        return {"type": "image_url", "image_url": {"url": image_b64}}

    def _prepare_images(self, images: list[str]) -> list[str]:
        """豆包专属：多帧拼一张网格图（保证发出去的**永远是一张图**）。

        `ArkProvider` 覆写为**多帧拼一张网格图**：豆包的图像 token 按"张"
        计费且与分辨率无关（0908 实测：160×144 到 2584×2300 六档全部
        1,294 tok，官方文档公式 宽×高/784 对 seed-2.x 不适用），多帧拼一张
        之后图费与帧数解耦——这条保证做在 provider 层，任何调用方误传多图
        给豆包都会被自动打包，不存在"忘了拼"这回事。
        """
        return list(images)

    def complete(self, req: LlmCompleteReq, *, timeout_s: float | None = None) -> LlmCompleteResp:
        """见 `LLMProvider.complete` 的契约。本方法不为输出格式负责。

        **纯文本**（0915 129 定案）：本方法不收图、也不在内部判断走不走多模态
        ——那个分叉在调用方（`Brain` 查 `multimodal` 标志后直接走 `describe()`），
        "怎么发图"只有 `_send_multimodal()` 一份实现。
        """
        prompt = req.prompt
        assert prompt, "complete() got an empty prompt"

        thinking = self._thinking if req.thinking is None else req.thinking
        response = self._post(prompt, thinking, timeout_s=timeout_s)
        text, n_in, n_out, n_cached, n_reason, cut = self._unpack(response)
        choices = response.get("choices") or [{}]
        message = choices[0].get("message") or {}
        reasoning_content = message.get("reasoning_content") or "" if thinking else ""
        return LlmCompleteResp(
            text=text,
            timeout_s=self._timeout if timeout_s is None else timeout_s,
            reasoning_content=str(reasoning_content),
            prompt_tokens=n_in,
            completion_tokens=n_out,
            cached_tokens=n_cached,
            reasoning_tokens=n_reason,
            truncated=cut,
        )

    def _send_multimodal(
        self, prompt: str, images: list[str], *, timeout_s: float | None = None
    ) -> tuple[str, int, int, int, int, bool, str]:
        """带图发一次：发送前处理（拼网格/落盘）→ 组多模态 content → POST → 解包。

        `describe()` 与 `complete()`（带图时）的**共同下半段**——"图怎么发"
        只写这一份，返回 `_unpack` 的六元组。

        **floor 校验也在这里**：任何一条真带了图的请求都过"静默丢图"检测
        （`ImageNotDelivered`）——图是花钱发的，发了等于没发比不发更糟，
        这条判据不该只属于感知链路。
        """
        # 发送前最后一道处理（`ArkProvider` 在这里把多帧拼成一张，见
        # `_prepare_images`）——后续的落盘、floor 校验、content 组装全部
        # 基于**实际发出去**的图片组。
        images = self._prepare_images(list(images))

        # **把真正送出去的图落盘。** 感知出错时，唯一没被任何日志覆盖的东西
        # 就是模型实际看到的像素——人盯着模拟器窗口看到的是 `scale=4` 的 SDL 窗口，
        # 和这里送出去的是两条不同的路径，肉眼比对不能当证据。
        # 实测卡过一整轮：人看得清光标在 RUN，模型始终报 FIGHT，而当时没有任何办法
        # 分辨是"图里没有"还是"模型没看"。
        #
        # 靠配置 `debug.vision_dump_dir` 开，默认不写：这是排查用的，不该在正常实验里生成上千张图。
        if self._vision_dump_dir:
            for image_b64 in images:
                _dump(image_b64, self._vision_dump_dir)

        content: list[dict[str, object]] = [{"type": "text", "text": prompt}]
        # 帧本身就是完整 data URI（0915 起唯一格式）——`image_url.url` 要的
        # 正是这个形状，**直接透传**，这里没有任何拼接。
        content.extend(self._image_part(image_b64) for image_b64 in images)
        response = self._post(content, timeout_s=timeout_s)
        text, n_in, n_out, n_cached, n_reason, cut = self._unpack(response)
        choices = response.get("choices") or [{}]
        message = choices[0].get("message") or {}
        reasoning_content = message.get("reasoning_content") or "" if self._thinking else ""

        # 这一行是整个感知链路最重要的一行：没有它，丢图会表现为"一切正常"。
        # 多图按张数等比放大阈值——`_floor` 本来就是"一张图真被处理时至少这么
        # 多 token"的经验值，N 张图理应至少是它的 N 倍，不然大概率是漏发了。
        # 这只是量级判断，不是精确会计：真实 token 数还跟每张图内容有关，
        # 阈值定得宽松（`_floor` 本身已经留了余量），不要求恰好等比。
        floor = self._floor * len(images)
        if n_in < floor:
            raise ImageNotDelivered(n_in, floor)

        return text, n_in, n_out, n_cached, n_reason, cut, str(reasoning_content)

    def describe(
        self, req: VisionDescribeReq, *, timeout_s: float | None = None
    ) -> VisionDescribeResp:
        """见 `JudgeProvider.describe` 的契约，尤其是关于静默丢图的那一段。

        图片是一组（`judge`/`verify`/`summarize` 会带 `ActMemory` 历史里的
        截图一起问），按 `req.images` 的顺序排列。

        **文字块在最前面，图片在最后面**——
        DashScope/火山方舟的隐式缓存都是从请求
        **最开头**匹配前缀的，而我们的 `prompt` 里前面一大截是静态规则文字
        （`judge_success.md`/`verify.md` 那种，每次调用几乎一字不
        变），后面才是这一帧才有的动态内容；`images` 却是每一步都不同的一
        帧截图。图片摆在最前面时，这个天天不变的静态前缀永远排在"会变的
        图片"后面，前缀匹配从第一个 token 起就断了，静态部分**一分钱缓存
        都吃不到**。文字块在最前面，静态规则那一段才是真正的开头，才有机会
        被跨调用复用、按标准价的 20% 计费。**图在前/图在后会改变视觉模型实际
        读到的 token 顺序**，对识别准确率的影响没有实测数据，需要真机跑几局
        观察 `ModelCall.payload["cached_tokens"]` 涨没涨、以及识别准确率
        （`ImageNotDelivered`/`ParseFailure` 频率、judge/verify 的实际判断
        质量）有没有退化（调整决策记录见 `CHANGELOG.md` 2026-09-05 条目）。
        """
        assert req.images, "describe() got no images"
        assert req.prompt, "describe() got an empty prompt"

        text, n_in, n_out, n_cached, n_reason, cut, reasoning_content = self._send_multimodal(
            req.prompt, list(req.images), timeout_s=timeout_s
        )

        return VisionDescribeResp(
            text=text,
            reasoning_content=reasoning_content,
            timeout_s=self._timeout if timeout_s is None else timeout_s,
            input_tokens=n_in,
            output_tokens=n_out,
            cached_tokens=n_cached,
            reasoning_tokens=n_reason,
            truncated=cut,
        )


class QwenProvider(_MultimodalMixin, _OpenAICompatibleBase):
    """DashScope（阿里云百炼）——`qwen3.8-max`（当前默认，语言+视觉两用）、
    历史上的 `qwen-plus`（纯文本）等都走这个类，换模型只改 `model=`。
    """

    PROVIDER_NAME: str = "qwen"
    BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    API_KEY_ENVS = ("DASHSCOPE_API_KEY", "ANTHROPIC_AUTH_TOKEN")

    def __init__(
        self,
        model: str = "qwen3.8-max",
        *,
        temperature: float,
        max_tokens: int = 25600,
        token_floor: int = IMAGE_TOKEN_FLOOR,
        **kw: object,
    ) -> None:
        """**max_tokens 比基类的默认值大得多，这是有实测依据的。**

        0924 之前 `Action` 带一段不设上限的 `thought`。1024 时
        实测出现过一次 `completion_tokens` 正好 1024 的 `ParseFailure`——
        JSON 是被切断的，不是写错的。那一次调用烧了 23 秒和一整笔 token，
        产出为零，而错误信息指向的是"模型不会写 JSON"这个错误的方向。

        3072 也不够：实测单步 `thought` 到过 2235 token，离顶只剩八百，
        而那还是它在**和自己的记忆吵架**的情况下——真正需要长推理的局面还没出现。

        **这是上限不是预算。** 它只在模型自己想说这么多时才花得掉；
        判定那条链路每次只输出二三十个 token，抬高上限对它没有任何影响。
        真正控成本的是 `max_steps` 和 prompt 长度，不是这个数。

        25600 不是结论，是当前观测下的余量。它进 manifest，所以任何一批数据都说得清。
        **注意各家模型对 max_tokens 有自己的硬上限**（qwen-plus 一档通常是 8192），
        超过会被 API 拒掉——被拒的话用 `--max-tokens` 调低，别改这里的默认值。

        `token_floor`：只有走 `.describe()`（当视觉用）才会检查，当纯文本用时
        （`.complete()`）不涉及，传不传都没关系。
        """
        super().__init__(model, temperature=temperature, max_tokens=max_tokens, **kw)  # type: ignore[arg-type]
        self._floor = token_floor

    def _disable_thinking_payload(self) -> dict[str, object]:
        """DashScope（Qwen）关思考模式的写法：顶层一个布尔字段。"""
        return {"enable_thinking": False}

    def _enable_thinking_payload(self) -> dict[str, object]:
        """DashScope 开思考模式：顶层扁平布尔 `enable_thinking: true`（商业版支持非流式）。"""
        return {"enable_thinking": True}


def image_grid_dims(n: int) -> tuple[int, int]:
    """N 张帧拼图用的网格 `(rows, cols)`——**列数固定 3**，行数 `ceil(n/3)`。

    3 列是布局契约：`pack_images_grid`（实际打包）按它算画布尺寸；
    prompt 文案（`prompts/calls/verify.md` 与 `summarize.md` 的截图一节）静态写死
    3 列，行数由模型看图自己数——两边描述的是同一张图。
    """
    cols = 3
    return math.ceil(n / cols), cols


def pack_images_grid(images: list[str]) -> str:
    """把 N 张 PNG data URI 帧拼成一张网格图，返回拼接图的 data URI。

    每帧保持**原始分辨率**（160×144，不做上采样——0909 拍板去掉，豆包按张
    计费与分辨率无关，上采样白付显存不省一分钱图费）、帧间 4px 黑线分隔、
    行优先排列。0908 实测：拼接图从 2 帧到 16 帧 token 恒为 1,294——
    图费与帧数解耦，每帧等效成本随帧数摊薄。
    """
    assert images, "pack_images_grid() got no images"
    # 单张也要过同一道 URI 校验（O18）：不能因为不拼接就放过非法帧——
    # Ark 单图路径原样透传，非法 URI 会在更远的下游才炸，那时指不回来源。
    for image in images:
        assert image.startswith("data:image/png;base64,"), (
            f"帧不是 data URI 格式（0915 起唯一格式）：{image[:40]!r}…"
        )
    if len(images) == 1:
        return images[0]
    frames = [Image.open(io.BytesIO(_png_bytes(b64))).convert("RGB") for b64 in images]
    w, h = frames[0].size
    # 所有帧尺寸必须一致（O17）：画布按第一张算，其余直接贴——不一致时
    # 大的会被裁掉、小的留黑，静默出错不如当场炸。帧来自我们自己的 world，
    # 这是调用方前置条件，用 assert。
    assert all(f.size == (w, h) for f in frames), (
        f"帧尺寸不一致：第一张是 {w}x{h}，其余是 {sorted({f.size for f in frames} - {(w, h)})}"
    )
    rows, cols = image_grid_dims(len(frames))
    sep = 4
    canvas = Image.new("RGB", (cols * w + (cols - 1) * sep, rows * h + (rows - 1) * sep), (0, 0, 0))
    for i, f in enumerate(frames):
        canvas.paste(f, ((i % cols) * (w + sep), (i // cols) * (h + sep)))
    buf = io.BytesIO()
    canvas.save(buf, "PNG")
    # 产出与前缀纪律一致（`world/frame_encoding.png_data_uri`）：网格图离开本层
    # 之后与普通帧无异（进模型 / 落盘 / 进账），格式必须还是完整 data URI。
    return f"data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}"


class ArkProvider(_MultimodalMixin, _OpenAICompatibleBase):
    """火山方舟（Volcengine Ark）——`doubao-seed-2-1-pro`/`doubao-seed-2-1-turbo`
    都走这个类，换模型只改 `model=`，url/key 不用动。

    接入点：`https://ark.cn-beijing.volces.com/api/v3`，
    走图片时的 messages 结构跟 DashScope 完全一致（同为 OpenAI 兼容格式），
    真实调用示例见 ROADMAP 对应记录。**模型名带日期后缀**（比如
    `doubao-seed-2-1-pro-260628`）——这不是可选项，是火山方舟的命名惯例，
    调用时必须带上完整字符串，缺了会 404。

    **多帧入参会在此处自动拼成一张网格图再发送**（`_prepare_images`）——
    豆包图像按张计费且与分辨率无关，拼接是 provider 层的结构保证，
    调用方（verify/judge/未来的 plan 带图）传几张都不多花钱。
    """

    PROVIDER_NAME: str = "ark"
    BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"
    API_KEY_ENVS = ("ARK_API_KEY",)

    def _prepare_images(self, images: list[str]) -> list[str]:
        return [pack_images_grid(images)] if len(images) > 1 else list(images)

    def __init__(
        self,
        model: str,
        *,
        temperature: float,
        max_tokens: int = 25600,
        token_floor: int = IMAGE_TOKEN_FLOOR,
        **kw: object,
    ) -> None:
        """`model` 没有默认值——跟 `QwenProvider` 不同，火山方舟这边目前有
        两个候选（pro/turbo），刻意不替调用方选一个，装配处必须显式写清楚
        用的是哪一个（带完整日期后缀）。其余参数含义同 `QwenProvider`。
        """
        if not model:
            raise ValueError("ArkProvider 的 model 必须显式给出（pro/turbo 两个候选，不设默认值）")
        super().__init__(model, temperature=temperature, max_tokens=max_tokens, **kw)  # type: ignore[arg-type]
        self._floor = token_floor

    def _disable_thinking_payload(self) -> dict[str, object]:
        """火山方舟关思考模式的写法：嵌套对象，跟 DashScope 的扁平布尔字段
        不是同一个形状——**这正是不能把这个字段塞进共享 `_post()`
        的原因**，见模块 docstring。
        """
        return {"thinking": {"type": "disabled"}}

    def _enable_thinking_payload(self) -> dict[str, object]:
        """火山方舟开思考模式：嵌套对象 `thinking: {"type": "enabled"}`。"""
        return {"thinking": {"type": "enabled"}}


class DeepSeekProvider(_MultimodalMixin, _OpenAICompatibleBase):
    """DeepSeek 官方 API——默认模型 `deepseek-flash`（即 DeepSeek-V4.1-Flash，
    原生多模态，文本+视觉两用），换模型只改 `model=`。

    接入点：`https://api.deepseek.com`（OpenAI 兼容格式，见官方文档
    https://api-docs.deepseek.com/zh-cn/ ），messages 结构与 DashScope/
    火山方舟一致，走的都是同一套 `POST /chat/completions`。

    **关思考模式的写法与火山方舟同形**：`{"thinking": {"type": "disabled"}}`，
    嵌套对象——DeepSeek 官方文档同时给了 `thinking.type` 与顶层
    `reasoning_effort` 两条路，这里固定走前者，跟 `_disable_thinking_payload()`
    钩子的既有形状（"要么扁平布尔，要么嵌套对象"）对齐，不额外引入第三种形状。

    **`model` 默认值定为 `deepseek-flash`，不再留成"两个候选都不选"。**
    这一点跟最初接入时（0911 早些时候）的判断不同——当时 `deepseek-v4-pro`
    还是并行在用的候选，比照 `ArkProvider` 的 pro/turbo 两候选不预设默认；
    但官方文档已明确 2026-09-14 起 `deepseek-v4-pro` 全量路由到 V4.1 Flash
    （等于官方替我们把选择做掉了，不是项目自己猜的），且 flash 在效果/成本/
    速度上全面优于 v4-pro——这时候还坚持不给默认值，就是揣着明白装糊涂。
    `deepseek-v4-pro` 仍可传（走的是同一个类，只是最终会被官方路由到同一个
    模型），只是不再是构造函数的默认。

    **`token_floor` 沿用基类默认值（`IMAGE_TOKEN_FLOOR = 100`）——0914 一次
    单帧实测证明这个借用值在**本项目实际的分辨率上**够用，但多帧场景仍未标定。**

    实测（0914 10:2x，真实 GB 帧 160×144 RGBA，prompt 是一句中文提问）：
    `input_tokens = 211`，其中图约占 196、纯文字 prompt 约 15——**丢图时会塌到
    十几的量级，floor 100 拦得住**，这条判据在"单帧 + 短 prompt"下不是空转。
    官方文档给的"每张上限约 1024、按尺寸折算"是图片**消耗**的量级，不是
    "图片真被处理时的下界"，两者的角色不同，别混用。

    **多帧那一侧已按 3.4 节的方法用真机账标定（0915）**：`judge` 带最近 3 条
    step 的图（去重后实测 4 张）、`verify`/`summarize` 带全量 entries 的图（29 步
    那局去重后 30 张）。拿**无图**的 `choose_call` 当纯文本基线（≈0.57 tok/字），
    从 `input_tokens` 里扣掉文字成本后每帧落在 **185~198 tok**——与上面单帧实测的
    196 一致、且**不随帧数变**（4 / 7 / 30 张都是这个量级）。floor 判的是**总
    input** 没错，但每帧都远超 100 的门槛（约 2× 余量），"丢图会塌到十几"在多帧 +
    长 prompt 下依然成立：长 prompt 抬高的地板是**纯文本成本**，与"图有没有送到"
    是两笔账，收窄的只是这两者的**比**，不是判据本身。
    """

    PROVIDER_NAME: str = "deepseek"
    BASE_URL = "https://api.deepseek.com"
    API_KEY_ENVS = ("DEEPSEEK_API_KEY",)

    def __init__(
        self,
        model: str = "deepseek-flash",
        *,
        temperature: float,
        max_tokens: int = 25600,
        token_floor: int = IMAGE_TOKEN_FLOOR,
        **kw: object,
    ) -> None:
        """`model` 默认 `deepseek-flash`，理由见类 docstring（官方已把
        v4-pro 路由到它，不是项目单方面替调用方拍板）。`max_tokens` 默认值
        沿用 `QwenProvider` 的实测依据（0924 前 `Action.thought` 不设上限，
        1024/3072 均实测不够，见该类 `__init__` docstring）——这个理由与
        "打的是哪家供应商"无关，是"decide 这条链路本身需要多少输出余量"的
        问题，DeepSeek 侧没有理由更少。**注意 DeepSeek 官方文档给出的
        `max_tokens` 硬上限是 384K**，比 Qwen/Ark 都宽松得多，但这里不因此
        抬高默认值——真正控成本的是 `max_steps` 和 prompt 长度，不是这个数
        （同 `QwenProvider` 的理由）。
        """
        if not model:
            raise ValueError("DeepSeekProvider 的 model 不能是空字符串")
        super().__init__(model, temperature=temperature, max_tokens=max_tokens, **kw)  # type: ignore[arg-type]
        self._floor = token_floor

    def _disable_thinking_payload(self) -> dict[str, object]:
        """DeepSeek 关思考模式的写法：嵌套对象，与火山方舟同形、与 DashScope
        的扁平布尔字段不同——同一个理由：这正是不能把这个字段塞进共享
        `_post()` 的原因，见模块 docstring。"""
        return {"thinking": {"type": "disabled"}}

    def _enable_thinking_payload(self) -> dict[str, object]:
        """DeepSeek 开思考模式：嵌套对象 `thinking: {"type": "enabled"}`（强度用服务端默认
        `high`）；开启后 `temperature` 不生效，思维链在响应的 `reasoning_content` 里，
        本类只读 `content`。"""
        return {"thinking": {"type": "enabled"}}


class ClaudeProvider(_MultimodalMixin, _OpenAICompatibleBase):
    """Anthropic 原生 Messages API；复用传输、超时和错误分类。

    只从 ANTHROPIC_API_KEY 取密钥；采样参数不发送。缓存默认关闭，
    cache_marker 指定动态文字起点，匹配不到或没有静态前缀时不设断点。
    """

    PROVIDER_NAME: str = "claude"
    BASE_URL = "https://api.anthropic.com/v1"
    API_KEY_ENVS = ("ANTHROPIC_API_KEY",)

    def __init__(
        self,
        model: str = "claude-haiku-5-5",
        *,
        temperature: float,
        max_tokens: int = 25600,
        token_floor: int = IMAGE_TOKEN_FLOOR,
        effort: str = "high",
        cache_marker: str | None = None,
        **kw: object,
    ) -> None:
        """接收共同配置；非法 effort 抛 ValueError，密钥缺失由基类报错。

        effort 仅在开启 thinking 时发送；temperature 仅记录、不发送。
        """
        if effort not in ("low", "medium", "high", "xhigh", "max"):
            raise ValueError(f"invalid Claude effort: {effort!r}")
        super().__init__(model, temperature=temperature, max_tokens=max_tokens, **kw)  # type: ignore[arg-type]
        self._floor = token_floor
        self._effort = effort
        self._cache_marker = cache_marker

    def _text_parts(self, prompt: str) -> list[dict]:
        """按首次标记拆分文字，保留全部原文；空前缀不产生缓存块。"""
        position = prompt.find(self._cache_marker) if self._cache_marker else -1
        if position <= 0:
            return [{"type": "text", "text": prompt}]
        return [
            {
                "type": "text",
                "text": prompt[:position],
                "cache_control": {"type": "ephemeral"},
            },
            {"type": "text", "text": prompt[position:]},
        ]

    def _build_request(
        self, content: list[dict] | str, think: bool
    ) -> tuple[str, dict[str, str], dict]:
        """构造原生请求；多模态内容须以文字块开头，图片保持原顺序。"""
        if isinstance(content, str):
            parts = self._text_parts(content)
        else:
            assert content and content[0]["type"] == "text", "expected leading text block"
            parts = self._text_parts(content[0]["text"]) + content[1:]
        body = {
            "model": self._model,
            "max_tokens": self._max_tokens,
            "messages": [{"role": "user", "content": parts}],
            "thinking": {"type": "adaptive" if think else "disabled"},
        }
        if think:
            body["output_config"] = {"effort": self._effort}
        return (
            f"{self._base}/messages",
            {
                "content-type": "application/json",
                "x-api-key": self._key,
                "anthropic-version": "2023-06-01",
            },
            body,
        )

    def _image_part(self, image_b64: str) -> dict:
        """调用方保证完整 PNG data URI；返回去掉 URI 头的原生图片块。"""
        prefix = "data:image/png;base64,"
        assert image_b64.startswith(prefix), "expected PNG data URI"
        return {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/png",
                "data": image_b64.removeprefix(prefix),
            },
        }

    @staticmethod
    def _unpack(resp: dict) -> tuple[str, int, int, int, int, bool]:
        """合并所有正文块并换算 usage；无正文抛 EmptyCompletion。"""
        text = "".join(
            part.get("text", "") for part in resp.get("content", []) if part.get("type") == "text"
        )
        usage = resp.get("usage") or {}
        completion_tokens = int(usage.get("output_tokens", 0))
        reasoning_tokens = int(usage.get("reasoning_tokens", 0))
        finish = str(resp.get("stop_reason") or "")
        if not text.strip():
            raise EmptyCompletion(completion_tokens, reasoning_tokens, finish)
        cached_tokens = int(usage.get("cache_read_input_tokens", 0))
        prompt_tokens = (
            int(usage.get("input_tokens", 0))
            + cached_tokens
            + int(usage.get("cache_creation_input_tokens", 0))
        )
        return (
            text,
            prompt_tokens,
            completion_tokens,
            cached_tokens,
            reasoning_tokens,
            finish == "max_tokens",
        )

    def config(self) -> dict[str, str]:
        """报告配置与采样参数未发送的事实，不包含密钥。"""
        return {
            **super().config(),
            "temperature_sent": "false",
            "effort": self._effort,
            "cache_marker": self._cache_marker or "",
        }


class OpenAIProvider(_MultimodalMixin, _OpenAICompatibleBase):
    """OpenAI Chat Completions；推理和 token 上限使用原生字段。"""

    PROVIDER_NAME: str = "openai"
    BASE_URL = "https://api.openai.com/v1"
    API_KEY_ENVS = ("OPENAI_API_KEY",)

    def __init__(
        self,
        model: str = "gpt-6-luna",
        *,
        temperature: float,
        max_tokens: int = 25600,
        token_floor: int = IMAGE_TOKEN_FLOOR,
        effort: str = "medium",
        cache_marker: str | None = None,
        image_detail: str | None = None,
        **kw: object,
    ) -> None:
        """校验 Luna 支持的 effort 与图片 detail；密钥缺失和共同参数校验由基类处理。

        `cache_marker` 与 `image_detail` 都是可选默认关：为 `None` 时请求形状与
        从前逐字一致。`cache_marker` 只改 messages 的切分，`image_detail` 只改
        图片块的 `image_url`，其余字段仍由各自的原生规则处理。
        """
        if effort not in ("none", "low", "medium", "high", "xhigh", "max"):
            raise ValueError(f"invalid OpenAI effort: {effort!r}")
        if image_detail is not None and image_detail not in ("low", "high", "auto", "original"):
            raise ValueError(f"invalid OpenAI image detail: {image_detail!r}")
        super().__init__(model, temperature=temperature, max_tokens=max_tokens, **kw)  # type: ignore[arg-type]
        self._floor = token_floor
        self._effort = effort
        self._cache_marker = cache_marker
        self._image_detail = image_detail

    def _disable_thinking_payload(self) -> dict[str, object]:
        """显式选择 none，不使用推理 token。"""
        return {"reasoning_effort": "none"}

    def _enable_thinking_payload(self) -> dict[str, object]:
        """使用构造时选定的 effort。"""
        return {"reasoning_effort": self._effort}

    def _split_messages(self, content: list[dict] | str) -> list[dict] | None:
        """按 `cache_marker` 首次出现处把文字切成 developer 与 user 两条消息。

        前置条件：多模态 `content` 以文字块开头（`_send_multimodal` 保证）。
        后置条件：返回 `None` 表示保持单条 user 消息；否则两条消息拼起来
        不丢任何原文，图片块仍按原顺序留在 user 消息里。
        """
        if not self._cache_marker:
            return None
        if isinstance(content, str):
            position = content.find(self._cache_marker)
        else:
            assert content and content[0]["type"] == "text", "expected leading text block"
            position = str(content[0]["text"]).find(self._cache_marker)
        if position <= 0:
            return None
        if isinstance(content, str):
            return [
                {"role": "developer", "content": content[:position]},
                {"role": "user", "content": content[position:]},
            ]
        text = str(content[0]["text"])
        return [
            {"role": "developer", "content": text[:position]},
            {
                "role": "user",
                "content": [{"type": "text", "text": text[position:]}, *content[1:]],
            },
        ]

    def _build_request(
        self, content: list[dict] | str, think: bool
    ) -> tuple[str, dict[str, str], dict]:
        """保持共同请求形状；非 none 推理时不发送采样温度。"""
        url, headers, body = super()._build_request(content, think)
        body["max_completion_tokens"] = body.pop("max_tokens")
        if body["reasoning_effort"] != "none":
            body.pop("temperature")
        messages = self._split_messages(content)
        if messages is not None:
            body["messages"] = messages
        return url, headers, body

    def _image_part(self, image_b64: str) -> dict:
        """默认沿用基类图片块；给定 detail 时写进每个 image_url。"""
        if self._image_detail is None:
            return super()._image_part(image_b64)
        return {
            "type": "image_url",
            "image_url": {"url": image_b64, "detail": self._image_detail},
        }

    def config(self) -> dict[str, str]:
        """报告默认思考设置下是否发送温度；逐请求覆盖仍以实际 effort 为准。"""
        return {
            **super().config(),
            "effort": self._effort,
            "temperature_sent": str(not self._thinking or self._effort == "none").lower(),
            "cache_marker": self._cache_marker or "",
        }


# ---- 执行方桥 ----


class ExecutorBridgeProvider:
    """通过请求、回复文件让执行方会话实时提供模型输出。"""

    PROVIDER_NAME: str = "executor"
    multimodal: bool = True
    model_name: str

    def __init__(
        self, model: str, *, temperature: float, timeout: float = 45, **kwargs: object
    ) -> None:
        del temperature, timeout
        bridge_dir = os.environ.get("EXECUTOR_BRIDGE_DIR")
        if not bridge_dir:
            raise RuntimeError("EXECUTOR_BRIDGE_DIR 未设置，无法初始化执行方桥")
        self._root = pathlib.Path(bridge_dir).expanduser().resolve()
        self._timeout_s = float(os.environ.get("EXECUTOR_BRIDGE_TIMEOUT_S", "3600"))
        self._model = model
        self.model_name = model
        self._thinking = bool(kwargs.get("thinking", False))

    def complete(self, req: LlmCompleteReq, *, timeout_s: float | None = None) -> LlmCompleteResp:
        del timeout_s
        text = self._exchange(
            "complete", req.prompt, self._thinking if req.thinking is None else req.thinking, []
        )
        return LlmCompleteResp(text=text, truncated=False, timeout_s=self._timeout_s)

    def describe(
        self, req: VisionDescribeReq, *, timeout_s: float | None = None
    ) -> VisionDescribeResp:
        del timeout_s  # 桥用自己的等待上限，忽略调用点为远程 API 设的短超时
        for encoded in req.images:
            header, separator, payload = encoded.partition(",")
            if not separator or "base64" not in header:
                raise ValueError("执行方桥只接受 PNG base64 data URI 图片")
            if "image/png" not in header:
                raise ValueError("执行方桥图片必须是 PNG data URI")
        text = self._exchange("describe", req.prompt, self._thinking, req.images)
        return VisionDescribeResp(
            text=text, truncated=False, timeout_s=self._timeout_s, reasoning_content=""
        )

    def _exchange(
        self, request_type: str, prompt: str, thinking: bool | None, encoded_images: list[str]
    ) -> str:
        """发出一条请求、等候配对回复并记下往返账。"""
        requests = self._root / "requests"
        requests.mkdir(parents=True, exist_ok=True)
        existing_sequences = [
            int(path.name.split("-", 1)[0])
            for path in requests.glob("*.json")
            if path.name.split("-", 1)[0].isdigit()
        ]
        sequence = max(existing_sequences, default=0) + 1
        role = _executor_role()
        started_at = time.time()
        request = self._write_request(
            sequence, role, request_type, started_at, prompt, thinking, encoded_images
        )
        response_path = self._wait_for_response(sequence)
        response = json.loads(response_path.read_text(encoding="utf-8"))
        if not isinstance(response, dict) or not isinstance(response.get("text"), str):
            raise ValueError(f"执行方桥回复 {sequence} 必须是包含字符串 text 的 JSON 对象")
        ended_at = time.time()
        self._append_log(sequence, role, started_at, ended_at, request, response_path)
        return response["text"]

    def _write_request(
        self,
        sequence: int,
        role: str,
        request_type: str,
        started_at: float,
        prompt: str,
        thinking: bool | None,
        encoded_images: list[str],
    ) -> dict[str, object]:
        """落盘请求正文与图片文件，并返回日志所需的请求对象。"""
        image_dir = self._root / "images"
        image_dir.mkdir(parents=True, exist_ok=True)
        image_names: list[str] = []
        for index, data_uri in enumerate(encoded_images):
            _, _, payload = data_uri.partition(",")
            image_name = f"{sequence}-{index}.png"
            (image_dir / image_name).write_bytes(base64.b64decode(payload))
            image_names.append(image_name)
        request = {
            "sequence": sequence,
            "timestamp": started_at,
            "type": request_type,
            "role": role,
            "prompt": prompt,
            "thinking": thinking,
            "images": image_names,
            "model": self._model,
        }
        (self._root / "requests" / f"{sequence}-{role}.json").write_text(
            json.dumps(request, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return request

    def _wait_for_response(self, sequence: int) -> pathlib.Path:
        """使用桥自身超时等待此序号的回复文件。"""
        responses = self._root / "responses"
        responses.mkdir(parents=True, exist_ok=True)
        response_path = responses / f"{sequence}.json"
        deadline = time.monotonic() + self._timeout_s
        while not response_path.exists():
            if time.monotonic() >= deadline:
                raise ToolTimeout(f"执行方桥等待回复超时（序号 {sequence}，{self._timeout_s:g}s）")
            time.sleep(min(0.05, max(0.001, deadline - time.monotonic())))

        return response_path

    def _append_log(
        self,
        sequence: int,
        role: str,
        started_at: float,
        ended_at: float,
        request: dict[str, object],
        response_path: pathlib.Path,
    ) -> None:
        """追加这次往返的时间与字节数。"""
        log_entry = {
            "sequence": sequence,
            "role": role,
            "started_at": started_at,
            "ended_at": ended_at,
            "request_bytes": len(json.dumps(request, ensure_ascii=False).encode("utf-8")),
            "response_bytes": response_path.stat().st_size,
        }
        with (self._root / "log.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(log_entry, ensure_ascii=False) + "\n")


def _executor_role() -> str:
    """由 Brain 的公开调用点方法名推断当前请求角色。"""
    roles = {
        "choose",
        "plan",
        "decompose",
        "judge",
        "verify",
        "summarize",
        "summarize_run",
        "select_expansion",
    }
    for frame in inspect.stack()[2:]:
        if (
            frame.function in roles
            and frame.frame.f_globals.get("__name__") == "pokemon_agent.brain.brain"
        ):
            return frame.function
    return "unknown"


# ---- 选型表：型号名 → 厂商类（0914 起） ----
#
_PROVIDER_PREFIXES: tuple[tuple[str, type], ...] = (
    ("executor", ExecutorBridgeProvider),
    ("deepseek", DeepSeekProvider),
    ("doubao", ArkProvider),
    ("qwen", QwenProvider),
    ("claude-", ClaudeProvider),
    ("gpt-", OpenAIProvider),
)
"""**前缀 → 厂商类**，按顺序匹配第一个命中的。加一家供应商 = 这里加一行（顺序即优先级）。"""


def provider_for(
    model: str,
    *,
    temperature: float,
    max_tokens: int | None = None,
    timeout: float = 45,
    json_mode: bool = False,
    thinking: bool = False,
    vision_dump_dir: str | None = None,
    cache_marker: str | None = None,
) -> _OpenAICompatibleBase:
    """按型号名造一个 provider 实例——**"哪条链路接哪家厂商"的唯一判据**。

    与 `_PROVIDER_PREFIXES` 的分工：那张表回答"这个型号名属于谁"，本函数把它变成
    一个实例。`QwenProvider`/`ArkProvider`/`DeepSeekProvider` 三个类都实现
    `complete()`（当 LLM）与 `describe()`（当视觉），所以同一个返回值既能喂给
    brain 的四条链路，也能喂给 world 的感知——**返回类型只有基类，用途由调用方决定**
    （模块 docstring 第 1 条：一个供应商一个类，不按用途分）。

    **`max_tokens=None` 时不传这个参数**，让各厂商类用自己的默认值——这一手是有意的：
    三个类的默认值（都是 25600）各自带着实测依据（见 `QwenProvider.__init__` 那段
    "1024/3072 均不够"），抄一份到这里就是第二处真源，改一处不改另一处不会报错。

    前置条件：`model` 非空，且其前缀在 `_PROVIDER_PREFIXES` 里。
    后置条件：返回实例的 `BASE_URL`/`API_KEY_ENVS` 来自命中那个类——**厂商名与
    接入点永远配套**，不存在"传了豆包的类、打的是 DashScope 的 URL"。
    `timeout`：单请求超时秒数（转发给 Provider 构造，最终是 `_post` 的 socket
    超时与总时长硬闸的基准）。**视觉调用方给 20、文本链用缺省 45**——trace 实测
    （PASS 局 `realcheck-0914-202735`）：视觉单次 max 1.16s、决策 max 8.24s，
    两者差 7 倍，一个阈值套两头要么放文本的松、要么给视觉白等。

    `vision_dump_dir`：非空时把实际送出的图落到该目录（排查用）。

    `cache_marker`：Claude/OpenAI 的可选静态前缀分界；其他厂商使用自身自动缓存。

    `json_mode` / `thinking`：转发给 Provider 构造的 JSON 输出开关与思考模式开关，
    含义与前提见 `_OpenAICompatibleBase.__init__`；默认都是 `False`。

    失败：型号名前缀不认识时抛 `ValueError`。**刻意不用 `assert`**：型号名来自
    装配点的配置，不是"调用方"，配置写错是预期内的运行时情况（AGENTS.md 第三节
    第 4 条：assert 不校验外部输入）——而且它要在**装配期**就炸，不是等第一次
    调用 404（那时错误信息只有一个 HTTP 状态码，指不回型号名）。
    """
    if not model:
        raise ValueError("provider_for() got an empty model name")
    head = model.strip().lower()
    for prefix, provider_cls in _PROVIDER_PREFIXES:
        if head.startswith(prefix):
            kwargs: dict[str, object] = {} if max_tokens is None else {"max_tokens": max_tokens}
            kwargs["timeout"] = timeout
            kwargs["json_mode"] = json_mode
            kwargs["thinking"] = thinking
            kwargs["vision_dump_dir"] = vision_dump_dir
            if cache_marker is not None and provider_cls in (ClaudeProvider, OpenAIProvider):
                kwargs["cache_marker"] = cache_marker
            return provider_cls(model, temperature=temperature, **kwargs)
    known = " / ".join(f"{prefix}*" for prefix, _ in _PROVIDER_PREFIXES)
    raise ValueError(
        f"型号名 {model!r} 的前缀不在选型表里（认得的是 {known}）——"
        "加一家供应商要同时改 _PROVIDER_PREFIXES 与它的 Provider 类"
    )
