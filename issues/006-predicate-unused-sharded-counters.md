---
id: 006
title: 内置谓词持有 4 KiB ShardedCounter 且无消费方
status: open
labels: [performance, refactor, decision]
created: 2026-12-27
closed:
---

## 现象

`include/fqtools/processing/predicates/min_quality_predicate.h` 中 4 个内置谓词
（`MinQualityPredicate`、`MinLengthPredicate`、`MaxLengthPredicate`、`MaxNRatioPredicate`）
各自内嵌两个 `detail::ShardedCounter`（`32 × 64 B = 2 KiB` × 2），导致：

- 每个内置谓词对象体积高达 4 KiB，且 `detail::ShardedCounter`（含 `<atomic>`、`thread_local`
  与 cache-line 对齐布局）直接暴露在已安装的公共头文件中；
- 热路径每条 read 评估执行两次原子 `fetch_add`，但全仓 `src/` 没有任何生产调用方消费
  `getStatistics()`（`Pipeline::addReadPredicate` 接管 `std::unique_ptr<ReadPredicateInterface>`
  后基类接口并无该方法，外部也无法访问），仅 `tests/unit/processing/test_predicates.cpp` 孤立调用；
- 同文件的 `getName()`/`getDescription()` 及 `mutators/quality_trimmer.h` 中修改器的同名方法
  同样只在单测调用，不在基类接口中。

## 根因

（关闭时填写）

## 处理

与 `issues/005`（`StatisticInterface`）一起挂入下一次允许 source-breaking 变更的主版本窗口
集中评估：

- 方案 A（推荐，最轻）：删除谓词内置 `ShardedCounter` 与 `getStatistics()`，让内置谓词回归
  8–16 字节纯无状态对象，彻底消除热路径原子写与公共头内的分片实现细节；
- 方案 B（若需要逐谓词统计）：把逐谓词命中统计下沉到 `Pipeline::Impl::processBatch` 的
  批局部小数组并在串行 `merge` 阶段汇总——零原子操作且对自定义谓词同样生效。

由于 v4.2.0 已发布，直接删除公共类上的 `getStatistics()` 属于 source break；本 issue 先登记候选，
不在当前零破坏性清理批次中擅自删除。

## 复盘

（关闭时填写）
