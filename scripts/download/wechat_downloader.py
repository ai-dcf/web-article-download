#!/usr/bin/env python3
"""WechatDownloader -- handles mp.weixin.qq.com articles (pure Python).

No Node.js dependency. Uses requests + BeautifulSoup + regex for
script-tag variable extraction.
"""

import base64
import html as html_module
import json
import os
import re
from datetime import datetime
from urllib.parse import parse_qs, unquote, urlparse

from .base import BaseDownloader
from .utils import safe_title, write_md_file, normalize_html_for_images, strip_tail_noise, resolve_download_dir

_ERROR_CODES = {
    1000: "文章获取失败",
    1001: "无法获取文章信息",
    1002: "请求失败",
    1003: "响应为空",
    1004: "访问过于频繁",
    1005: "脚本解析失败",
    1006: "公众号已迁移",
    2001: "请提供文章内容或链接",
    2002: "链接已过期",
    2003: "内容涉嫌侵权，无法查看",
    2004: "无法获取迁移后的链接",
    2005: "内容已被发布者删除",
    2006: "内容因违规无法查看",
    2007: "内容发送失败无法查看",
    2008: "系统出错",
    2009: "不支持的链接",
    2010: "内容获取失败",
    2011: "由用户投诉并经平台审核，涉嫌过度营销、骚扰用户",
    2012: "此帐号已被屏蔽，内容无法查看",
    2013: "此帐号已自主注销，内容无法查看",
    2014: "此内容被投诉且经审核确认存在不实信息",
    2015: "此帐号处于帐号迁移流程中",
    2016: "由用户投诉并经平台审核，涉嫌冒名侵权",
}

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def _error(code: int) -> dict:
    return {"done": False, "code": code, "msg": _ERROR_CODES.get(code, "未知错误")}


def _normalize_url(url: str) -> str:
    url = url.replace("&amp;", "&")
    parts = url.split("?", 1)
    if len(parts) == 1:
        return parts[0]
    qs = parse_qs(parts[1], keep_blank_values=True)
    # Re-encode to canonical form
    from urllib.parse import urlencode

    return f"{parts[0]}?{urlencode(qs, doseq=True)}"


def _get_parameter_by_name(name: str, url: str) -> str | None:
    parsed = urlparse(url.replace("&amp;", "&"))
    params = parse_qs(parsed.query)
    vals = params.get(name)
    return vals[0] if vals else None


def _extract_script_var(script_text: str, var_name: str) -> str | None:
    """Extract a string variable assignment from script text."""
    patterns = [
        rf'var\s+{re.escape(var_name)}\s*=\s*"([^"]*)"',
        rf'var\s+{re.escape(var_name)}\s*=\s*\'([^\']*)\'',
        rf'window\.{re.escape(var_name)}\s*=\s*"([^"]*)"',
        rf'window\.{re.escape(var_name)}\s*=\s*\'([^\']*)\'',
        rf'{re.escape(var_name)}\s*:\s*"([^"]*)"',
        rf'{re.escape(var_name)}\s*:\s*\'([^\']*)\'',
    ]
    for pat in patterns:
        m = re.search(pat, script_text)
        if m:
            val = m.group(1)
            # Some values contain escaped quotes
            val = val.replace('\\"', '"').replace("\\'", "'")
            return val
    return None


def _extract_d_field(script_text: str, field: str) -> str | None:
    """Extract d.field = 'value' from script text."""
    for pat in [
        rf'd\.{re.escape(field)}\s*=\s*"([^"]*)"',
        rf'd\.{re.escape(field)}\s*=\s*\'([^\']*)\'',
    ]:
        m = re.search(pat, script_text)
        if m:
            return m.group(1)
    return None


def _format_timestamp(ts: int | str) -> str:
    try:
        ts_int = int(ts)
        if ts_int < 1_000_000_000_000:
            dt = datetime.fromtimestamp(ts_int)
        else:
            dt = datetime.fromtimestamp(ts_int / 1000)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return ""


