# 字段定义详细说明

## prompt 类型字段

| 字段 | 必填 | 类型 | 说明 |
|------|------|------|------|
| id | 是 | string | 唯一标识，格式 `prompt_{YYYYMMDD}_{序号}`。序号从1递增，同一次解析的所有记录共享日期部分。示例：`prompt_20260426_1` |
| parse_time | 是 | string | 解析完成时间，格式 `YYYY-MM-DD HH:mm:ss` |
| source_type | 是 | string | 来源类型：`link`（在线链接）或 `file`（本地文件） |
| source_url | 是 | string | 原始 URL 或文件名（含扩展名） |
| language | 推荐 | string | 语言代码：`zh-CN`、`en`、`ja` 等。根据提示词正文语言判断 |
| category | 是 | string | 大分类，必须从预设分类中选择 |
| tags | 是 | string | 合并两个维度后去重归一的标签，2-6个，逗号分隔 |
| remark | 否 | string | 解析备注或异常信息。必填字段缺失时在此标注 |
| title | 是 | string | 该条提示词的标题（非文章标题），简洁概括提示词用途 |
| prompt | 是 | string | 抓取到的原始提示词内容，原文是什么就填什么，不做模板/实例之间的转换 |
| media_links | 是(无则空) | string | 该条提示词关联的图片/视频链接，每行一个 |
| suitable_model | 推荐 | string | 适用模型/平台，如 `GPT-4`、`Claude`、`Midjourney` 等 |
| prompt_type | 推荐 | string | 提示词类型，如 `角色扮演+风格约束`、`指令式`、`工作流` 等 |
| source_date | 推荐 | string | 原始内容发布日期，格式 `YYYY-MM-DD` |
| author | 推荐 | string | 原作者或来源机构 |

---

## skill 类型字段

| 字段 | 必填 | 类型 | 说明 |
|------|------|------|------|
| id | 是 | string | 唯一标识，格式 `skill_{YYYYMMDD}_{序号}` |
| parse_time | 是 | string | 解析完成时间，格式 `YYYY-MM-DD HH:mm:ss` |
| source_type | 是 | string | `link` 或 `file` |
| source_url | 是 | string | 原始 URL 或文件名 |
| language | 推荐 | string | 语言代码 |
| category | 是 | string | 大分类 |
| tags | 是 | string | 合并两个维度后去重归一，2-6个，逗号分隔 |
| remark | 否 | string | 解析备注 |
| skill_name | 是 | string | 技能名称，取原文中的正式名称 |
| skill_desc | 是 | string | 功能描述、使用场景，综合原文中的介绍 |
| download_url | 是(无则空) | string | 直接下载/安装/访问链接 |
| github_url | 是(无则空) | string | GitHub 仓库地址，从原文中提取（不主动搜索） |
| usage_method | 推荐 | string | 如何使用 |
| dependencies | 推荐 | string | 运行环境要求 |
| is_free | 推荐 | string | `免费`/`付费`/`开源(MIT)` 等资费信息 |
| last_update | 推荐 | string | 最后更新日期，`YYYY-MM-DD` |

### github_url 处理规则

根据需求文档 2.8 节：
- 若原文中包含 GitHub 链接 → 提取填入
- 若原文中不包含 GitHub 链接 → 留空，**不主动搜索**
