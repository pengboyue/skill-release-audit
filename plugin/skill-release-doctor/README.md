# Skill Release Doctor

QwenPaw 工具插件：在发布 Skill 前，对本地目录或 zip 做一次离线、只读的发布检查。

## 工具

`audit_skill_package(target: str, as_json: bool = False)`

- `target`：Skill 目录或 `.zip` 的本地路径。
- `as_json`：返回稳定 JSON 报告，便于流水线判断。
- 返回：`PASS`、`WARNING` 或 `FAIL`，附具体文件路径和错误/警告列表。
- 目标不存在、zip 损坏或输入类型错误时，工具返回 Error。

## 检查范围

- `SKILL.md`、frontmatter、名称、描述长度、平台元数据
- README、CHANGELOG、VERSION、LICENSE、测试
- `VERSION` 语义化格式与当前版本是否记录在 CHANGELOG
- `.env`、私钥、Token、明文凭据
- Python AST 中的动态执行、shell、删除、网络导入、敏感目录
- 符号链接、路径穿越、绝对路径、zip 重名、压缩比、大小

## 安全边界

- 不执行目标代码。
- 不访问网络。
- 不跟随符号链接。
- 不解压 zip 到磁盘。
- 不输出命中的密钥值。

这是发布质量检查器，不是杀毒软件。规则命中是启发式信号，发布前仍需人工审查。

## 构建

```bash
python scripts/build_plugin.py
```

构建脚本会把 `scripts/audit_skill.py` 复制为插件包内的 `audit_core.py`。
