/**
 * @file filter_command.h
 * @brief 定义了 'filter' 子命令。
 *
 */

#pragma once

#include <string>

#include "commands/command_interface.h"

namespace fq::cli::commands {

/**
 * @brief 实现了用于过滤和修剪 FastQ 文件的 'filter' 命令。
 */
class FilterCommand : public fq::cli::CommandInterface {
public:
    FilterCommand() = default;
    ~FilterCommand() override = default;

    /**
     * @brief 执行过滤命令
     * @details 解析命令行参数并执行 FastQ 文件过滤操作（每次调用构造独立 Pipeline，无跨调用状态）
     *
     * @param argc 参数数量
     * @param argv 参数数组
     * @return 执行成功返回0，失败返回非0值
     */
    auto execute(int argc, char* argv[]) -> int override;

    /**
     * @brief 获取命令名称
     * @return 返回命令名称字符串 "filter"
     */
    [[nodiscard]] auto getName() const -> std::string override;

    /**
     * @brief 获取命令描述
     * @return 返回命令功能的描述字符串
     */
    [[nodiscard]] auto getDescription() const -> std::string override;
};

}  // namespace fq::cli::commands
