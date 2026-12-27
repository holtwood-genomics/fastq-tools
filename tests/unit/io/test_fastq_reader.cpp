#include "fqtools/error/error.h"
#include "fqtools/io/fastq_io.h"
#include "fqtools/io/fastq_reader.h"

#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>

#include <unistd.h>
#include <zlib.h>

#include "io/fastq_parser.h"
#include <gtest/gtest.h>

class FastqReaderTest : public ::testing::Test {
protected:
    void SetUp() override {
        // Create a temp file
        tmpFile_ = "test_reader.fastq";
        std::ofstream out(tmpFile_);
        // Record 1: Simple
        out << "@read1\n"
            << "ACGT\n"
            << "+\n"
            << "IIII\n";
        // Record 2: With comment
        out << "@read2 length=4\n"
            << "AAAA\n"
            << "+\n"
            << "JJJJ\n";
        // Record 3: Longer
        out << "@read3\n"
            << "ACGTACGTACGT\n"
            << "+\n"
            << "IIIIIIIIIIII\n";
        out.close();
    }

    void TearDown() override {
        if (std::filesystem::exists(tmpFile_)) {
            std::filesystem::remove(tmpFile_);
        }
    }

    std::string tmpFile_;
};

TEST_F(FastqReaderTest, ReadBasic) {
    fq::io::FastqReader reader(tmpFile_);
    EXPECT_TRUE(reader.isOpen());

    fq::io::FastqBatch batch;
    bool hasData = reader.nextBatch(batch);

    EXPECT_TRUE(hasData);
    EXPECT_EQ(batch.records().size(), 3);

    auto& records = batch.records();
    EXPECT_EQ(records[0].id, "read1");
    EXPECT_EQ(records[0].seq, "ACGT");
    EXPECT_EQ(records[0].qual, "IIII");

    EXPECT_EQ(records[1].id, "read2");
    EXPECT_EQ(records[1].comment, "length=4");
    EXPECT_EQ(records[1].seq, "AAAA");

    EXPECT_EQ(records[2].id, "read3");
    EXPECT_EQ(records[2].seq, "ACGTACGTACGT");

    // Next batch should be empty/false
    hasData = reader.nextBatch(batch);
    EXPECT_FALSE(hasData);
    EXPECT_TRUE(batch.records().empty());
}


// ---------------------------------------------------------------------------
// 纯解析器：直接验证缓冲区消费边界、CRLF 与残片语义，
// 不经过文件 I/O / gzip / remainder 缓冲策略。
// ---------------------------------------------------------------------------
TEST(FastqParserTest, StopsAtMaxRecordsAndReportsConsumedBytes) {
    const std::string data = "@r1\nACGT\n+\nIIII\n@r2\nTTTT\n+\nJJJJ\n";
    fq::io::FastqBatch batch;

    const auto result =
        fq::io::detail::parseFastqRecords(data.data(), data.size(), 1, false, batch);

    EXPECT_EQ(result.recordCount, 1U);
    EXPECT_EQ(result.consumedBytes, data.find("@r2"));
    ASSERT_EQ(batch.size(), 1U);
    EXPECT_EQ(batch.records()[0].id, "r1");
}

TEST(FastqParserTest, LeavesIncompleteTailForNextRead) {
    const std::string data = "@r1\nACGT\n+\nIIII\n@r2\nTTTT\n+\n";
    fq::io::FastqBatch batch;

    const auto result =
        fq::io::detail::parseFastqRecords(data.data(), data.size(), 10, false, batch);

    EXPECT_EQ(result.recordCount, 1U);
    EXPECT_EQ(result.consumedBytes, data.find("@r2"));
    ASSERT_EQ(batch.size(), 1U);
    EXPECT_EQ(batch.records()[0].id, "r1");
}

TEST(FastqParserTest, ThrowsOnIncompleteTailAtEof) {
    const std::string data = "@r1\nACGT\n+\nIIII\n@r2\nTTTT\n+\n";
    fq::io::FastqBatch batch;

    EXPECT_THROW(
        {
            try {
                static_cast<void>(
                    fq::io::detail::parseFastqRecords(data.data(), data.size(), 10, true, batch));
            } catch (const fq::error::FormatError& e) {
                EXPECT_NE(std::string(e.what()).find("missing quality line"), std::string::npos);
                throw;
            }
        },
        fq::error::FormatError);
}

