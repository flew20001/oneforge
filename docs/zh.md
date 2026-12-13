# ◩ OneForge 中文指南

把一句需求交给现有的编程助手。OneForge 引导它写出可运行的项目、验证核心流程、检查失败时数据是否完好，并交付本地验收报告。

[下载 v0.1.0](https://github.com/flew20001/oneforge/releases/tag/v0.1.0) · [实验和原始结果](../bench/README.md) · [English](../README.md)

## 安装

需要 Python 3.10 以上版本、文件读写和终端执行能力。模型用量由原有 AI 工具承担。选择下面一种方式即可。

**Codex** 支持插件命令的版本可以运行

```sh
codex plugin marketplace add flew20001/oneforge --ref v0.1.0
codex plugin add oneforge@oneforge-lab
```

也可以下载 Codex 压缩包，解压后在根目录运行 `codex plugin marketplace add .`，再运行第二行。开一个新会话。

**DeepSeek Harness** 下载 Skill 压缩包，解压到目标项目下的 `.dsh/skills/`。确认存在 `.dsh/skills/oneforge/SKILL.md`，再打开项目。已验证本地文件系统技能提供程序能发现并加载它，尚未用 DeepSeek 模型跑完整生成流程。

## 给它一句话

> 用 OneForge 帮我做一个本地维修工单工具，能按客户名查记录、追踪进度、导出未完成工单，重启后数据还在。

建议先在空目录里用虚构数据体验。你会得到启动方式、测试结果、关键假设与未验证事项。打开项目下的 `.oneforge/report.html` 查看各项检查。修改代码后，让助手重新运行检查并生成报告。旧 HTML 本身不会自动更新。

![本地验收报告](report.png)

## 怎么看结果

- **PASS** 表示指定检查命令成功退出，且前后记录的源码快照一致。验收覆盖面取决于检查写得是否充分。
- **STALE** 表示源码发生变化，需要重跑。**CHANGED** 表示检查期间文件发生变化，应把生成的数据放到临时目录。
- **FAIL / TIMEOUT / ERROR** 分别表示命令执行失败、超时或无法启动。未运行的项目会显示 **PENDING**。

本地工具不主动联网。模型和运行的命令各自遵循其服务与权限设置。只运行可信命令，使用测试数据，避免把密钥写进描述。请勿将 `.oneforge/` 提交至公开仓库。报告只说明所列测试在当时的结果，正式部署前仍需结合业务风险独立复核。

首次对比的两项功能测试均打平。额外的存储检查发现首版插件组生成的程序存在数据误删风险，所以发布版增加了交付前复查。具体结果和局限见[实验记录](../bench/README.md)。
