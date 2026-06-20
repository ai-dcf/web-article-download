#!/usr/bin/env python3
"""本地文档解析脚本。

支持 PDF、Word (.docx)、Markdown、TXT 格式的文件解析。
提取纯文本和媒体链接。

用法:
    python extract_content.py --input_file <文件路径>
"""

import argparse
import json
import os
import re
import sys


def extract_pdf(file_path):
    """使用 PyMuPDF 解析 PDF 文件。"""
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return {"done": False, "code": 1001,
                "msg": "PyMuPDF not installed. Run: pip install PyMuPDF==1.25.5"}

    try:
        doc = fitz.open(file_path)
        text_parts = []
        media_links = []

        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text("text")
            if text.strip():
                text_parts.append(text.strip())

            # 提取图片
            for img_index, img in enumerate(page.get_images(full=True)):
                xref = img[0]
                try:
                    base_image = doc.extract_image(xref)
                    if base_image and base_image.get("image"):
                        # 图片保存为临时文件，返回路径
                        img_ext = base_image.get("ext", "png")
                        img_filename = f"page{page_num + 1}_img{img_index + 1}.{img_ext}"
                        media_links.append({
                            "type": "image",
                            "filename": img_filename,
                            "format": img_ext,
                        })
                except Exception:
                    pass

        doc.close()
        full_text = "\n\n".join(text_parts)

        # 尝试从第一页提取标题
        title = ""
        if text_parts:
            first_lines = text_parts[0].split("\n")
            for line in first_lines:
                line = line.strip()
                if line and len(line) < 100:
                    title = line
                    break

        return {
            "done": True,
            "code": 0,
            "data": {
                "title": title,
                "content_text": full_text,
                "content_html": "",
                "media_links": media_links,
            }
        }
    except Exception as e:
        return {"done": False, "code": 1000, "msg": f"PDF解析失败: {e}"}


def extract_docx(file_path):
    """使用 python-docx 解析 Word (.docx) 文件。"""
    try:
        from docx import Document
    except ImportError:
        return {"done": False, "code": 1001,
                "msg": "python-docx not installed. Run: pip install python-docx==1.1.2"}

    try:
        doc = Document(file_path)
        text_parts = []
        media_links = []

        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                text_parts.append(text)

        # 提取图片（通过关系获取）
        for rel in doc.part.rels.values():
            if "image" in rel.reltype:
                media_links.append({
                    "type": "image",
                    "filename": os.path.basename(rel.target_ref),
                    "format": rel.target_ref.split(".")[-1] if "." in rel.target_ref else "",
                })

        full_text = "\n\n".join(text_parts)

        # 尝试提取标题（第一个非空段落或文档标题）
        title = ""
        if doc.paragraphs:
            for para in doc.paragraphs:
                if para.text.strip():
                    if para.style and para.style.name and "heading" in para.style.name.lower():
                        title = para.text.strip()
                        break
                    elif not title:
                        title = para.text.strip()[:100]

        return {
            "done": True,
            "code": 0,
            "data": {
                "title": title,
                "content_text": full_text,
                "content_html": "",
                "media_links": media_links,
            }
        }
    except Exception as e:
        return {"done": False, "code": 1000, "msg": f"Word解析失败: {e}"}


def extract_markdown(file_path):
    """解析 Markdown 文件，提取文本和图片链接。"""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        return {"done": False, "code": 1000, "msg": f"Markdown文件读取失败: {e}"}

    # 提取标题（第一个 # 标题）
    title = ""
    title_match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
    if title_match:
        title = title_match.group(1).strip()

    # 提取图片链接
    media_links = []
    for match in re.finditer(r"!\[([^\]]*)\]\(([^)]+)\)", content):
        url = match.group(2)
        if url and not url.startswith("data:"):
            media_links.append({"type": "image", "url": url})

    # 提取视频链接
    for match in re.finditer(r"\[([^\]]*视频[^\]]*)\]\(([^)]+)\)", content, re.IGNORECASE):
        url = match.group(2)
        if url:
            media_links.append({"type": "video", "url": url})

    return {
        "done": True,
        "code": 0,
        "data": {
            "title": title,
            "content_text": content,
            "content_html": "",
            "media_links": media_links,
        }
    }


def extract_txt(file_path):
    """解析纯文本文件。"""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
    except UnicodeDecodeError:
        try:
            with open(file_path, "r", encoding="gbk") as f:
                content = f.read()
        except Exception as e:
            return {"done": False, "code": 1000, "msg": f"TXT文件读取失败: {e}"}
    except Exception as e:
        return {"done": False, "code": 1000, "msg": f"TXT文件读取失败: {e}"}

    # 尝试提取标题（第一行非空文本）
    title = ""
    for line in content.split("\n"):
        line = line.strip()
        if line:
            title = line[:100]
            break

    return {
        "done": True,
        "code": 0,
        "data": {
            "title": title,
            "content_text": content,
            "content_html": "",
            "media_links": [],
        }
    }


def main():
    parser = argparse.ArgumentParser(description="本地文档解析")
    parser.add_argument("--input_file", required=True, help="文件路径")
    args = parser.parse_args()

    file_path = args.input_file
    if not os.path.exists(file_path):
        result = {"done": False, "code": 1000, "msg": f"文件不存在: {file_path}"}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    ext = os.path.splitext(file_path)[1].lower()

    extractors = {
        ".pdf": extract_pdf,
        ".docx": extract_docx,
        ".md": extract_markdown,
        ".markdown": extract_markdown,
        ".txt": extract_txt,
    }

    extractor = extractors.get(ext)
    if not extractor:
        result = {
            "done": False, "code": 1000,
            "msg": f"不支持的文件格式: {ext}。支持: PDF, Word(.docx), Markdown, TXT"
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    result = extractor(file_path)

    # 添加来源信息
    if result.get("done") and result.get("data"):
        result["data"]["source_file"] = os.path.basename(file_path)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
