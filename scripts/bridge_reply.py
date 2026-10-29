"""原子写入执行方桥请求对应的文本回复。"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import tempfile


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sequence", type=int)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=pathlib.Path)
    source.add_argument("--text")
    args = parser.parse_args()
    bridge_dir = os.environ.get("EXECUTOR_BRIDGE_DIR")
    if not bridge_dir:
        parser.error("EXECUTOR_BRIDGE_DIR 未设置")
    root = pathlib.Path(bridge_dir).expanduser().resolve()
    request_paths = list((root / "requests").glob(f"{args.sequence}-*.json"))
    if len(request_paths) != 1:
        parser.error(f"序号 {args.sequence} 不存在或请求文件不唯一")
    responses = root / "responses"
    responses.mkdir(parents=True, exist_ok=True)
    destination = responses / f"{args.sequence}.json"
    if destination.exists():
        parser.error(f"序号 {args.sequence} 已经回复过")
    text = args.file.read_text(encoding="utf-8") if args.file is not None else args.text
    payload = json.dumps({"text": text}, ensure_ascii=False)
    temporary_path: pathlib.Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=responses,
            prefix=f".{args.sequence}-",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary_path = pathlib.Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if destination.exists():
            parser.error(f"序号 {args.sequence} 已经回复过")
        temporary_path.replace(destination)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
    print(f"已回复序号 {args.sequence}。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
