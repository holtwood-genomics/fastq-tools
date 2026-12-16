# Configuration Directory

This directory contains all configuration files for the FastQTools project, organized by purpose.

## Directory Structure

```
build-config/
├── conan/              # Conan compiler profiles
│   ├── profile-clang   # Clang + libc++（本地开发）
│   ├── profile-clang-ci# Clang + libstdc++（CI）
│   ├── profile-gcc     # GCC 15+ + libstdc++
│   ├── profile-clang-arm64 # ARM64 Clang + libstdc++
│   └── profile-gcc-arm64   # ARM64 GCC 13+ + libstdc++
├── cppcheck/           # Cppcheck static analysis
│   └── suppressions.txt# Known false-positive suppressions
├── dependencies/       # Conan dependency recipes
│   └── conanfile.py    # All third-party dependency declarations
├── coverage/           # Code coverage thresholds
│   └── thresholds.json # Line/function coverage minimums
├── iwyu/               # Include-What-You-Use
│   └── mappings.imp    # Private→public header mapping rules
├── sanitizers/         # Compiler sanitizer runtime options
│   ├── asan.options    # AddressSanitizer
│   ├── msan.options    # MemorySanitizer (Clang only)
│   ├── tsan.options    # ThreadSanitizer
│   └── ubsan.options   # UndefinedBehaviorSanitizer
└── valgrind/           # Valgrind dynamic analysis
    └── suppressions.supp # Third-party library false-positive suppressions
```

## Usage

### Conan Profiles

```bash
conan install build-config/dependencies/ -pr:h build-config/conan/profile-clang --build=missing
conan install build-config/dependencies/ -pr:h build-config/conan/profile-clang-ci --build=missing
conan install build-config/dependencies/ -pr:h build-config/conan/profile-gcc   --build=missing
```

`conan.lock` is a superset lock: it pins the recipe revisions for both the default graph
and the opt-in benchmark graph (`benchmark`, `nlohmann_json`). Regenerate it after changing
dependency versions or options with:

```bash
conan lock create build-config/dependencies/conanfile.py \
  -pr:h build-config/conan/profile-clang -pr:b build-config/conan/profile-clang \
  -s build_type=Release \
  -o 'fastqtools/*:build_testing=True' -o 'fastqtools/*:build_benchmarks=True' \
  --lockfile-out conan.lock
```

### Cppcheck

```bash
# 使用编译数据库（推荐，先构建以生成 compile_commands.json）
cppcheck --project=build/clang-debug/compile_commands.json \
         --suppressions-list=build-config/cppcheck/suppressions.txt

# 或直接扫描源码目录
cppcheck --suppressions-list=build-config/cppcheck/suppressions.txt \
         src include
```

### Include-What-You-Use

```bash
include-what-you-use -Xiwyu --mapping_file=build-config/iwyu/mappings.imp
```

### Sanitizers

```bash
# Load options as colon-separated string
export ASAN_OPTIONS=$(grep -v '^#' build-config/sanitizers/asan.options | grep -v '^$' | tr '\n' ':')
```

### Valgrind

```bash
valgrind --suppressions=build-config/valgrind/suppressions.supp ./FastQTools
```

> **Tip**: The `scripts/core/build`, `scripts/core/test`, and `scripts/core/lint` scripts
> automatically locate and use the correct config files — no manual path setup needed.
