#!/usr/bin/env python3
"""飞书多维表格集成脚本。

支持的操作:
    check_credential  - 检查飞书 OAuth 凭证是否已配置
    parse_url         - 解析飞书多维表格链接，提取 app_token
    list_tables       - 列出多维表格中的所有表
    list_fields       - 列出指定表中的所有字段
    ensure_table      - 确保表存在且字段兼容，不存在则自动创建
    write_record      - 写入一条记录（以 id 为幂等键，写入前自动检查表结构兼容性）

用法:
    python feishu_bitable.py --action check_credential
    python feishu_bitable.py --action parse_url --bitable_url "<飞书多维表格链接>"
    python feishu_bitable.py --action list_tables --bitable_url "<飞书多维表格链接>"
    python feishu_bitable.py --action list_fields --bitable_url "<链接>" --table_id <table_id>
    python feishu_bitable.py --action ensure_table --bitable_url "<链接>" --table_type prompt
    python feishu_bitable.py --action write_record --bitable_url "<链接>" --table_type prompt --record '<JSON>'
"""

import argparse
import json
import os
import sys
import urllib.request
import urllib.error

# 飞书 API 基础 URL
FEISHU_API = "https://open.feishu.cn/open-apis"

# 凭证存储路径
CREDENTIAL_FILE = os.path.join(
    os.environ.get("USERPROFILE", os.environ.get("HOME", "")),
    ".feishu_bitable_credential.json"
)

# 提示词库表字段定义
PROMPT_TABLE_FIELDS = [
    {"field_name": "id", "type": 1},           # 文本
    {"field_name": "parse_time", "type": 1},    # 文本
    {"field_name": "source_type", "type": 1},   # 文本
    {"field_name": "source_url", "type": 1},    # 文本
    {"field_name": "language", "type": 1},      # 文本
    {"field_name": "category", "type": 1},      # 文本
    {"field_name": "tags", "type": 1},          # 文本
    {"field_name": "remark", "type": 1},        # 文本
    {"field_name": "title", "type": 1},         # 文本
    {"field_name": "prompt", "type": 1},        # 文本（多行）
    {"field_name": "media_links", "type": 1},   # 文本（多行）
    {"field_name": "suitable_model", "type": 1}, # 文本
    {"field_name": "prompt_type", "type": 1},   # 文本
    {"field_name": "source_date", "type": 1},   # 文本
    {"field_name": "author", "type": 1},        # 文本
]

# 技能库表字段定义
SKILL_TABLE_FIELDS = [
    {"field_name": "id", "type": 1},
    {"field_name": "parse_time", "type": 1},
    {"field_name": "source_type", "type": 1},
    {"field_name": "source_url", "type": 1},
    {"field_name": "language", "type": 1},
    {"field_name": "category", "type": 1},
    {"field_name": "tags", "type": 1},
    {"field_name": "remark", "type": 1},
    {"field_name": "skill_name", "type": 1},
    {"field_name": "skill_desc", "type": 1},    # 文本（多行）
    {"field_name": "download_url", "type": 1},
    {"field_name": "github_url", "type": 1},
    {"field_name": "usage_method", "type": 1},  # 文本（多行）
    {"field_name": "dependencies", "type": 1},
    {"field_name": "is_free", "type": 1},
    {"field_name": "last_update", "type": 1},
]