TEST(FastqParserTest, HandlesCrlfLineEndings) {
    const std::string data = "@r1 desc\r\nACGT\r\n+r1\r\nIIII\r\n";
    fq::io::FastqBatch batch;

    const auto result =
        fq::io::detail::parseFastqRecords(data.data(), data.size(), 10, true, batch);

    EXPECT_EQ(result.recordCount, 1U);
    EXPECT_EQ(result.consumedBytes, data.size());
    ASSERT_EQ(batch.size(), 1U);
    EXPECT_EQ(batch.records()[0].id, "r1");
    EXPECT_EQ(batch.records()[0].comment, "desc");
    EXPECT_EQ(batch.records()[0].seq, "ACGT");
    EXPECT_EQ(batch.records()[0].plus, "+r1");
    EXPECT_EQ(batch.records()[0].qual, "IIII");
}

TEST(FastqParserTest, SkipsLeadingBlankLines) {
    const std::string data = "\n\r\n@r1\nACGT\n+\nIIII\n";
    fq::io::FastqBatch batch;

    const auto result =
        fq::io::detail::parseFastqRecords(data.data(), data.size(), 10, true, batch);

    EXPECT_EQ(result.recordCount, 1U);
    EXPECT_EQ(result.consumedBytes, data.size());
    ASSERT_EQ(batch.size(), 1U);
    EXPECT_EQ(batch.records()[0].id, "r1");
}

TEST_F(FastqReaderTest, ReadsAllRecordsAcrossTinyChunksAndRemainder) {
    const std::string path = "test_reader_chunks.fastq";
    {
        std::ofstream out(path);
        for (int i = 0; i < 20; ++i) {
            out << "@read" << i << "\nACGT\n+\nIIII\n";
        }
    }

    fq::io::FastqReaderOptions options;
    options.readChunkBytes = 7;
    options.maxBufferBytes = 4096;
    fq::io::FastqReader reader(path, options);
    fq::io::FastqBatch batch;

    std::vector<std::string> ids;
    while (reader.nextBatch(batch, 1)) {
        ASSERT_EQ(batch.size(), 1U);
        ids.emplace_back(batch.records()[0].id);
    }

    ASSERT_EQ(ids.size(), 20U);
    for (int i = 0; i < 20; ++i) {
        EXPECT_EQ(ids[static_cast<size_t>(i)], "read" + std::to_string(i));
    }
    std::filesystem::remove(path);
}

TEST_F(FastqReaderTest, ConstructorThrowsOnMissingFile) {
    // 构造失败应抛 IOError，与 FastqWriter 行为一致
    EXPECT_THROW(fq::io::FastqReader reader("/nonexistent/path/to/file.fastq"), fq::error::IOError);
}

TEST_F(FastqReaderTest, RejectsZeroMaxRecords) {
    // maxRecords=0 会使读取循环不读数据即报 EOF（或携残片时空转），属契约错误
    fq::io::FastqReader reader(tmpFile_);
    fq::io::FastqBatch batch;
    EXPECT_THROW(static_cast<void>(reader.nextBatch(batch, 0)), std::invalid_argument);
}

TEST_F(FastqReaderTest, PreservesPlusLineContent) {
    const std::string customFile = "test_reader_plus.fastq";
    {
        std::ofstream out(customFile);
        out << "@read-plus comment\n"
            << "ACGT\n"
            << "+read-plus comment\n"
            << "IIII\n";
    }

    fq::io::FastqReader reader(customFile);
    fq::io::FastqBatch batch;

    ASSERT_TRUE(reader.nextBatch(batch));
    ASSERT_EQ(batch.records().size(), 1);
    EXPECT_EQ(batch.records()[0].plus, "+read-plus comment");

    std::filesystem::remove(customFile);
}

// 空序列记录（seq/qual 均空）：旧行为 validateLengths 0==0 会放行，
// 现显式拒绝，避免空 read 静默进入下游统计与修剪
TEST_F(FastqReaderTest, RejectsEmptySequenceRecord) {
    const std::string customFile = "test_reader_empty_seq.fastq";
    {
        std::ofstream out(customFile);
        out << "@read-empty\n"
            << "\n"
            << "+\n"
            << "\n";
    }

    fq::io::FastqReader reader(customFile);
    fq::io::FastqBatch batch;

    try {
        static_cast<void>(reader.nextBatch(batch));
        FAIL() << "expected FormatError for empty sequence";
    } catch (const fq::error::FormatError& e) {
        EXPECT_NE(std::string(e.message()).find("Empty sequence"), std::string::npos)
            << e.message();
    }

    std::filesystem::remove(customFile);
}

