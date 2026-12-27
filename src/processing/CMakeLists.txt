add_library(fq_processing STATIC
    execution_backend.cpp
    execution_runtime.cpp
    one_tbb_execution_backend.cpp
    resolved_runtime_config.cpp
    processing_options.cpp
    processing_pipeline.cpp
    processing_statistics.cpp
    mutators/quality_trimmer.cpp
    predicates/min_quality_predicate.cpp
)

target_include_directories(fq_processing
    PRIVATE
        ${CMAKE_SOURCE_DIR}/src
        ${CMAKE_CURRENT_SOURCE_DIR}
)

# fq_modern_io: 公共头文件引用 FastqBatch 等类型，需 PUBLIC
# fq_error / TBB: 仅内部实现（.cpp 与内部 object_pool.h）依赖，不泄露给公共消费者
target_link_libraries(fq_processing
    PUBLIC
        fq_modern_io
    PRIVATE
        TBB::tbb
        fq_stat_core
        fq_error
        fmt::fmt
)

target_compile_features(fq_processing PUBLIC cxx_std_23)
