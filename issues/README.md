# 问题复盘

轻量本地记录，用于问题追踪、根因分析和经验沉淀。每个问题一个 markdown 文件，git 管理状态变更。

## 什么时候写

- 遇到并解决了一个非显而易见的问题
- 做了一个需要记录理由的技术决策
- 发现了一个待处理的改进点
- 复盘一次性能优化或架构调整

不需要写的：显而易见的 bug 修复、日常小改动。

## 格式

文件名：`NNN-<kebab-case-slug>.md`，NNN 为三位递增编号。

```markdown
---
id: NNN
title: 一句话标题
status: open | closed
labels: [bug, refactor, performance, docs, decision]
created: YYYY-MM-DD
closed: YYYY-MM-DD 或留空
---

## 现象

遇到了什么，或者想改进什么。

## 根因

为什么会出现这个问题。（关闭时填写）

## 处理

怎么解决的，或者计划怎么处理。

## 复盘

经验教训：下次怎么避免？有什么可以复用的模式？（关闭时填写）
```

字段说明：
- `status` 只有 open / closed，不需要 in-progress——做了就关闭，没做就开着
- `labels` 可多选，用于 grep 过滤
- "根因"和"复盘"在关闭时填写，是复盘的核心产出

## 检索

```bash
grep -l "status: open" issues/*.md          # 待处理
grep -l "labels:.*performance" issues/*.md  # 按标签
grep -rl "根因" issues/*.md                  # 有根因分析的
```

## 索引

| # | 标题 | 状态 | 标签 | 创建 |
|---|------|------|------|------|
| 001 | [stat 机器可读 JSON 输出](./001-stat-json-output.md) | closed | enhancement | 2026-07-28 |
| 002 | [macOS 构建支持](./002-macos-build-support.md) | closed | enhancement | 2026-07-28 |
| 003 | [单测 StderrCapture 硬编码 /tmp 路径导致段错误](./003-stderr-capture-hardcoded-path.md) | closed | bug, test | 2026-08-30 |
| 004 | [benchmark 报告脚本仍使用 legacy real_time 口径](./004-benchmark-reporting-legacy-metrics.md) | closed | performance, refactor | 2026-12-08 |
| 005 | [StatisticInterface 是无消费方的公共抽象](./005-statistic-interface-unused-public-abstraction.md) | open | refactor, decision | 2026-12-08 |
| 006 | [内置谓词持有 4 KiB ShardedCounter 且无消费方](./006-predicate-unused-sharded-counters.md) | open | performance, refactor, decision | 2026-12-27 |

> 新增/关闭时更新此表。