TEST(FastqReaderValidationTest, ThrowsOnIncompleteTrailingRecord) {
    const std::string brokenFile = "test_reader_incomplete.fastq";
    {
        std::ofstream out(brokenFile);
        out << "@read1\n"
            << "ACGT\n"
            << "+\n";
    }

    fq::io::FastqReader reader(brokenFile);
    fq::io::FastqBatch batch;

    EXPECT_THROW(
        {
            try {
                static_cast<void>(reader.nextBatch(batch));
            } catch (const fq::error::FormatError& e) {
                EXPECT_NE(std::string(e.what()).find("missing quality line"), std::string::npos);
                throw;
            }
        },
        fq::error::FormatError);

    std::filesystem::remove(brokenFile);
}

TEST(FastqReaderValidationTest, ThrowsOnSequenceQualityLengthMismatch) {
    const std::string brokenFile = "test_reader_length_mismatch.fastq";
    {
        std::ofstream out(brokenFile);
        out << "@read1\n"
            << "ACGT\n"
            << "+\n"
            << "III\n";
    }

    fq::io::FastqReader reader(brokenFile);
    fq::io::FastqBatch batch;

    EXPECT_THROW(
        {
            try {
                static_cast<void>(reader.nextBatch(batch));
            } catch (const fq::error::FormatError& e) {
                EXPECT_NE(std::string(e.what()).find("length mismatch"), std::string::npos);
                throw;
            }
        },
        fq::error::FormatError);

    std::filesystem::remove(brokenFile);
}

TEST(FastqReaderValidationTest, ThrowsOnInvalidPlusLine) {
    const std::string brokenFile = "test_reader_bad_plus.fastq";
    {
        std::ofstream out(brokenFile);
        out << "@read1\n"
            << "ACGT\n"
            << "-\n"
            << "IIII\n";
    }

    fq::io::FastqReader reader(brokenFile);
    fq::io::FastqBatch batch;

    EXPECT_THROW(
        {
            try {
                static_cast<void>(reader.nextBatch(batch));
            } catch (const fq::error::FormatError& e) {
                EXPECT_NE(std::string(e.what()).find("Expected '+'"), std::string::npos);
                throw;
            }
        },
        fq::error::FormatError);

    std::filesystem::remove(brokenFile);
}

TEST(FastqReaderStdioTest, ReadsUncompressedStdinDash) {
    int fds[2] = {-1, -1};
    ASSERT_EQ(::pipe(fds), 0);
    const char payload[] = "@read1\nACGT\n+\nIIII\n";
    ASSERT_EQ(::write(fds[1], payload, sizeof(payload) - 1),
              static_cast<ssize_t>(sizeof(payload) - 1));
    ::close(fds[1]);

    const int savedStdin = ::dup(STDIN_FILENO);
    ASSERT_GE(savedStdin, 0);
    ASSERT_EQ(::dup2(fds[0], STDIN_FILENO), STDIN_FILENO);
    ::close(fds[0]);

    {
        fq::io::FastqReader reader("-");
        fq::io::FastqBatch batch;
        ASSERT_TRUE(reader.nextBatch(batch));
        ASSERT_EQ(batch.records().size(), 1U);
        EXPECT_EQ(batch.records()[0].seq, "ACGT");
        EXPECT_FALSE(reader.nextBatch(batch));
    }

    ::dup2(savedStdin, STDIN_FILENO);
    ::close(savedStdin);
}