class WechatDownloader(BaseDownloader):
    """Download WeChat Official Account articles."""

    def can_handle(self, url: str) -> bool:
        return "mp.weixin.qq.com" in url

    def download(self, url: str, output_dir: str, *, mode: str = "auto") -> dict:
        result = self._extract(url)
        if not result.get("done"):
            return result

        data = result.get("data", {})
        title = data.get("title", "wechat_article")
        s_title = safe_title(title)
        content_markdown = data.get("content_markdown", "") or data.get("content_text", "")
        raw_html = data.get("raw_html", "")
        media_links = data.get("media_links", [])

        article_dir = resolve_download_dir(output_dir, title)

        # Save Markdown (for AI reading and human readability)
        md_filepath = os.path.join(article_dir, f"{s_title}.md")
        write_md_file(
            md_filepath,
            title,
            content_markdown,
            author=data.get("author", ""),
            publish_time=data.get("publish_time", ""),
        )

        # Save raw HTML (preserve complete DOM structure for precise extraction)
        html_filepath = os.path.join(article_dir, f"{s_title}.html")
        with open(html_filepath, "w", encoding="utf-8") as f:
            f.write(raw_html)

        return {
            "done": True,
            "code": 0,
            "file_path": md_filepath,
            "file_type": ".md",
            "title": title,
            "author": data.get("author", ""),
            "media_links": media_links,
            "fetch_mode": "wechat_python",
            "files": {
                "md": md_filepath,
                "html": html_filepath,
            },
        }

    # ------------------------------------------------------------------
    # Extraction pipeline
    # ------------------------------------------------------------------

    def _extract(self, url: str) -> dict:
        normalized = _normalize_url(url)
        if not re.search(r"https?://mp\.weixin\.qq\.com", normalized):
            return _error(2009)

        html = self._fetch_html(normalized)
        if isinstance(html, dict):
            return html

        err = self._detect_errors(html)
        if err:
            return err

        return self._parse_html(html, normalized)

    def _fetch_html(self, url: str) -> str | dict:
        try:
            import requests
        except ImportError:
            return _error(1001)

        try:
            resp = requests.get(url, headers=_HEADERS, timeout=20)
            resp.encoding = "utf-8"
            return resp.text
        except Exception as e:
            return _error(1002)

    def _detect_errors(self, html: str) -> dict | None:
        if not html:
            return _error(1003)

        has_js_content = (
            'id="js_content"' in html
            or "id='js_content'" in html
            or 'id=\\"js_content\\"' in html
        )

        # Rate limit
        if "访问过于频繁" in html and not has_js_content:
            return _error(1004)
        # Expired
        if "链接已过期" in html and not has_js_content:
            return _error(2002)
        # Infringement
        if "被投诉且经审核涉嫌侵权，无法查看" in html:
            return _error(2003)
        # Transfer
        if "该公众号已迁移" in html:
            m = re.search(r"var\s+transferTargetLink\s*=\s*'([^']+)'", html)
            if m:
                return self._extract(m.group(1))
            return _error(2004)
        # Deleted
        if "该内容已被发布者删除" in html:
            return _error(2005)
        # Violation
        if "此内容因违规无法查看" in html:
            return _error(2006)
        # Send failed
        if "此内容发送失败无法查看" in html:
            return _error(2007)
        # Over-marketing
        if "由用户投诉并经平台审核，涉嫌过度营销" in html:
            return _error(2011)
        # Blocked account
        if "此帐号已被屏蔽" in html and not has_js_content:
            return _error(2012)
        # Self-cancelled
        if "此帐号已自主注销" in html and not has_js_content:
            return _error(2013)
        # Transfer in progress
        if not has_js_content and "此帐号处于帐号迁移流程中" in html:
            return _error(2015)
        # Rumor
        if "page_rumor" in html and not has_js_content:
            return _error(2014)
        # Fake name infringement
        if "投诉类型" in html and "冒名侵权" in html:
            return _error(2016)

        # No js_content at all
        if not has_js_content:
            if "cover_url" in html:
                # Possibly image-only page; allow parse to continue
                return None
            return _error(1000)

        # DOM-based error checks
        try:
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(html, "lxml")
            msg_title = soup.select_one(".weui-msg__title")
            if msg_title and msg_title.get_text(strip=True) == "链接已过期":
                return _error(2002)
            global_err = soup.select_one(".global_error_msg.warn")
            if global_err and "系统出错" in global_err.get_text():
                return _error(2008)
        except ImportError:
            pass

        return None

    def _parse_html(self, html: str, url: str) -> dict:
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            return _error(1001)

        # Pre-process like extract.js
        html = html.replace(">微信号", ' id="append-account-alias">微信号')
        html = html.replace(">功能介绍", ' id="append-account-desc">功能介绍')

        soup = BeautifulSoup(html, "lxml")

        # --- Type detection ---
        article_type = self._detect_type(html, soup)

        # --- Account info ---
        account_name = ""
        account_alias = ""
        account_desc = ""
        account_avatar = ""
        account_biz = ""
        account_biz_number = None

        profile_nickname = soup.select_one(".profile_nickname")
        if profile_nickname:
            account_name = profile_nickname.get_text(strip=True)

        alias_el = soup.select_one("#append-account-alias")
        if alias_el:
            nxt = alias_el.find_next_sibling("span")
            if nxt:
                account_alias = nxt.get_text(strip=True)

        desc_el = soup.select_one("#append-account-desc")
        if desc_el:
            nxt = desc_el.find_next_sibling("span")
            if nxt:
                account_desc = nxt.get_text(strip=True)

        if not account_desc:
            meta_values = soup.select(".profile_meta_value")
            if len(meta_values) > 1:
                txt = meta_values[1].get_text(strip=True)
                if len(txt) > 10:
                    account_desc = txt

        # --- Author ---
        author = ""
        author_meta = soup.select_one("meta[name='author']")
        if author_meta:
            author = author_meta.get("content", "")
        if not author:
            author_el = soup.select_one("#js_author_name")
            if author_el:
                author = author_el.get_text(strip=True)
        if not author and account_name:
            author = account_name

        # --- Content & media ---
        content_html = ""
        content_text = ""
        content_markdown = ""
        media_links: list[str] = []

        content_el = soup.select_one("#js_content")
        if content_el:
            content_html = str(content_el)

            # Convert HTML to Markdown via html2text (preserves structure + inline images)
            try:
                import html2text as h2t
                processed_html = normalize_html_for_images(content_html)
                converter = h2t.HTML2Text()
                converter.ignore_links = False
                converter.ignore_images = False
                converter.body_width = 0
                content_markdown = converter.handle(processed_html).strip()
                content_markdown = strip_tail_noise(content_markdown)
            except ImportError:
                # Fallback: plain text extraction (loses formatting and image positions)
                content_markdown = ""
                content_text = content_el.get_text(separator="\n", strip=True)

            # Collect media links for metadata (separate from body text)
            for img in content_el.select("img"):
                src = img.get("data-src") or img.get("src", "")
                if src and not src.startswith("data:"):
                    media_links.append(src)
            for video in content_el.select("video"):
                src = video.get("src", "")
                if src:
                    media_links.append(src)

        # --- Script variable extraction ---
        extra = self._extract_script_vars(html)
        if extra.get("biz"):
            account_biz = extra["biz"]
            try:
                account_biz_number = int(base64.b64decode(account_biz).decode("utf-8"))
            except Exception:
                pass

        # --- Post/Repost script data (msg_title, msg_desc, ct, etc.) ---
        post_data = self._extract_post_script_data(html)

        # --- Picture page info ---
        picture_list = self._extract_picture_page_info(html)

        # --- Title ---
        title = ""
        if post_data.get("msg_title"):
            title = post_data["msg_title"]
        if not title and extra.get("msg_title"):
            title = extra["msg_title"]
        if not title:
            rich_title = soup.select_one(".rich_media_title")
            if rich_title:
                title = rich_title.get_text(strip=True)
        if not title:
            og_title = soup.select_one("meta[property='og:title']")
            if og_title:
                title = og_title.get("content", "")
        if title:
            title = html_module.unescape(title)

        # --- Description / cover ---
        msg_desc = ""
        msg_cover = ""
        if post_data.get("msg_desc"):
            msg_desc = post_data["msg_desc"]
        if not msg_desc:
            og_desc = soup.select_one("meta[property='og:description']")
            if og_desc:
                msg_desc = og_desc.get("content", "")
        if not msg_desc:
            meta_desc = soup.select_one("meta[name='description']")
            if meta_desc:
                msg_desc = meta_desc.get("content", "")

        og_image = soup.select_one("meta[property='og:image']")
        if og_image:
            msg_cover = og_image.get("content", "")

        # --- Publish time ---
        publish_time = ""
        if post_data.get("ct"):
            publish_time = _format_timestamp(post_data["ct"])
        if not publish_time:
            time_el = soup.select_one("#publish_time") or soup.select_one("#post-date")
            if time_el:
                publish_time = time_el.get_text(strip=True)
        if not publish_time and "d.ct" in html:
            m = re.search(r'd\.ct\s*=\s*"(\d+)"', html)
            if m:
                publish_time = _format_timestamp(m.group(1))

        # --- Fallback: URL params for mid/idx/sn/link ---
        msg_link = ""
        msg_mid = extra.get("mid") or ""
        msg_idx = extra.get("idx") or ""
        msg_sn = extra.get("sn") or ""

        if post_data.get("msg_link"):
            msg_link = post_data["msg_link"]
        if not msg_link:
            msg_link = url

        if msg_link and "mid" in msg_link and "__biz" in msg_link:
            if not msg_mid:
                msg_mid = _get_parameter_by_name("mid", msg_link) or ""
            if not msg_idx:
                msg_idx = _get_parameter_by_name("idx", msg_link) or ""
            if not msg_sn:
                msg_sn = _get_parameter_by_name("sn", msg_link) or ""

        # --- Picture-type override ---
        if picture_list:
            article_type = "image"
            img_markdown = f"{title}\n\n"
            for pic in picture_list:
                cdn = pic.get("cdn_url", "")
                if cdn:
                    img_markdown += f"![]({cdn})\n\n"
                    if cdn not in media_links:
                        media_links.append(cdn)
            content_markdown = img_markdown.strip()
            content_text = img_markdown.strip()

        # --- Video type content ---
        if article_type == "video":
            if not content_text and title:
                content_text = title
            vid_match = re.search(r"vid\s*:\s*'([^']+)'", html)
            if vid_match and msg_cover:
                video_md = f"\n\n![视频封面]({msg_cover})"
                content_text += video_md
                if not content_markdown:
                    content_markdown = content_text

        # --- Voice type ---
        if article_type == "voice":
            voice_match = re.search(r'voiceid["\'\s:]+([^"\'\s,;]+)', html)
            if voice_match:
                voice_url = f"https://res.wx.qq.com/voice/getvoice?mediaid={voice_match.group(1)}"
                if voice_url not in media_links:
                    media_links.append(voice_url)
            if not content_text:
                content_text = msg_desc or title
            if not content_markdown:
                content_markdown = content_text

        # --- Repost type ---
        if article_type == "repost":
            share_content = soup.select_one("#js_share_content")
            if share_content and not content_text:
                content_text = share_content.get_text(separator="\n", strip=True)
            if share_content and not content_markdown:
                share_html = str(share_content)
                try:
                    import html2text as h2t
                    processed = normalize_html_for_images(share_html)
                    cv = h2t.HTML2Text()
                    cv.ignore_links = False
                    cv.ignore_images = False
                    cv.body_width = 0
                    content_markdown = cv.handle(processed).strip()
                except ImportError:
                    content_markdown = content_text

        # --- Text type fallback ---
        if article_type == "text" and not content_text and title:
            content_text = title
        if article_type == "text" and not content_markdown and title:
            content_markdown = title

        # --- Build final description if still missing ---
        desc_source = content_markdown or content_text
        if not msg_desc and desc_source:
            plain = re.sub(r"<[^>]+>", "", desc_source)
            plain = re.sub(r"\s+", " ", plain).strip()
            msg_desc = plain[:140] + ("..." if len(plain) > 140 else "")

        # --- Ensure we have at least a title ---
        if not title:
            return _error(1001)

        data = {
            "title": title,
            "author": author,
            "publish_time": publish_time,
            "content_text": content_text,
            "content_markdown": content_markdown,
            "content_html": content_html,
            "raw_html": html,
            "media_links": media_links,
            "account_name": account_name,
            "account_alias": account_alias,
            "account_description": account_desc,
            "account_avatar": account_avatar,
            "account_biz": account_biz,
            "account_biz_number": account_biz_number,
            "msg_type": article_type,
            "msg_desc": msg_desc,
            "msg_cover": msg_cover,
            "msg_link": msg_link,
            "msg_sn": msg_sn,
            "msg_idx": msg_idx,
            "msg_mid": msg_mid,
        }

        # Clean empty strings to None for consistency
        for key in list(data.keys()):
            if data[key] == "":
                data[key] = None

        return {"done": True, "code": 0, "data": data}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _detect_type(self, html: str, soup) -> str:
        body = soup.body
        body_classes = body.get("class", []) if body else []
        body_class_str = " ".join(body_classes)

        if "video" in body_class_str:
            return "video"
        if soup.select_one("#js_content > #img_list"):
            return "image"
        if soup.select_one("#js_share_content"):
            return "repost"
        if soup.select_one(".page_share_audio") or soup.select_one("#voice_parent"):
            return "voice"
        if "share_media_text" in html:
            return "text"
        return "post"

    def _extract_script_vars(self, html: str) -> dict:
        """Extract standard variables from <script> tags."""
        fields = ["biz", "sn", "mid", "idx", "msg_title", "user_name", "nick_name", "hd_head_img"]
        extra: dict[str, str | None] = {f: None for f in fields}

        scripts = re.findall(r"<script[^>]*>([\s\S]*?)</script>", html)
        for script in scripts:
            for field in fields:
                if extra[field]:
                    continue
                val = _extract_script_var(script, field)
                if val:
                    extra[field] = val
        return extra

    def _extract_post_script_data(self, html: str) -> dict:
        """Extract msg_title / msg_desc / msg_link / ct / msg_cdn_url from scripts."""
        scripts = re.findall(r"<script[^>]*>([\s\S]*?)</script>", html)
        for script in scripts:
            if "var msg_link" not in script:
                continue
            data: dict[str, str] = {}
            for key in [
                "msg_title",
                "msg_desc",
                "msg_link",
                "msg_source_url",
                "msg_cdn_url",
                "ct",
                "user_name",
                "nickname",
                "ori_head_img_url",
            ]:
                val = _extract_script_var(script, key)
                if val is not None:
                    data[key] = val
            if data:
                # Unescape HTML entities
                for k, v in data.items():
                    data[k] = html_module.unescape(v)
                return data
        return {}

    def _extract_picture_page_info(self, html: str) -> list[dict]:
        """Try to extract picture_page_info_list from scripts."""
        scripts = re.findall(r"<script[^>]*>([\s\S]*?)</script>", html)
        for script in scripts:
            if "picture_page_info_list" not in script:
                continue
            if "mmbiz.qpic.cn" not in script:
                continue
            # Try to find JSON array after the variable name
            m = re.search(
                r'picture_page_info_list\s*[=:]\s*(\[.*?\])\s*[;,}]',
                script,
                re.DOTALL,
            )
            if m:
                try:
                    arr = json.loads(m.group(1))
                    if isinstance(arr, list):
                        return arr
                except json.JSONDecodeError:
                    pass
            # Fallback: line-by-line search for cdn_url
            results = []
            for line in script.splitlines():
                for key in ("cdn_url", "cover"):
                    m = re.search(rf'"{key}"\s*:\s*"(https://mmbiz\.qpic\.cn/[^"]+)"', line)
                    if m:
                        results.append({"cdn_url": m.group(1)})
            if results:
                return results
        return []
