"""等待并展示执行方桥中的下一条未回复请求。"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time


def main() -> int:
    # Windows 控制台默认 GBK，打印中文提示词会抛 UnicodeEncodeError；统一用 UTF-8 输出
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness-pid", type=int)
    parser.add_argument("--timeout", type=float, default=None)
    args = parser.parse_args()
    bridge_dir = os.environ.get("EXECUTOR_BRIDGE_DIR")
    if not bridge_dir:
        parser.error("EXECUTOR_BRIDGE_DIR 未设置")
    root = pathlib.Path(bridge_dir).expanduser().resolve()
    requests = root / "requests"
    deadline = None if args.timeout is None else time.monotonic() + args.timeout
    shown: set[int] = set()
    while True:
        if requests.exists():
            for path in sorted(
                requests.glob("*.json"), key=lambda item: int(item.name.split("-", 1)[0])
            ):
                request = json.loads(path.read_text(encoding="utf-8"))
                sequence = int(request["sequence"])
                if sequence in shown or (root / "responses" / f"{sequence}.json").exists():
                    continue
                shown.add(sequence)
                print(f"序号：{sequence}  角色：{request['role']}  类型：{request['type']}")
                print("提示词：")
                print(request["prompt"])
                for image_name in request["images"]:
                    print(f"图片：{(root / 'images' / image_name).resolve()}")
                return 0
        if args.harness_pid is not None and not _process_exists(args.harness_pid):
            print(f"没有待答请求；harness 进程 {args.harness_pid} 已结束。")
            return 0
        if deadline is not None and time.monotonic() >= deadline:
            print("等待下一条请求超时。")
            return 1
        time.sleep(0.1)


def _process_exists(pid: int) -> bool:
    if os.name == "nt":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


if __name__ == "__main__":
    raise SystemExit(main())