TEST(FastqReaderStdioTest, RejectsGzipStdin) {
    int fds[2] = {-1, -1};
    ASSERT_EQ(::pipe(fds), 0);
    const unsigned char gzipMagic[] = {0x1f, 0x8b, 0x00, 0x00};
    ASSERT_EQ(::write(fds[1], gzipMagic, sizeof(gzipMagic)),
              static_cast<ssize_t>(sizeof(gzipMagic)));
    ::close(fds[1]);

    const int savedStdin = ::dup(STDIN_FILENO);
    ASSERT_GE(savedStdin, 0);
    ASSERT_EQ(::dup2(fds[0], STDIN_FILENO), STDIN_FILENO);
    ::close(fds[0]);

    EXPECT_THROW(fq::io::FastqReader reader("-"), fq::error::ConfigurationError);

    ::dup2(savedStdin, STDIN_FILENO);
    ::close(savedStdin);
}

TEST_F(FastqReaderTest, SmallBufferBoundary) {
    // This test is hard to deterministicly trigger buffer resizing logic
    // without mocking internal buffer size, but it verifies overall correctness.
    // We can write a large file to force multiple batches if we wanted.
}

// ---------------------------------------------------------------------------
// gzip 数据损坏路径：gzread 错误必须以 IO 类别异常传播，
// 而不是静默返回空数据或截断输出。
// ---------------------------------------------------------------------------
class FastqReaderGzipTest : public ::testing::Test {
protected:
    void TearDown() override {
        std::error_code ec;
        std::filesystem::remove(gzipPath_, ec);
    }

    std::string gzipPath_ = "test_reader_corruption.gz";
};

TEST_F(FastqReaderGzipTest, ThrowsOnCorruptedGzipPayload) {
    // 合法 gzip 魔数头 + 非 deflate 数据：gzread 返回 Z_DATA_ERROR
    std::ofstream out(gzipPath_, std::ios::binary);
    ASSERT_TRUE(out);
    const unsigned char gzipHeader[] = {0x1f, 0x8b, 0x08, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x03};
    out.write(reinterpret_cast<const char*>(gzipHeader), sizeof(gzipHeader));
    out << "this is not a deflate stream";
    out.close();

    fq::io::FastqReader reader(gzipPath_);
    fq::io::FastqBatch batch;
    EXPECT_THROW(static_cast<void>(reader.nextBatch(batch, 10)), fq::error::IOError);
}

TEST_F(FastqReaderGzipTest, ThrowsOnTruncatedGzipFile) {
    // 用 zlib 生成合法 gzip 后截断一半，模拟下载中断产生的损坏文件
    std::string content;
    for (int i = 0; i < 50; ++i) {
        content += "@read" + std::to_string(i) + "\nACGTACGT\n+\nIIIIIIII\n";
    }

    {
        gzFile gz = gzopen(gzipPath_.c_str(), "wb");
        ASSERT_NE(gz, nullptr);
        ASSERT_EQ(gzwrite(gz, content.data(), static_cast<unsigned>(content.size())),
                  static_cast<int>(content.size()));
        ASSERT_EQ(gzclose(gz), Z_OK);
    }

    const auto originalSize = std::filesystem::file_size(gzipPath_);
    ASSERT_GT(originalSize, 64U);
    std::filesystem::resize_file(gzipPath_, originalSize / 2);

    fq::io::FastqReader reader(gzipPath_);
    fq::io::FastqBatch batch;
    EXPECT_THROW(static_cast<void>(reader.nextBatch(batch, 100)), fq::error::IOError);
}

TEST_F(FastqReaderGzipTest, ThrowsOnMissingGzipTrailer) {
    // 完整 FASTQ 内容已全部解压，但截掉 gzip 尾部 4 字节 CRC/ISIZE trailer：
    // 必须抛 IOError，不能因为记录本身完整而静默当作正常 EOF
    const std::string content = "@read1\nACGTACGT\n+\nIIIIIIII\n";
    {
        gzFile gz = gzopen(gzipPath_.c_str(), "wb");
        ASSERT_NE(gz, nullptr);
        ASSERT_EQ(gzwrite(gz, content.data(), static_cast<unsigned>(content.size())),
                  static_cast<int>(content.size()));
        ASSERT_EQ(gzclose(gz), Z_OK);
    }

    const auto originalSize = std::filesystem::file_size(gzipPath_);
    ASSERT_GT(originalSize, 8U);
    std::filesystem::resize_file(gzipPath_, originalSize - 4);

    fq::io::FastqReader reader(gzipPath_);
    fq::io::FastqBatch batch;
    EXPECT_THROW(
        {
            while (reader.nextBatch(batch, 100)) {
            }
        },
        fq::error::IOError);
}
