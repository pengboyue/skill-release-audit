# skill-release-audit

AgentScope / QwenPaw Skill 发布前检查器。离线、只读、纯 Python 标准库，不执行被检查的脚本。

- AgentScope Skill 页面：https://platform.agentscope.io/skills/01a21aa6-bfe7-79cd-b27e-a1092d71783b
- 中文使用教程：https://platform.agentscope.io/community/articles/db3bb44e4aac89f8a7c88edb667d9813

## 解决的问题

发布 Skill 时，最容易被退回或造成风险的情况包括：

- 根目录没有 `SKILL.md`，或 `name` / `description` 缺失。
- `name` 与目录名不一致。
- 包内混入 `.env`、私钥、API Key。
- zip 包含路径穿越、绝对路径、符号链接或大小写重名。
- 脚本包含未说明的 shell、动态执行、删除或网络访问。
- 缺少 README、CHANGELOG、LICENSE 或测试。

## 快速开始

要求 Python 3.11+，无需安装依赖。

```bash
python3 scripts/audit_skill.py /path/to/my-skill
python3 scripts/audit_skill.py /path/to/my-skill.zip --json
```

示例输出：

```text
Skill release audit: my-skill
Status: WARNING (0 errors, 2 warnings, 0 infos)

[WARNING] DOC001 README.md: 缺少 README.md
[WARNING] DOC002 CHANGELOG.md: 缺少 CHANGELOG.md

Result: warnings found; review before publishing.
```

## 参数

```text
target                 Skill 目录或 .zip
--json                 输出 JSON
--strict               警告也返回退出码 2
--max-file-mb FLOAT    单文件大小上限，默认 10
--max-total-mb FLOAT   总大小上限，默认 50
--version              显示版本
```

退出码：

| 代码 | 含义 |
|---:|---|
| 0 | 无错误、无警告 |
| 1 | 有警告 |
| 2 | 有错误；或 `--strict` 下有警告 |
| 3 | 路径不存在、zip 损坏或输入类型不支持 |

## JSON 报告

```json
{
  "schema_version": "1.0",
  "target": "my-skill",
  "target_type": "directory",
  "status": "warning",
  "summary": {"errors": 0, "warnings": 1, "infos": 0},
  "findings": [
    {
      "code": "DOC001",
      "severity": "warning",
      "path": "README.md",
      "message": "缺少 README.md"
    }
  ]
}
```

findings 按严重级别、规则编号、路径稳定排序，方便 CI 和脚本消费。

## 检查范围

- 元数据：`SKILL.md`、frontmatter、名称格式、描述长度（20–1024 字符）、平台字段提示。
- 文档：README、CHANGELOG、LICENSE、测试目录。
- 版本一致性：`VERSION` 必须为语义化版本，且当前版本必须出现在 `CHANGELOG.md` 中。
- 敏感信息：`.env`、私钥头、常见 Token、凭据赋值、密钥文件扩展名。
- 代码风险：`eval`、`exec`、`compile`、shell、子进程、删除、网络模块、敏感目录引用。
- 目录安全：符号链接、大文件、总大小。
- zip 安全：`..`、绝对路径、符号链接、大小写重名、异常压缩比。

完整规则说明见 [CHANGELOG.md](CHANGELOG.md) 和项目设计文档。

## 安全边界

这个工具是发布质量检查器，不是杀毒软件：

- 不执行目标包中的任何代码。
- 不跟随符号链接。
- 不把 zip 解压到磁盘。
- 不访问网络。
- 最多读取每个文本文件的前 512 KiB 做敏感信息扫描。
- 只报告命中的路径和规则，不输出命中的密钥值。

发布前仍应由人阅读变更、运行测试，并确认脚本行为。

## 开发与测试

```bash
python -m unittest discover -s tests -v
python scripts/audit_skill.py . --strict
```

GitHub Actions 在 Python 3.11 和 3.12 上执行同样检查。

## 打包为 Skill 上传包

上传包只包含运行所需文件：

```text
SKILL.md
README.md
CHANGELOG.md
VERSION
LICENSE
scripts/audit_skill.py
tests/
```

不要包含 `.git/`、`docs/`、`__pycache__/`、`.pytest_cache/`、`dist/`。打包后先运行：

```bash
python3 scripts/audit_skill.py dist/skill-release-audit-v1.0.0.zip --strict
```

确认无错误和警告后再上传。

## 许可证

MIT，见 [LICENSE](LICENSE)。