def get_credential():
    """读取飞书 OAuth 凭证。"""
    if not os.path.exists(CREDENTIAL_FILE):
        return None
    try:
        with open(CREDENTIAL_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def get_access_token(credential):
    """使用 app_id + app_secret 获取 tenant_access_token。"""
    app_id = credential.get("app_id", "")
    app_secret = credential.get("app_secret", "")

    if not app_id or not app_secret:
        return None, "缺少 app_id 或 app_secret"

    url = f"{FEISHU_API}/auth/v3/tenant_access_token/internal"
    payload = json.dumps({
        "app_id": app_id,
        "app_secret": app_secret,
    }).encode("utf-8")

    req = urllib.request.Request(url, data=payload, method="POST")
    req.add_header("Content-Type", "application/json")

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return None, f"获取 access_token 失败: {e}"

    if data.get("code") != 0:
        return None, f"飞书认证失败: {data.get('msg', 'unknown')}"

    return data.get("tenant_access_token"), None


def feishu_request(method, path, token, body=None):
    """发送飞书 API 请求。"""
    url = f"{FEISHU_API}{path}"
    data = json.dumps(body).encode("utf-8") if body else None

    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Bearer {token}")

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8", errors="replace")
        return {"code": e.code, "msg": f"HTTP {e.code}: {error_body}"}
    except Exception as e:
        return {"code": -1, "msg": str(e)}


def parse_bitable_url(url):
    """从飞书多维表格链接中提取 app_token。

    支持格式:
        - https://xxx.feishu.cn/base/{app_token}
        - https://xxx.feishu.cn/wiki/{app_token} (wiki 页面内嵌多维表格)
    """
    import re
    # 优先匹配 /base/ 格式
    match = re.search(r"/base/([A-Za-z0-9]+)", url)
    if match:
        return match.group(1), None
    # 回退匹配 /wiki/ 格式（wiki 内嵌多维表格）
    match = re.search(r"/wiki/([A-Za-z0-9]+)", url)
    if match:
        return match.group(1), None
    return None, "无法解析飞书多维表格链接，请确认链接格式"


def check_credential():
    """检查飞书 OAuth 凭证状态。"""
    credential = get_credential()
    if not credential:
        return {
            "done": True,
            "configured": False,
            "msg": "未配置飞书 OAuth 凭证"
        }

    # 尝试获取 access_token 验证凭证有效性
    token, error = get_access_token(credential)
    if error:
        return {
            "done": True,
            "configured": False,
            "valid": False,
            "msg": f"凭证配置无效: {error}"
        }

    return {
        "done": True,
        "configured": True,
        "valid": True,
        "msg": "飞书 OAuth 凭证已配置且有效"
    }


def list_tables(app_token, token):
    """列出多维表格中的所有表。"""
    return feishu_request("GET", f"/bitable/v1/apps/{app_token}/tables", token)


def list_fields(app_token, token, table_id):
    """列出指定表中的所有字段。"""
    return feishu_request("GET", f"/bitable/v1/apps/{app_token}/tables/{table_id}/fields", token)


def check_field_compatibility(app_token, token, table_id, table_type):
    """检查目标表字段是否与标准结构兼容。

    返回: (compatible: bool, status: str, detail: str)
        compatible: 是否兼容
        status: "empty" | "compatible" | "incompatible"
        detail: 详细说明
    """
    standard_fields = PROMPT_TABLE_FIELDS if table_type == "prompt" else SKILL_TABLE_FIELDS
    standard_names = {f["field_name"] for f in standard_fields}

    fields_result = list_fields(app_token, token, table_id)
    if fields_result.get("code") != 0:
        return False, "incompatible", f"获取字段列表失败: {fields_result.get('msg')}"

    target_fields = fields_result.get("data", {}).get("items", [])

    # 如果目标表没有任何字段，视为空表（兼容，需创建字段）
    if not target_fields:
        return True, "empty", "目标表为空，可直接创建标准字段结构"

    target_names = {f.get("field_name") for f in target_fields}

    # 检查是否包含所有标准字段名（允许目标表有更多字段）
    missing = standard_names - target_names

    if not missing:
        return True, "compatible", "目标表字段结构与标准结构兼容"

    # 缺少标准字段，视为不兼容
    missing_list = ", ".join(sorted(missing))
    return False, "incompatible", f"目标表缺少以下必需字段: {missing_list}"


def ensure_table(app_token, token, table_type):
    """确保指定类型的表存在且字段兼容，不存在则自动创建。"""
    table_name = "提示词库" if table_type == "prompt" else "技能库"
    fields = PROMPT_TABLE_FIELDS if table_type == "prompt" else SKILL_TABLE_FIELDS

    # 1. 获取表列表
    list_result = list_tables(app_token, token)
    if list_result.get("code") != 0:
        return {"done": False, "msg": f"获取表列表失败: {list_result.get('msg')}"}

    tables = list_result.get("data", {}).get("items", [])

    # 2. 查找目标表
    target_table = None
    for table in tables:
        if table.get("name") == table_name:
            target_table = table
            break

    # 3. 如果表已存在，检查字段兼容性
    if target_table:
        table_id = target_table.get("table_id")
        compatible, status, detail = check_field_compatibility(app_token, token, table_id, table_type)

        if compatible:
            return {
                "done": True,
                "table_id": table_id,
                "table_name": table_name,
                "created": False,
                "compatible": True,
                "status": status,
                "msg": f"表 '{table_name}' 已存在，{detail}"
            }
        else:
            # 字段不兼容，返回错误提示用户处理
            return {
                "done": False,
                "table_id": table_id,
                "table_name": table_name,
                "compatible": False,
                "status": status,
                "msg": (
                    f"表 '{table_name}' 已存在但字段结构不兼容。{detail}。"
                    f"请在飞书中手动调整该表字段结构，或更换一个新的多维表格链接。"
                )
            }

    # 4. 表不存在，尝试创建
    body = {
        "table": {
            "name": table_name,
            "default_view_name": "默认视图",
        }
    }
    create_result = feishu_request("POST", f"/bitable/v1/apps/{app_token}/tables", token, body)

    if create_result.get("code") != 0:
        # 创建失败时，尝试使用现有第一个空表作为 fallback
        if tables:
            fallback_table = tables[0]
            fallback_id = fallback_table.get("table_id")
            compatible, status, detail = check_field_compatibility(app_token, token, fallback_id, table_type)

            if compatible:
                # 空表，可以创建字段
                if status == "empty":
                    for field_def in fields:
                        field_body = {"field": field_def}
                        feishu_request(
                            "POST",
                            f"/bitable/v1/apps/{app_token}/tables/{fallback_id}/fields",
                            token,
                            field_body
                        )
                    return {
                        "done": True,
                        "table_id": fallback_id,
                        "table_name": fallback_table.get("name"),
                        "created": False,
                        "compatible": True,
                        "status": "compatible",
                        "msg": f"创建表 '{table_name}' 失败，回退使用现有空表 '{fallback_table.get('name')}' 并已创建标准字段"
                    }
                else:
                    return {
                        "done": True,
                        "table_id": fallback_id,
                        "table_name": fallback_table.get("name"),
                        "created": False,
                        "compatible": True,
                        "status": status,
                        "msg": f"创建表 '{table_name}' 失败，回退使用现有兼容表 '{fallback_table.get('name')}'"
                    }
            else:
                return {
                    "done": False,
                    "compatible": False,
                    "status": status,
                    "msg": (
                        f"创建表 '{table_name}' 失败，且现有表 '{fallback_table.get('name')}' 字段不兼容。{detail}。"
                        f"请在飞书中手动调整表结构，或更换一个新的多维表格链接。"
                    )
                }

        return {
            "done": False,
            "msg": f"创建表失败: {create_result.get('msg', 'unknown')}"
        }

    table_id = create_result.get("data", {}).get("table_id")

    # 逐个添加字段
    for field_def in fields:
        field_body = {"field": field_def}
        feishu_request(
            "POST",
            f"/bitable/v1/apps/{app_token}/tables/{table_id}/fields",
            token,
            field_body
        )

    return {
        "done": True,
        "table_id": table_id,
        "table_name": table_name,
        "created": True,
        "compatible": True,
        "status": "compatible",
        "msg": f"已自动创建表 '{table_name}' 并设置标准字段结构"
    }


def write_record(app_token, token, table_type, record_data):
    """写入一条记录到飞书多维表格。

    以 id 字段为幂等键，已有记录则更新。
    写入前自动检查表结构兼容性，不兼容则拒绝写入。
    """
    table_name = "提示词库" if table_type == "prompt" else "技能库"

    # 1. 查找表 ID
    list_result = list_tables(app_token, token)
    if list_result.get("code") != 0:
        return {"done": False, "msg": f"获取表列表失败: {list_result.get('msg')}"}

    tables = list_result.get("data", {}).get("items", [])

    table_id = None
    actual_table_name = table_name
    for table in tables:
        if table.get("name") == table_name:
            table_id = table.get("table_id")
            break

    # 未找到指定表名时，尝试使用第一个现有表
    if not table_id:
        if tables:
            fallback_table = tables[0]
            table_id = fallback_table.get("table_id")
            actual_table_name = fallback_table.get("name")
        else:
            return {"done": False, "msg": f"未找到表 '{table_name}'，且没有可用表"}

    # 2. 检查字段兼容性
    compatible, status, detail = check_field_compatibility(app_token, token, table_id, table_type)
    if not compatible:
        return {
            "done": False,
            "compatible": False,
            "status": status,
            "msg": (
                f"表 '{actual_table_name}' 字段结构不兼容，拒绝写入。{detail}。"
                f"请在飞书中调整该表字段结构，或更换一个新的多维表格链接后再试。"
            )
        }

    # 3. 如果表为空，先创建标准字段
    if status == "empty":
        standard_fields = PROMPT_TABLE_FIELDS if table_type == "prompt" else SKILL_TABLE_FIELDS
        for field_def in standard_fields:
            field_body = {"field": field_def}
            feishu_request(
                "POST",
                f"/bitable/v1/apps/{app_token}/tables/{table_id}/fields",
                token,
                field_body
            )

    # 4. 检查记录是否已存在（通过搜索 id 字段）
    record_id = record_data.get("id", "")

    search_body = {
        "filter": {
            "conjunction": "and",
            "conditions": [{
                "field_name": "id",
                "operator": "is",
                "value": [record_id]
            }]
        },
        "page_size": 1
    }
    search_result = feishu_request(
        "POST",
        f"/bitable/v1/apps/{app_token}/tables/{table_id}/records/search",
        token,
        search_body
    )

    # 5. 将记录数据转为飞书格式
    fields = {}
    for key, value in record_data.items():
        if key == "id":
            continue  # id 已作为搜索条件
        fields[key] = value

    existing_record_id = None
    if search_result.get("code") == 0:
        items = search_result.get("data", {}).get("items", [])
        if items:
            existing_record_id = items[0].get("record_id")

    if existing_record_id:
        # 更新已有记录
        update_body = {"fields": fields}
        result = feishu_request(
            "PUT",
            f"/bitable/v1/apps/{app_token}/tables/{table_id}/records/{existing_record_id}",
            token,
            update_body
        )
        action = "更新"
    else:
        # 创建新记录
        create_body = {"fields": fields, "fields_id": {"id": record_id}}
        result = feishu_request(
            "POST",
            f"/bitable/v1/apps/{app_token}/tables/{table_id}/records",
            token,
            create_body
        )
        action = "新增"

    if result.get("code") != 0:
        return {"done": False, "msg": f"写入记录失败: {result.get('msg')}"}

    return {
        "done": True,
        "action": action,
        "record_id": record_id,
        "msg": f"记录 {action} 成功: {record_id}"
    }


def main():
    parser = argparse.ArgumentParser(description="飞书多维表格集成")
    parser.add_argument("--action", required=True,
                        choices=["check_credential", "parse_url", "list_tables",
                                 "list_fields", "ensure_table", "write_record"],
                        help="操作类型")
    parser.add_argument("--bitable_url", help="飞书多维表格链接")
    parser.add_argument("--table_type", choices=["prompt", "skill"],
                        help="表类型：prompt（提示词库）或 skill（技能库）")
    parser.add_argument("--table_id", help="表 ID（list_fields 操作时使用）")
    parser.add_argument("--record", help="记录 JSON 字符串（write_record 操作时使用）")
    args = parser.parse_args()

    if args.action == "check_credential":
        result = check_credential()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    # 以下操作需要凭证
    credential = get_credential()
    if not credential:
        result = {"done": False, "configured": False,
                  "msg": "未配置飞书 OAuth 凭证，请先配置"}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    token, error = get_access_token(credential)
    if error:
        result = {"done": False, "msg": f"获取 access_token 失败: {error}"}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if args.action == "parse_url":
        app_token, error = parse_bitable_url(args.bitable_url or "")
        if error:
            result = {"done": False, "msg": error}
        else:
            result = {"done": True, "app_token": app_token}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if not args.bitable_url:
        result = {"done": False, "msg": "请提供 --bitable_url 参数"}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    app_token, error = parse_bitable_url(args.bitable_url)
    if error:
        result = {"done": False, "msg": error}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if args.action == "list_tables":
        result = list_tables(app_token, token)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif args.action == "list_fields":
        if not args.table_id:
            result = {"done": False, "msg": "请提供 --table_id 参数"}
        else:
            result = list_fields(app_token, token, args.table_id)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif args.action == "ensure_table":
        if not args.table_type:
            result = {"done": False, "msg": "请提供 --table_type 参数 (prompt/skill)"}
        else:
            result = ensure_table(app_token, token, args.table_type)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif args.action == "write_record":
        if not args.table_type:
            result = {"done": False, "msg": "请提供 --table_type 参数 (prompt/skill)"}
        elif not args.record:
            result = {"done": False, "msg": "请提供 --record 参数（JSON 字符串）"}
        else:
            try:
                record_data = json.loads(args.record)
                result = write_record(app_token, token, args.table_type, record_data)
            except json.JSONDecodeError as e:
                result = {"done": False, "msg": f"记录 JSON 解析失败: {e}"}
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
