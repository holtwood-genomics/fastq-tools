/**
 * @file fq_statistic_worker.h
 * @brief FASTQ 统计信息工作器类定义
 * @details 该文件定义了 FASTQ 统计信息工作器类，用于处理 FASTQ 记录批次并生成统计信息
 *
 */

#pragma once

#include "fqtools/statistics/interfaces.h"

#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace fq::statistics {

/**
 * @brief FASTQ 统计信息工作器
 * @details 该类用于处理 FASTQ 记录批次并生成统计信息，是一个独立的工具类，
 *          依赖于 FastQInfer 对象提供的上下文信息（如质量分数类型）
 *
 * @note 该类被标记为 final，不允许被继承
 * @warning 统计信息的准确性依赖于 FastQInfer 的正确配置
 */
class FqStatisticWorker final : public IStatistic {
public:
    /**
     * @brief 构造函数
     * @details 创建 FASTQ 统计信息工作器实例
     *
     * @param qualOffset 质量分数偏移量，默认为 33
     * @post 工作器被初始化并准备使用
     */
    explicit FqStatisticWorker(int qualOffset = 33,
                               size_t signatureKmerSize = 15,
                               size_t duplicateEstimateSampleModulo = 1024,
                               bool collectHeadKmers = true);

    /**
     * @brief 处理单个 FASTQ 记录批次并返回统计结果
     * @details 对给定的 FASTQ 记录批次进行统计分析，生成统计信息
     *
     * @param batch 要处理的记录批次
     * @return 给定批次的统计结果
     * @threadsafe 线程安全操作
     */
    auto calculateStats(const Batch& batch) -> Result override;

private:
    int qualOffset_ = 33;                          ///< 质量分数偏移量
    size_t signatureKmerSize_ = 15;                ///< 头部 k-mer signature 长度
    size_t duplicateEstimateSampleModulo_ = 1024;  ///< duplicate 采样模数
    bool collectHeadKmers_ = true;  ///< 是否统计头部 k-mer sketch（仅 signature 报告消费）
};

}  // namespace fq::statistics
