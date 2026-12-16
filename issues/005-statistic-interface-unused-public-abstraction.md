---
id: 005
title: StatisticInterface 是无消费方的公共抽象
status: open
labels: [refactor, decision]
created: 2026-12-08
closed:
---

## 现象

`include/fqtools/statistics/interfaces.h` 同时承载两类公共面：

- `StatisticInterface` / `IStatistic`：只有内部 `FqStatisticWorker` 一个实现；
- `StatisticOptions`、move-only `Calculator`、`writeStatisticsOutputs`：真实公共入口，集成测试、CLI 与安装包消费测试都在使用。

全仓检索显示没有任何 API 接受 `StatisticInterface*`/`unique_ptr<StatisticInterface>`，也没有测试或外部可替换点消费该抽象；`FqStatisticWorker` 本身仍在 `src/` 内部。也就是说它目前不是依赖注入 seam，只是一个“未来也许可替换”的预留接口，与 AGENTS.md「不为假设的扩展预留未用 API」和轻量公共面原则相冲突。

## 根因

（关闭时填写）

## 处理

建议在下一次允许 source-breaking 变更的主版本窗口评估删除 `StatisticInterface`/`IStatistic`，让 `FqStatisticWorker` 不再继承公共抽象；`Calculator`、结果类型与 writer 公共入口保持不变。若确实需要自定义统计算子，应先设计真实注入点（构造/模板/回调）与测试，再引入接口，而不是保留无消费方虚接口。

由于 v4.2.0 已发布，直接删除属于公共 API source break；本 issue 只登记候选，不在治理补丁中擅自变更。

## 复盘

（关闭时填写）
