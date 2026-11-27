# skill-release-audit 设计

## 1. 背景

AgentScope Platform 的 Skill 发布前缺少一个本地、可重复执行的发布检查工具。常见失败包括：

- 根目录没有 `SKILL.md`，或 frontmatter 缺少 `name` / `description`。
- `name` 与目录名不一致，导致上传后识别异常。
- 包内包含 `.env`、私钥、API Key 等敏感内容。
- zip 中存在路径穿越、绝对路径、符号链接、重名或大小写冲突。
- Skill 脚本包含危险删除、动态执行或未说明的网络访问。
- 缺少 README、CHANGELOG、LICENSE、测试或版本说明。

本项目发布一个纯 Python、离线、只读的 Skill：`skill-release-audit`。

## 2. 目标与非目标

### 目标

1. 支持检查一个 Skill 目录或 `.zip` 包。
2. 输出人类可读报告和稳定 JSON。
3. 用退出码区分通过、警告、失败。
4. 默认不执行目标包中的任何代码，不访问网络，不修改目标。
5. 自带测试、README、CHANGELOG、MIT LICENSE 和 GitHub Actions。
6. 可打包上传到 AgentScope Skill 市场，并关联公开 GitHub 仓库。

### 非目标

- 不是杀毒软件，不承诺发现全部恶意代码。
- 不自动上传、发布或更新 Skill。
- 不解析复杂 YAML；仅解析 frontmatter 顶层 `key: value`。
- 不提供 GUI。
- 不执行被检查的脚本或安装其依赖。

## 3. 使用方式

```bash
python3 scripts/audit_skill.py path/to/my-skill
python3 scripts/audit_skill.py path/to/my-skill --json
python3 scripts/audit_skill.py path/to/my-skill.zip --max-file-mb 20
```

参数：

| 参数 | 默认值 | 说明 |
|---|---:|---|
| `target` | 必填 | Skill 目录或 zip 文件 |
| `--json` | 关闭 | 输出 JSON，不输出人类可读文本 |
| `--max-file-mb` | 10 | 单文件大小上限 |
| `--max-total-mb` | 50 | 解压后总大小上限 |
| `--strict` | 关闭 | 警告也返回失败退出码 |

退出码：

| 退出码 | 含义 |
|---:|---|
| 0 | 无错误、无警告 |
| 1 | 有警告，无错误 |
| 2 | 有错误 |
| 3 | 输入参数或读取失败 |

`--strict` 下，有警告时返回 2。

## 4. 检查项

严重级别为 `error`、`warning`、`info`。

### 4.1 结构与元数据

| 代码 | 级别 | 条件 |
|---|---|---|
| STRUCT001 | error | 根目录缺少 `SKILL.md` |
| STRUCT002 | error | `SKILL.md` 缺少 frontmatter |
| STRUCT003 | warning | frontmatter 为空 |
| META001 | error | 缺少 `name` |
| META002 | error | 缺少 `description` |
| META003 | warning | `name` 与目标目录名不一致 |
| META004 | error | `name` 不符合 `^[a-z0-9][a-z0-9-]{1,63}$` |
| META005 | warning | 描述短于 20 个字符 |
| META006 | info | 缺少 `status`、`layer` 或 `schema_version`（平台元数据，按提示处理） |
| META007 | warning | 描述超过 1024 个字符 |

zip 输入的目录名取 zip 文件名去掉 `.zip`。

### 4.2 文档与工程完整性

| 代码 | 级别 | 条件 |
|---|---|---|
| DOC001 | warning | 缺少 `README.md` |
| DOC002 | warning | 缺少 `CHANGELOG.md` |
| DOC003 | warning | 缺少 `tests/` 或测试文件 |
| DOC004 | warning | 缺少平台使用的 `VERSION` 文件 |
| DOC005 | warning | `VERSION` 不符合语义化版本格式 |
| DOC006 | warning | `CHANGELOG.md` 未记录 `VERSION` 中的当前版本 |
| LIC001 | warning | 缺少 `LICENSE` 或 `LICENSE.md` |

### 4.3 敏感内容

仅扫描文本文件，不扫描二进制。按 512 KiB 分块读取，避免大文件占满内存。

| 代码 | 级别 | 条件 |
|---|---|---|
| SEC001 | error | 文件名为 `.env` 或以 `.env.` 开头 |
| SEC002 | error | 私钥头：`-----BEGIN ... PRIVATE KEY-----` |
| SEC003 | error | GitHub Token、AWS Access Key、AgentScope/OpenAI 风格 `sk-` 密钥 |
| SEC004 | error | 常见凭据赋值且值长度至少 8 |
| SEC005 | warning | `.pem`、`.key`、`.p12`、`.pfx` 文件 |

### 4.4 代码风险

扫描 `.py` 文件的 AST，解析失败给 warning。以下行为仅警告，不自动判定为恶意：

| 代码 | 级别 | 条件 |
|---|---|---|
| CODE001 | warning | `eval`、`exec`、`compile` |
| CODE002 | warning | `os.system`、`subprocess` 调用 |
| CODE003 | warning | `os.remove`、`os.unlink`、`os.rmdir`、`shutil.rmtree` |
| CODE004 | warning | 导入 `requests`、`httpx`、`socket`、`urllib.request` |
| CODE005 | warning | 读取 `~/.ssh`、`.aws`、`.config` 等敏感路径 |

### 4.5 文件与 zip 安全

