# 上传前先跑一遍：Skill 发布检查器 skill-release-audit

发布一个 AgentScope / QwenPaw Skill，最耗时间的往往不是写功能，而是上传后才发现：`SKILL.md` 没放根目录、`name` 和目录名不一致、压缩包里混进了 `.env`，或者 zip 解压后出现路径穿越。

`skill-release-audit` 是一个离线、只读的发布前检查器。它不执行 Skill 里的代码，不上传文件，也不访问网络；它只读取目录或 zip，给出错误、警告和修复提示。

## 快速开始

要求 Python 3.11+，没有第三方依赖。

```bash
python3 scripts/audit_skill.py /path/to/my-skill
python3 scripts/audit_skill.py /path/to/my-skill.zip --json
```

检查通过：

```text
Skill release audit: my-skill
Status: PASS (0 errors, 0 warnings, 0 infos)

No issues found.

Result: ready to package and publish.
```

需要处理时：

```text
Skill release audit: my-skill
Status: FAIL (1 errors, 2 warnings, 0 infos)

[ERROR] SEC001 .env: 包内包含 .env 文件
[WARNING] DOC001 README.md: 缺少 README.md
[WARNING] CODE002 scripts/run.py: 代码调用 shell/子进程 os.system

Result: fix errors before publishing.
```

退出码适合直接接进 CI：

| 退出码 | 含义 |
|---:|---|
| 0 | 无错误、无警告 |
| 1 | 有警告 |
| 2 | 有错误；或使用 `--strict` 时存在警告 |
| 3 | 路径不存在、zip 损坏或输入类型不支持 |

## 它会检查什么

**结构**

- 根目录是否有 `SKILL.md`
- frontmatter 是否有 `name`、`description`
- 名称是否符合小写字母、数字、连字符规则
- 名称是否和目录或 zip 名称一致
- 是否提供 `VERSION`、`status`、`layer`、`schema_version`

**文档**

- `README.md`
- `CHANGELOG.md`
- `LICENSE`
- 测试目录

**敏感信息**

- `.env` 文件
- 私钥头
- GitHub Token、AWS Access Key、模型 API Key
- 明文凭据赋值
- `.pem`、`.key` 等密钥文件

**代码风险**

- `eval`、`exec`、`compile`
- `os.system` 和 `subprocess`
- 删除操作
- 网络模块导入
- 引用用户敏感目录

代码检查基于 Python AST，只产生警告，方便作者解释真实用途，不会因为正常使用网络就把包判死。

**目录和 zip 安全**

- `../` 路径穿越
- 绝对路径
- 符号链接
- 大小写重名
- 异常压缩比
- 单文件和总大小

## 用真实包验证

我拿市场里已有的 `creator-quota-doctor` 包做过一次只读检查。报告没有安全错误，但提示了缺少 `CHANGELOG.md`、`LICENSE` 和测试等发布质量问题：

```text
Status: WARNING (0 errors, 4 warnings, 0 infos)

[WARNING] CODE004 scripts/doctor.py: 代码导入网络模块 urllib.error
[WARNING] DOC002 CHANGELOG.md: 缺少 CHANGELOG.md
[WARNING] DOC003 tests/: 缺少 Python 测试
[WARNING] LIC001 LICENSE: 缺少 LICENSE 或 LICENSE.md
```

这正好说明工具定位：它不是替作者判断代码好坏，而是把上传前值得看一眼的风险集中列出来。

## 上传包的结构

AgentScope Skill 包把 `SKILL.md` 直接放在 zip 根目录，不要多套一层文件夹：

```text
SKILL.md
README.md
CHANGELOG.md
VERSION
LICENSE
scripts/audit_skill.py
tests/
```

排除 `.git/`、`docs/`、`__pycache__/` 和本地构建目录。打包后不要只相信“压缩成功”，再检查一次 zip：

```bash
python3 scripts/audit_skill.py dist/my-skill.zip --strict
```

## 接入 CI

GitHub Actions 可以这样做：

```yaml
- name: Test
  run: python -m unittest discover -s tests -v
- name: Audit Skill package
  run: python scripts/audit_skill.py . --strict
```

只有全部通过，才创建 tag 和 Release。这样版本号、变更记录和实际发布内容不会脱节。

## 它不是杀毒软件

这个边界必须说清楚：

- 只读取每个文本文件的前 512 KiB。
- 不执行目标脚本，因此动态生成或运行时才出现的恶意行为可能漏检。
- 不跟随符号链接，也不把 zip 解压到磁盘。
- 命中规则是启发式信号，不等于完整安全审计。

发布前仍要阅读 diff、运行测试，并人工确认脚本会接触哪些文件和网络服务。

## 下一步

如果你正在准备第一个 Skill，建议顺序是：

1. 先让目录检查通过。
2. 打包 zip，再让 zip 检查通过。
3. 在 GitHub 建立公开仓库并附上发布说明。
4. 到平台发布 Skill，关联仓库。
5. 用一次真实更新验证“版本说明 + CHANGELOG + 测试”的流程。

工具的价值不在第一次跑出 PASS，而在每次更新时都能用同一条命令确认发布包没有退步。
