"""流式生成的增量解析：从模型 JSON 输出里解码 answer_md，边解边下发。

为什么不是纯文本流：生成契约（docs/05 第 6.4 节）要求每条事实句带 [Sx]，句柄必须
∈ 本轮证据；模型输出仍是 JSON，citations[].quote 供 L2 定位校验。JSON 里的
answer_md 是字符串值，可以逐字符解码后立即下发，citations 留到流结束再整体校验，
安全边界不变，只是把"等整段"换成"边解边发"。

三条护栏：
1. 句柄白名单：解出的 [Sx] 不在本轮证据集合里，立刻记 violation，调用方中止生成；
2. 尾字符暂存：末尾若像半个句柄（如 "[S"），压住不发，等下一个分片补齐；
3. 正文一致性：流结束后调用方比对"已下发文本"与"校验后文本"，不一致就下发 reset
   覆盖前端已渲染内容（见 qa/graph.py）。
"""

from __future__ import annotations

import re

HANDLE_RE = re.compile(r"\[S(\d{1,2})\]")
KEY = '"answer_md"'

# \uXXXX 之外的单字符转义；JSON 只允许这几个
_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "b": "\b",
    "f": "\f",
}

# 末尾可能是半个句柄：以 [ 开头、最多 4 个非括号字符且还没闭合
_TAIL_RE = re.compile(r"\[[^\[\]]{0,4}$")


class AnswerStreamDecoder:
    """把流式 JSON 分片解成正文增量，并逐个校验出现的句柄。

    用法：`feed(chunk)` 返回可下发的文本（可能为空），`flush()` 放出压住的尾巴，
    `violation` 非空表示正文引用了证据里没有的句柄，调用方必须中止。
    """

    def __init__(self, allowed: set[str]) -> None:
        self.allowed = allowed
        self.raw = ""  # 已收到的完整原始输出，供最终 envelope 解析
        self.text = ""  # 已解码的正文（含压住的尾巴）
        self.violation: str | None = None
        self._pos = 0  # 解码游标（进入 string 状态后有效）
        self._state = "seek"  # seek | string | done
        self._pending = ""

    def feed(self, chunk: str) -> str:
        self.raw += chunk
        if self._state == "done":
            return ""
        if self._state == "seek" and not self._seek():
            return ""
        decoded = self._consume()
        if not decoded:
            return ""
        self.text += decoded
        self._scan_handles()
        return self._release(decoded)

    def flush(self) -> str:
        """流结束：放出被压住的尾巴（可能是完整的句柄或普通字符）。"""
        tail, self._pending = self._pending, ""
        return tail

    def _seek(self) -> bool:
        """定位 "answer_md" 的字符串值起点；citations 排在前面时先跳过。"""
        index = self.raw.find(KEY)
        if index < 0:
            return False
        cursor = index + len(KEY)
        while cursor < len(self.raw) and self.raw[cursor] in " \t\r\n:":
            cursor += 1
        if cursor >= len(self.raw):
            return False
        if self.raw[cursor] != '"':
            # 值不是字符串（模型跑偏）：不再流式，交给最终整体校验处理
            self._state = "done"
            return False
        self._pos = cursor + 1
        self._state = "string"
        return True

    def _consume(self) -> str:
        out: list[str] = []
        length = len(self.raw)
        while self._pos < length:
            char = self.raw[self._pos]
            if char == "\\":
                if length - self._pos < 2:
                    break  # 转义序列跨分片，等下一段
                kind = self.raw[self._pos + 1]
                if kind == "u":
                    if length - self._pos < 6:
                        break
                    try:
                        out.append(chr(int(self.raw[self._pos + 2 : self._pos + 6], 16)))
                    except ValueError:
                        self._state = "done"
                        break
                    self._pos += 6
                    continue
                mapped = _ESCAPES.get(kind)
                if mapped is None:
                    self._state = "done"
                    break
                out.append(mapped)
                self._pos += 2
                continue
            if char == '"':
                self._state = "done"
                self._pos += 1
                break
            out.append(char)
            self._pos += 1
        return "".join(out)

    def _scan_handles(self) -> None:
        if self.violation is not None:
            return
        start = max(0, len(self.text) - 8)
        for match in HANDLE_RE.finditer(self.text, start):
            handle = f"S{match.group(1)}"
            if handle not in self.allowed:
                self.violation = handle
                return

    def _release(self, decoded: str) -> str:
        combined = self._pending + decoded
        match = _TAIL_RE.search(combined)
        if match:
            self._pending = combined[match.start() :]
            combined = combined[: match.start()]
        else:
            self._pending = ""
        return combined
