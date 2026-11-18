# Marxism Skill 维护

## 当前工作

`67173c6` 新增24部／篇列宁原著及配套体系简介，当前正式原著共134份。可安装的Skill位于独立子目录。

- `marxism-skill/`：正式Skill，包含SKILL.md与references/。
- `maintenance/`：维护代码、测试和依赖，可提交Git。
- `collection/`：仅当前134份原著对应的来源原件与必要校正记录，Git忽略；未采用候选、重复稿、页图和旧检查环境已清理。

Mind Spark当前安装包使用 `67173c6` 的知识库。应用采用新目录布局时，需要更新固定来源并验证构建。

暂缓：《俄国资本主义的发展》仍缺可靠完整文字来源，不做OCR。目前没有其他原著收集任务在执行。应用任务进度见`../../mind-spark/docs/versions/current/README.md`。

## 工具使用

维护工具需要Python 3.10或更高版本；已有可用环境时直接复用。首次准备时在仓库根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "./maintenance[dev]"
.\.venv\Scripts\python.exe maintenance/tools/build_skill.py --check
.\.venv\Scripts\python.exe -m pytest maintenance/tests -q --basetemp=.pytest-tmp
```

生成导航时去掉`--check`；只会更新正式Skill中的catalog.md和chapters.md。依赖以pyproject.toml为准。

collect_lenin.py及其共用模块用于列宁收集批次；其他采集/转换脚本保留历史处理方式，不是安装Skill的步骤。PDF助手另需PyMuPDF，部分旧转换代码使用Mind Spark转换器，按实际收集任务准备环境，不默认重跑历史批处理。

## 本轮验证

- 目录搬迁时，正式Skill的原著与指南逐份SHA256一致。原著134份、附件0份，当时的摘要为`0f21571fb4156fbac6f2978d48f8ce1b0293095a521707d0828103abe2c8e313`。
- 维护测试34项通过；Mind Spark本地构建相关25项通过，包含仓库根目录/子目录两种来源布局。
- 目录调整时验证过，宿主的 `~/.agents/skills/marxism-skill` 入口指向正式子目录，可以读取 `SKILL.md`。这条记录对应当时的安装环境。
- Git管理正式Skill、维护源码和测试，collection与测试缓存按忽略规则留在本地。独立复核核对了安装目录、默认路径、依赖和职责边界，历史资料的导航已指向collection/。

## 2026-11-17资料清理

collection从34,430个文件减到472个：保留当前作品的410条来源记录、HTML/PDF/EPUB原件，以及校正报告和维护检查所需的小型记录。旧候选、书信/笔记转换稿、扫描页图、OCR中间数据及旧检查环境已删除；清单不再列出未采用材料。原著和指南140份文件的内容哈希不变。导航检查通过，维护34项测试通过，24份列宁原著及62页HTML来源检查通过；正式目录仍为134份原著、0附件。
