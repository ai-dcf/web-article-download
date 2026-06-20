#!/usr/bin/env python3
"""非飞书渠道回复渲染器。

将抓取结果格式化为 Markdown 代码块，适用于非飞书渠道直接回复用户。

用法:
    python render_markdown_reply.py <title> <src_url> <markdown_file>
"""

import json
import sys
from pathlib import Path

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def render_reply(title: str, src_url: str, markdown: str) -> str:
    body = markdown.strip()
    return (
        "```markdown\n"
        f"# {title}\n\n"
        f"原文链接：{src_url}\n\n"
        f"{body}\n"
        "```"
    )


def main() -> int:
    if len(sys.argv) != 4:
        print("usage: render_markdown_reply.py <title> <src_url> <markdown_file>", file=sys.stderr)
        return 2
    title, src_url, markdown_file = sys.argv[1:4]
    markdown = Path(markdown_file).read_text(encoding="utf-8")
    print(render_reply(title, src_url, markdown))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
