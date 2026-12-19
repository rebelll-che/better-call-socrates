# Better Call Socrates 仓库维护规则

本文件管理本仓库的开发、思想 Wiki 词条编译、质量校验与发布；日常使用本 Skill 与用户对话时，按 `better-call-socrates/SKILL.md` 执行。

## 1. 目录职责

| 路径 | 职责 | 是否入 Git |
| --- | --- | --- |
| `better-call-socrates/` | 正式可安装的 Skill 目录（含 `SKILL.md`、`references/expression-guide.md` 与 `references/wiki/`） | 是 |
| `better-call-socrates/local-memory/` | 用户本机私密长期记忆目录（`USER.md` / `MEMORY.md`） | 否（`.gitignore` 排除） |
| `maintenance/` | 词条模板、自动索引生成脚本、校验脚本与单元测试 | 是 |
| `collection/` | 本地临时抓取或归档的参考资料（不随 Skill 分发） | 否（`.gitignore` 排除） |

用户的私密长期记忆存放在安装目录内的 `local-memory/`（或用户自定义路径），**绝不提交进 Git 仓库**。

## 2. 思想 Wiki 目录规范

保持极简两层结构，不新增无必要的中间目录：
- `better-call-socrates/references/wiki/index.md`：总地图，由 `maintenance/tools/build_index.py` 自动生成，不手改。
- `better-call-socrates/references/wiki/systems/<system>/overview.md`：体系总览（含 YAML 元数据 `id / name / summary / best_for`）。
- `better-call-socrates/references/wiki/systems/<system>/concepts/<concept>.md`：核心词条（按 `maintenance/templates/concept-template.md` 编写，单篇建议 1500～3500 字，以“能独立拆解一类现实问题的完整思考单元”为粒度）。

## 3. 词条编译与真实性把关

1. **基于权威公开网页原文编译，禁止凭空默写**：写新词条前必须先抓取并阅读目标权威网页原文，再按模板提炼，确保词条里的超链接直达实际依据的原文页面。
2. **原话逐字核对**：词条第三节中放进中文双引号（`“...”`）的每段原话，必须能被 `validate_wiki.py --check-urls` 在对应 `公开原文链接` 网页正文中**逐字命中**；严禁改写润色后冒充原话。
3. **白名单权威链接**：优先链接至稳定公开权威站点（如中文马克思主义文库 `marxists.org/chinese`、MIT Internet Classics Archive `classics.mit.edu`、维基文库 `wikisource.org`、古登堡计划 `gutenberg.org` 等）；有版权无公开全文的著作如实标注书名、章节与权威链接，不冒充完整全文。
4. **独立抽查与边界诚实**：写清作者早晚期思想演变与适用局限，不把鸡汤塞进思想家嘴里。

## 4. 构建、校验与测试命令

修改 `systems/` 下任意内容后，在仓库根目录运行：

```powershell
python -X utf8 maintenance/tools/build_index.py
python -X utf8 maintenance/tools/validate_wiki.py --check-urls
python -X utf8 -m pytest maintenance/tests -q -p no:qt --basetemp=.pytest-tmp
```

仅需离线快速检查结构、索引与内部互链时，可运行 `python -X utf8 maintenance/tools/validate_wiki.py`。

## 5. Git 与历史归档

- 原 134 篇马克思主义原著基线固定在 Git 标签 `v1.0.0-marxism-corpus`（提交 `b747c8e`），不可删除或覆盖该标签。
- 提交遵循 `<type>(<scope>): 中文说明` 格式；修改或测试不自动等于提交/推送授权，按用户明确授权执行。
