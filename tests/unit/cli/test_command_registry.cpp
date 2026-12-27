/**
 * @file test_command_registry.cpp
 * @brief CommandRegistry 单元测试
 * @details 覆盖命令注册、查找、执行、帮助输出
 */

#include <filesystem>
#include <fstream>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#include "command_registry.h"
#include "fixture_loader.h"
#include "logging.h"

#include "commands/command_interface.h"
#include "commands/filter_command.h"
#include <gtest/gtest.h>

using namespace fq::cli;

namespace {

/// 测试用桩命令
class StubCommand : public CommandInterface {
public:
    StubCommand(std::string name, std::string desc, int exitCode = 0)
        : name_(std::move(name)), desc_(std::move(desc)), exitCode_(exitCode) {}

    auto execute(int /*argc*/, char* /*argv*/[]) -> int override {
        ++callCount_;
        return exitCode_;
    }

    [[nodiscard]] auto getName() const -> std::string override {
        return name_;
    }
    [[nodiscard]] auto getDescription() const -> std::string override {
        return desc_;
    }

    int callCount_ = 0;

private:
    std::string name_;
    std::string desc_;
    int exitCode_;
};

}  // namespace

// ============================================================================
// CommandRegistry 测试
// ============================================================================

TEST(CommandRegistryTest, RegisterAndFindCommand) {
    CommandRegistry registry;
    registry.registerCommand("stub", std::make_unique<StubCommand>("stub", "stub desc"));

    auto* cmd = registry.findCommand("stub");
    ASSERT_NE(cmd, nullptr);
    EXPECT_EQ(cmd->getName(), "stub");
    EXPECT_EQ(cmd->getDescription(), "stub desc");
}

TEST(CommandRegistryTest, FindUnregisteredCommandReturnsNull) {
    CommandRegistry registry;
    EXPECT_EQ(registry.findCommand("nonexistent"), nullptr);
}

TEST(CommandRegistryTest, HasCommandReturnsCorrectStatus) {
    CommandRegistry registry;
    registry.registerCommand("stub", std::make_unique<StubCommand>("stub", "desc"));

    EXPECT_TRUE(registry.hasCommand("stub"));
    EXPECT_FALSE(registry.hasCommand("nonexistent"));
}

TEST(CommandRegistryTest, ExecuteCommandInvokesHandler) {
    CommandRegistry registry;
    auto stub = std::make_unique<StubCommand>("stub", "desc", 42);
    auto* rawStub = stub.get();
    registry.registerCommand("stub", std::move(stub));

    char* argv[] = {const_cast<char*>("prog")};
    int rc = registry.executeCommand("stub", 1, argv);
    EXPECT_EQ(rc, 42);
    EXPECT_EQ(rawStub->callCount_, 1);
}

TEST(CommandRegistryTest, ExecuteUnknownCommandReturnsNegative) {
    CommandRegistry registry;
    char* argv[] = {const_cast<char*>("prog")};
    int rc = registry.executeCommand("nonexistent", 1, argv);
    EXPECT_LT(rc, 0);
}

TEST(CommandRegistryTest, PrintHelpListsCommands) {
    CommandRegistry registry;
    registry.registerCommand("stub", std::make_unique<StubCommand>("stub", "stub description"));

    std::ostringstream oss;
    registry.printHelp(oss);
    std::string help = oss.str();

    EXPECT_NE(help.find("stub"), std::string::npos);
    EXPECT_NE(help.find("stub description"), std::string::npos);
    EXPECT_NE(help.find("Usage:"), std::string::npos);
}

TEST(CommandRegistryTest, CreateDefaultRegistryHasStatAndFilter) {
    auto registry = createDefaultCommandRegistry();
    EXPECT_TRUE(registry->hasCommand("stat"));
    EXPECT_TRUE(registry->hasCommand("filter"));
}

// 回归：同一 FilterCommand 实例连续执行两次不得残留上次的 predicate/mutator 或 stat 状态
TEST(FilterCommandTest, RepeatedExecuteDoesNotLeakPipelineState) {
    fq::test::TempDirectory tempDir("filter_command_reentrant_");
    const auto input = tempDir.path() / "in.fastq";
    const auto output1 = tempDir.path() / "out1.fastq";
    const auto output2 = tempDir.path() / "out2.fastq";
    {
        std::ofstream out(input);
        out << "@read1\nACGT\n+\nIIII\n";
    }

    commands::FilterCommand command;
    const auto run = [&command](const std::vector<std::string>& args) {
        std::vector<char*> argv;
        argv.reserve(args.size());
        for (const auto& arg : args) {
            argv.push_back(const_cast<char*>(arg.c_str()));
        }
        return command.execute(static_cast<int>(argv.size()), argv.data());
    };

    // 第一次要求 min-length 10，4bp 的 read1 被过滤掉
    EXPECT_EQ(run({"filter", "-i", input.string(), "-o", output1.string(), "--min-length", "10"}),
              0);
    EXPECT_TRUE(fq::test::FixtureLoader::loadTextFile(output1).empty());

    // 第二次不传 min-length：不得继承上次的过滤器，read1 应被完整保留
    EXPECT_EQ(run({"filter", "-i", input.string(), "-o", output2.string()}), 0);
    EXPECT_EQ(fq::test::FixtureLoader::loadTextFile(output2), "@read1\nACGT\n+\nIIII\n");
}

// --log-level 传错值必须在参数阶段报错，而不是静默回退 info
TEST(LoggingLevelTest, ParseLevelRejectsUnknownValue) {
    EXPECT_THROW(static_cast<void>(fq::logging::parseLevel("bogus")), std::invalid_argument);
    EXPECT_THROW(static_cast<void>(fq::logging::parseLevel("")), std::invalid_argument);
    EXPECT_EQ(fq::logging::parseLevel("debug"), fq::logging::Level::Debug);
    EXPECT_EQ(fq::logging::parseLevel("off"), fq::logging::Level::Off);
}