| 代码 | 级别 | 条件 |
|---|---|---|
| FILE001 | warning | 单个文件超过 `--max-file-mb` |
| FILE002 | warning | 总大小超过 `--max-total-mb` |
| FILE003 | warning | 目录中出现符号链接；不跟随该链接 |
| ZIP001 | error | zip 条目包含 `..` 路径段 |
| ZIP002 | error | zip 条目为绝对路径或带盘符 |
| ZIP003 | error | zip 条目为符号链接 |
| ZIP004 | warning | 规范化后重名，或仅大小写不同 |
| ZIP005 | warning | 压缩比大于 100 且解压后大于 10 MiB |

目录输入遇到符号链接记 `FILE003` warning，且不跟随链接。

## 5. 报告格式

JSON 顶层：

```json
{
  "schema_version": "1.0",
  "target": "my-skill",
  "target_type": "directory",
  "status": "warning",
  "summary": {
    "errors": 0,
    "warnings": 2,
    "infos": 1
  },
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

`status` 取值：`pass`、`warning`、`fail`。findings 按 `severity`、`code`、`path`、`message` 稳定排序。

人类可读输出：

```text
Skill release audit: my-skill
Status: WARNING (0 errors, 2 warnings, 1 info)

[WARNING] DOC001 README.md: 缺少 README.md
[WARNING] DOC002 CHANGELOG.md: 缺少 CHANGELOG.md
[INFO] META006 SKILL.md: 建议补充平台元数据 status/layer/schema_version

Result: warnings found; review before publishing.
```

## 6. 架构

```text
scripts/audit_skill.py
├── Finding / AuditReport     数据模型与稳定序列化
├── parse_frontmatter()       最小 YAML 顶层键值解析
├── collect_sources()         生成统一的 SourceEntry 列表
│   ├── DirectorySource       目录遍历、符号链接检测
│   └── ZipSource             zip 元数据检查、路径穿越检测
├── run_checks()              逐项检查
└── main()                    CLI 参数、输出、退出码
```

`SourceEntry` 包含 `path`、`size`、`is_text`、`read_text()`。所有检查只依赖该抽象，目录与 zip 共用逻辑。

首版保持单个可执行脚本，约 700 行。这样 Skill 上传包只有明确的 CLI 入口，不受多模块导入路径影响；如果后续规则继续增长到难以导航，再按 report、sources、checks 拆分。测试按行为分组，不依赖文件划分。

## 7. 安全边界

- 不执行目标中的 Python、shell、可执行文件。
- 不跟随符号链接。
- zip 只读取中央目录和满足条件的小型文本条目，不解压到磁盘。
- 不发起网络请求。
- 不写目标目录。
- 不打印命中的完整密钥，只打印文件路径与规则名。
- 对二进制文件只检查大小和扩展名。

## 8. Skill 元数据与发布

`SKILL.md` frontmatter：

```yaml
---
name: skill-release-audit
description: Audit an AgentScope/QwenPaw Skill directory or zip before publishing. Use when the user asks for Skill 发布前检查、打包检查、上传失败排查、敏感信息扫描、危险代码检查 or a release-readiness report.
status: active
layer: 1
schema_version: 3.0
---
```

平台分类：`engineering development`。标签：`skill`、`release`、`security`、`zip`、`audit`。

发布包不包含：

- `docs/`（设计与计划文档留在 GitHub，不进入 Skill 包）
- `.git/`
- `__pycache__/`
- `.pytest_cache/`
- 本地测试临时目录

## 9. 测试矩阵

| 测试 | 预期 |
|---|---|
| 合法 Skill 目录 | pass，前端信息完整 |
| 缺少 `SKILL.md` | error STRUCT001 |
| frontmatter 缺 name/description | error META001/META002 |
| name 与目录不一致 | warning META003 |
| 缺少 README/CHANGELOG/LICENSE | warnings |
| `.env` 与私钥 | errors |
| 通用凭据赋值 | error SEC004 |
| 危险 Python AST 调用 | warnings |
| 正常 Python 脚本 | 不误报 |
| 路径穿越 zip | error ZIP001 |
| 绝对路径 zip | error ZIP002 |
| 符号链接 zip | error ZIP003 |
| 大小写重名 zip | warning ZIP004 |
| 大文件 | warning FILE001 |
| JSON 输出 | 可解析、字段稳定、排序稳定 |
| 不存在的路径 | 退出码 3 |
| `--strict` + warning | 退出码 2 |

所有危险测试数据在临时目录运行时生成，不提交真实或形似真实的密钥。

## 10. 验收标准

1. `python -m unittest discover -s tests -v` 全部通过。
2. 对自身目录运行 audit，结果至少为 pass；若仅有可解释 info，也允许。
3. 生成的上传 zip 不含 `.git`、`docs`、`__pycache__`。
4. README 给出安装、使用、输出示例、限制和发布流程。
5. GitHub Actions 在 Python 3.11 和 3.12 上通过测试。
6. 公开 GitHub 仓库包含 MIT LICENSE、v1.0.0 Release。
7. AgentScope Skill 页面可安装，至少发布一篇中文使用教程。

## 11. 假设

- 平台不强制 Skill 内部文件必须有特定 `status`/`layer`/`schema_version`；因此这三项只提示，不阻断。
- 发布 zip 的大小限制以平台上传表单当时的提示为准；本地 10 MiB 单文件、50 MiB 总大小是保守默认值。
- Skill 市场分类使用 `engineering development`，标签按实际表单可用项调整。
- 公开仓库和平台发布使用用户当前登录账号；若账号未登录，工作停在该步骤，不替代用户完成身份验证。
- MIT LICENSE 使用 “Copyright (c) 2026 skill-release-audit contributors”，不写入个人住址或手机号。
