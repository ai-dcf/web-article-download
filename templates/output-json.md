# 输出 JSON 模板

## prompt 类型记录

```json
{
  "id": "prompt_20260426_1",
  "parse_time": "2026-04-26 14:30:00",
  "source_type": "link",
  "source_url": "https://juejin.cn/post/xxx",
  "language": "zh-CN",
  "category": "AI绘画",
  "tags": "midjourney, 电商, 主图设计, gpt-image-2, 工作流",
  "remark": "",
  "title": "Midjourney电商主图生成提示词",
  "prompt": "你是一个专业的电商视觉设计师，擅长为数码产品设计极简风格的主图。\n\n请根据以下信息生成主图提示词：\n- 产品：iPhone 16 Pro\n- 品类：数码产品\n- 风格：极简\n- 场景：白色大理石台面\n\n要求：\n1. 突出产品核心卖点\n2. 背景与产品协调\n3. 光线自然真实\n\n![效果图](https://example.com/result.jpg)",
  "media_links": "https://example.com/result.jpg",
  "suitable_model": "Midjourney V6",
  "prompt_type": "角色扮演+风格约束",
  "source_date": "2026-04-20",
  "author": "设计师小王"
}
```

## skill 类型记录

```json
{
  "id": "skill_20260426_1",
  "parse_time": "2026-04-26 14:30:00",
  "source_type": "file",
  "source_url": "AI工具合集.docx",
  "language": "zh-CN",
  "category": "办公自动化",
  "tags": "excel, 批处理, 自动化, 办公",
  "remark": "",
  "skill_name": "Excel批处理助手",
  "skill_desc": "一款Excel批处理工具，支持批量合并、拆分、格式转换和数据清洗，适用于财务报表汇总、数据整理等场景。",
  "download_url": "https://example.com/download",
  "github_url": "https://github.com/example/excel-batch",
  "usage_method": "下载安装后，拖入Excel文件或文件夹，选择处理模式即可",
  "dependencies": "Windows 10+, .NET 6",
  "is_free": "开源(MIT)",
  "last_update": "2026-03-15"
}
```

## 完整输出文件格式

```json
[
  {
    "id": "prompt_20260426_1",
    "...": "..."
  },
  {
    "id": "skill_20260426_2",
    "...": "..."
  }
]
```

文件名格式：`{source}_{YYYYMMDD}.json`

- 链接来源：`source` 取域名（如 `juejin`、`mp_weixin`）
- 文件来源：`source` 取文件名（不含扩展名和特殊字符）
