# Web Article Download（网页归档器）

将微信公众号、GitHub、通用网页、直接文件等在线链接下载到本地，以文章标题作为目录名归档，支持 `.md` + `.html` 双格式。可选上传到飞书云文档。

## 功能特性

- **多平台支持**：微信公众号、GitHub（仓库/Raw/Blob/Release/Gist 等）、飞书文档、通用网页、直接文件（PDF/DOCX 等）
- **双格式输出**：同时生成 `.md` 和 `.html` 文件
- **智能路由**：基于责任链模式自动识别 URL 并分派到对应的下载器
- **标题归档**：自动以文章/项目标题创建子目录存放文件
- **飞书集成**：可选将下载内容上传到飞书云文档
- **跨平台**：支持 Windows、macOS、Linux

## 项目结构

```
web-article-download/
├── scripts/
│   ├── download/              # 核心下载模块
│   │   ├── __main__.py        # CLI 入口（python -m download）
│   │   ├── base.py            # BaseDownloader 抽象基类
│   │   ├── dispatcher.py      # URL 路由调度器
│   │   ├── wechat_downloader.py   # 微信公众号下载器
│   │   ├── github_downloader.py   # GitHub 下载器
│   │   ├── webpage_downloader.py  # 通用网页下载器
│   │   ├── file_downloader.py     # 直接文件下载器
│   │   ├── feishu_downloader.py   # 飞书文档下载器
│   │   ├── scrapling_fetch.py     # Scrapling 抓取引擎
│   │   ├── scrapling_helper.py    # Scrapling 辅助工具
│   │   ├── result_schema.py       # 下载结果标准化
│   │   └── utils.py               # 通用工具函数
│   ├── delivery/              # 交付模块
│   │   ├── render.py          # 本地结果格式化输出
│   │   ├── feishu_doc.py      # 飞书云文档上传
│   │   └── feishu_bitable.py  # 飞书多维表格操作
│   ├── extract/               # 内容提取模块
│   │   └── content.py         # 正文提取
│   ├── env/                   # 环境管理
│   │   ├── check.py           # Python 环境检测
│   │   └── run.py             # 运行环境 wrapper
│   ├── download_url.py        # 下载主入口 wrapper
│   └── install_deps.py        # 依赖安装脚本
├── references/                # 参考文档
├── templates/                 # 输出模板
├── evals/                     # 评测用例
└── SKILL.md                   # 技能定义文件
```

## 环境要求

- Python 3.10+
- 推荐使用 `uv` 管理 Python 环境（可选）

## 安装

### 1. 环境检测

```bash
python scripts/env/run.py
```

确认输出 `python_ok=true`，若 Python 版本低于 3.10 需先安装 Python 3.10+。

### 2. 安装依赖

```bash
# 基础依赖（必须）
python scripts/install_deps.py --group base

# Scrapling 增强抓取（推荐，用于通用网页）
python scripts/install_deps.py --group scrapling

# 飞书上传功能依赖
python scripts/install_deps.py --group feishu

# 安装全部依赖
python scripts/install_deps.py --group all
```

## 使用方法

### 基本下载

```bash
python scripts/download_url.py --url "<URL>"
```

### 指定输出目录

```bash
python scripts/download_url.py --url "<URL>" --output_dir "<目标目录>"
```

### 指定抓取模式

```bash
python scripts/download_url.py --url "<URL>" --mode scrapling   # 强制使用 Scrapling
python scripts/download_url.py --url "<URL>" --mode basic       # 跳过 Scrapling
```

默认下载目录为 `web-article-download-downloads/`，也可通过环境变量 `WEB_ARCHIVER_PROJECT_ROOT` 自定义。

## 下载器路由

内部通过 `URLDispatcher` 责任链自动路由，优先级如下：

| 优先级 | 平台 | 下载器 | 说明 |
|--------|------|--------|------|
| 1 | 微信公众号 | `WechatDownloader` | requests + BeautifulSoup + html2text → `.md` + `.html` |
| 2 | GitHub | `GitHubDownloader` | 自动识别 Raw/Blob/Release/Gist/仓库主页等子类型 |
| 3 | 飞书文档 | `FeishuDownloader` | 飞书云文档链接下载 |
| 4 | 直接文件 | `FileDownloader` | `.pdf` / `.docx` 等直接下载原始文件 |
| 5 | 通用网页 | `WebpageDownloader` | Scrapling + html2text → `.md`，降级 BeautifulSoup |

### GitHub 子类型支持

| 子类型 | URL 模式 | 下载方式 |
|--------|----------|----------|
| Raw 文件 | `raw.githubusercontent.com/...` | 直接下载原始文件 |
| Blob 页面 | `github.com/.../blob/...` | 转换为 raw URL 下载 |
| Release 资产 | `github.com/.../releases/download/...` | 直接下载 |
| 仓库主页 | `github.com/{owner}/{repo}` | Scrapling 抓取 README → 降级 raw README.md |
| 仓库子目录 | `github.com/.../tree/...` | 抓取目录下 README.md |
| Gist | `gist.github.com/...` | Scrapling → 降级 GitHub API |
| GitHub Pages | `{user}.github.io/...` | 按通用网页处理 |

## 飞书上传

```bash
python scripts/delivery/feishu_doc.py <标题> <源URL> <Markdown文件> [doc_id] [user_open_id]
```

- `doc_id`（可选）：传入时覆盖更新已有文档，不传则新建
- `user_open_id`（可选）：传入后自动授予用户编辑权限

## 输出格式

每次下载成功后会自动生成 `manifest.json`，包含完整的下载元信息：

```json
{
  "schema": "web-article-download.result.v1",
  "created_at": "2026-06-20T00:00:00+00:00",
  "source": { "url": "...", "host": "..." },
  "download": { "downloader": "WechatDownloader", "title": "...", "files": {...} },
  "status": { "done": true, "code": 0 }
}
```

## 依赖说明

| 依赖组 | 包含库 | 用途 |
|--------|--------|------|
| base | PyMuPDF, python-docx, beautifulsoup4, lxml, requests, html2text | 基础下载与解析 |
| scrapling | scrapling[fetchers], html2text | 通用网页增强抓取 |
| feishu | requests | 飞书云文档上传 |

## 许可证

本项目作为 Agent Skill 使用，请遵循相关使用规范。
