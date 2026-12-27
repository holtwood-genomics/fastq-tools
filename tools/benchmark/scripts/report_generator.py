#!/usr/bin/env python3
"""
Benchmark 报告生成器

从 JSON 结果文件生成 Markdown 报告和可视化图表。
"""

import json
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

try:
    from . import run_benchmarks
except ImportError:
    import run_benchmarks  # type: ignore[no-redef]

try:
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False


@dataclass
class BenchmarkResult:
    """单个基准测试结果"""
    name: str
    category: str
    iterations: int
    mean_time_ns: float
    std_dev_ns: float
    min_time_ns: float = 0.0
    max_time_ns: float = 0.0
    throughput_mbps: float = 0.0
    throughput_reads_per_sec: float = 0.0
    peak_memory_bytes: int = 0
    thread_count: int = 1
    input_size: int = 0
    time_source: str = "unknown"
    cv_percent: float = 0.0
    cv_status: str = "unknown"


@dataclass
class SystemMetadata:
    """系统元数据"""
    timestamp: str
    git_commit: str
    git_branch: str
    cpu_model: str
    core_count: int
    memory_bytes: int
    os_version: str
    compiler_version: str


@dataclass
class BenchmarkReport:
    """完整的基准测试报告"""
    metadata: SystemMetadata
    results: List[BenchmarkResult] = field(default_factory=list)


class ReportGenerator:
    """报告生成器"""
    
    def __init__(self, output_dir: Path = Path("docs/performance/benchmark-reports")):
        self.output_dir = output_dir
        self.charts_dir = output_dir / "charts"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.charts_dir.mkdir(parents=True, exist_ok=True)
    
    @staticmethod
    def _infer_category(name: str) -> str:
        lower = name.lower()
        if "reader" in lower or "writer" in lower or "gzip" in lower:
            return "io"
        if "filter" in lower or "pipeline" in lower:
            return "filter"
        if "stat" in lower:
            return "stat"
        if "pool" in lower:
            return "memory"
        return "unknown"

    @staticmethod
    def _is_runner_summary(data: Dict[str, Any]) -> bool:
        benchmarks = data.get("benchmarks")
        if not isinstance(benchmarks, list):
            return False
        if "repetitions_requested" in data and "source" in data:
            return True
        return any(
            isinstance(entry, dict)
            and ("median_wall_seconds" in entry or "time_source" in entry)
            for entry in benchmarks
        )

    def _report_from_summary(
        self, summary: Dict[str, Any], context: Optional[Dict[str, Any]] = None
    ) -> BenchmarkReport:
        ctx = context or {}
        metadata = SystemMetadata(
            timestamp=str(summary.get("generated_at") or ctx.get("date") or datetime.now().isoformat()),
            git_commit="unknown",
            git_branch="unknown",
            cpu_model=str(ctx.get("cpu_model", "unknown")),
            core_count=int(ctx.get("num_cpus", 0) or 0),
            memory_bytes=0,
            os_version=str(ctx.get("library_build_type", "unknown")),
            compiler_version="unknown",
        )

        results: List[BenchmarkResult] = []
        for entry in summary.get("benchmarks", []):
            name = str(entry.get("name", ""))
            median_wall_seconds = float(entry.get("median_wall_seconds", 0.0) or 0.0)
            if median_wall_seconds <= 0.0:
                median_wall_seconds = float(entry.get("median_time", 0.0) or 0.0) / 1000.0
            cv_percent = float(entry.get("cv_percent", 0.0) or 0.0)
            median_ns = median_wall_seconds * 1e9
            results.append(
                BenchmarkResult(
                    name=name,
                    category=self._infer_category(name),
                    iterations=int(entry.get("repetitions", 0) or 0),
                    mean_time_ns=median_ns,
                    std_dev_ns=median_ns * (cv_percent / 100.0) if cv_percent > 0.0 else 0.0,
                    throughput_mbps=float(entry.get("median_mib_per_s", 0.0) or 0.0),
                    throughput_reads_per_sec=float(entry.get("median_reads_per_s", 0.0) or 0.0),
                    peak_memory_bytes=int(float(entry.get("peak_memory_bytes", 0.0) or 0.0)),
                    time_source=str(entry.get("time_source", "unknown")),
                    cv_percent=cv_percent,
                    cv_status=str(entry.get("cv_status", "unknown")),
                )
            )
        return BenchmarkReport(metadata=metadata, results=results)

    def load_result(self, path: Path) -> BenchmarkReport:
        """加载单个 JSON 结果文件（自动识别 runner summary / raw Google Benchmark / 历史 DataCollector 格式）"""
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        if self._is_runner_summary(data):
            return self._report_from_summary(data)

        if "benchmarks" in data and "results" not in data:
            summary = run_benchmarks.summarize(data, path.stem, repetitions=0)
            return self._report_from_summary(summary, context=data.get("context"))

        metadata = SystemMetadata(
            timestamp=data['metadata'].get('timestamp', ''),
            git_commit=data['metadata'].get('gitCommit', ''),
            git_branch=data['metadata'].get('gitBranch', ''),
            cpu_model=data['metadata'].get('cpuModel', ''),
            core_count=data['metadata'].get('coreCount', 0),
            memory_bytes=data['metadata'].get('memoryBytes', 0),
            os_version=data['metadata'].get('osVersion', ''),
            compiler_version=data['metadata'].get('compilerVersion', '')
        )

        results = []
        for r in data.get('results', []):
            results.append(BenchmarkResult(
                name=r.get('name', ''),
                category=r.get('category', ''),
                iterations=r.get('iterations', 0),
                mean_time_ns=r.get('meanTimeNs', 0.0),
                std_dev_ns=r.get('stdDevNs', 0.0),
                min_time_ns=r.get('minTimeNs', 0.0),
                max_time_ns=r.get('maxTimeNs', 0.0),
                throughput_mbps=r.get('throughputMBps', 0.0),
                throughput_reads_per_sec=r.get('throughputReadsPerSec', 0.0),
                peak_memory_bytes=r.get('peakMemoryBytes', 0),
                thread_count=r.get('threadCount', 1),
                input_size=r.get('inputSize', 0),
                time_source=r.get('timeSource', 'legacy'),
            ))

        return BenchmarkReport(metadata=metadata, results=results)

    def load_summary_json(self, path: Path) -> BenchmarkReport:
        """加载 run_benchmarks.py 生成的 .summary.json 文件"""
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if not self._is_runner_summary(data):
            raise ValueError(f"Not a run_benchmarks summary JSON: {path}")
        return self._report_from_summary(data)

    def load_google_benchmark_json(self, path: Path) -> BenchmarkReport:
        """加载 Google Benchmark 原始 JSON 或 run_benchmarks.py summary JSON。

        统一复用 run_benchmarks.summarize()：优先使用 harness 记录的 steady_clock
        wall_seconds（无 wall counter 时回退到按 time_unit 换算的 cpu_time），
        只汇总 run_type=iteration 的样本，不再消费会被 WSL2 放大的 real_time。
        """
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        if self._is_runner_summary(data):
            return self._report_from_summary(data)

        summary = run_benchmarks.summarize(data, path.stem, repetitions=0)
        return self._report_from_summary(summary, context=data.get("context"))
    
    def generate_markdown_report(self, report: BenchmarkReport, output_path: Optional[Path] = None) -> str:
        """生成 Markdown 格式报告"""
        if output_path is None:
            output_path = self.output_dir / "latest.md"
        
        lines = [
            "# FastQTools Performance Report",
            "",
            f"**Generated:** {report.metadata.timestamp}",
            f"**Git Commit:** {report.metadata.git_commit} ({report.metadata.git_branch})",
            "",
            "## System Information",
            "",
            f"| Property | Value |",
            f"|----------|-------|",
            f"| CPU | {report.metadata.cpu_model} |",
            f"| Cores | {report.metadata.core_count} |",
            f"| Memory | {self._format_bytes(report.metadata.memory_bytes)} |",
            f"| OS | {report.metadata.os_version} |",
            f"| Compiler | {report.metadata.compiler_version} |",
            "",
            "## Benchmark Results",
            "",
        ]
        
        # 按类别分组
        categories = {}
        for r in report.results:
            if r.category not in categories:
                categories[r.category] = []
            categories[r.category].append(r)
        
        for category, results in sorted(categories.items()):
            lines.append(f"### {category.upper()} Benchmarks")
            lines.append("")
            lines.append("| Benchmark | Median Time (ms) | Throughput | Repetitions | Time Source | CV | Status |")
            lines.append("|-----------|------------------|------------|-------------|-------------|----|--------|")

            for r in results:
                time_ms = r.mean_time_ns / 1e6
                throughput = self._format_throughput(r)
                cv_text = f"{r.cv_percent:.2f}%" if r.cv_status != "unknown" else "-"
                lines.append(
                    f"| {r.name} | {time_ms:.2f} | {throughput} | {r.iterations} | "
                    f"{r.time_source} | {cv_text} | {r.cv_status} |"
                )

            lines.append("")
        
        content = "\n".join(lines)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        return content

    def _format_rate(self, value: float, unit: str) -> str:
        if value <= 0:
            return "-"
        if value >= 1e9:
            return f"{value / 1e9:.2f} G {unit}"
        if value >= 1e6:
            return f"{value / 1e6:.2f} M {unit}"
        if value >= 1e3:
            return f"{value / 1e3:.2f} K {unit}"
        return f"{value:.0f} {unit}"

    def _format_throughput(self, r: BenchmarkResult) -> str:
        if r.throughput_mbps > 0:
            return f"{r.throughput_mbps:.2f} MiB/s"
        if r.throughput_reads_per_sec > 0:
            return self._format_rate(r.throughput_reads_per_sec, "reads/s")
        return "-"
    
    def generate_summary_table(self, report: BenchmarkReport) -> str:
        """生成简洁的性能摘要表格（用于 README）"""
        lines = [
            "| Operation | Throughput | Time |",
            "|-----------|------------|------|",
        ]

        wanted = [
            ("FastQReader Medium", lambda r: r.name == "BM_FastQReader_Medium"),
            ("FastQWriter Medium", lambda r: r.name == "BM_FastQWriter_Medium"),
            ("Filter Combined (100K)", lambda r: r.name == "BM_Filter_Combined/100000"),
            ("Stat Full (100K)", lambda r: r.name == "BM_Stat_Full/100000"),
        ]

        for display, pred in wanted:
            match = next((r for r in report.results if pred(r)), None)
            if not match:
                continue
            time_ms = match.mean_time_ns / 1e6
            throughput = self._format_throughput(match)
            lines.append(f"| {display} | {throughput} | {time_ms:.1f} ms |")
        
        return "\n".join(lines)
    
    def generate_readme_section(self, report: BenchmarkReport) -> str:
        """生成可嵌入 README 的性能部分"""
        summary = self.generate_summary_table(report)
        
        section = f"""## Performance

Benchmark results on {report.metadata.cpu_model} ({report.metadata.core_count} cores):

{summary}

*Tested with 100K reads, 150bp read length. See [full benchmark report](docs/performance/benchmark-report.md) for details.*
"""
        return section
    
    def generate_throughput_chart(self, reports: List[BenchmarkReport], 
                                   output_path: Optional[Path] = None) -> Optional[Path]:
        """生成吞吐量趋势图"""
        if not HAS_MATPLOTLIB:
            print("Warning: matplotlib not available, skipping chart generation")
            return None
        
        if output_path is None:
            output_path = self.charts_dir / "throughput-trend.svg"
        
        # 提取数据
        dates = []
        throughputs = {}
        
        for report in reports:
            try:
                date = datetime.fromisoformat(report.metadata.timestamp.replace('Z', '+00:00'))
            except:
                continue
            
            dates.append(date)
            
            for r in report.results:
                if r.throughput_mbps > 0:
                    if r.name not in throughputs:
                        throughputs[r.name] = []
                    throughputs[r.name].append((date, r.throughput_mbps))
        
        if not dates or not throughputs:
            return None
        
        fig, ax = plt.subplots(figsize=(10, 6))
        
        for name, data in throughputs.items():
            if len(data) > 1:
                x = [d[0] for d in data]
                y = [d[1] for d in data]
                ax.plot(x, y, marker='o', label=name[:30])
        
        ax.set_xlabel('Date')
        ax.set_ylabel('Throughput (MB/s)')
        ax.set_title('FastQTools Performance Trend')
        ax.legend(loc='best', fontsize='small')
        ax.grid(True, alpha=0.3)
        
        fig.autofmt_xdate()
        plt.tight_layout()
        plt.savefig(output_path, format='svg', dpi=150)
        plt.close()
        
        return output_path
    
    def generate_comparison_chart(self, report: BenchmarkReport,
                                   output_path: Optional[Path] = None) -> Optional[Path]:
        """生成配置对比图"""
        if not HAS_MATPLOTLIB:
            return None
        
        if output_path is None:
            output_path = self.charts_dir / "comparison.svg"
        
        # 按类别分组
        categories = {}
        for r in report.results:
            if r.category not in categories:
                categories[r.category] = []
            categories[r.category].append(r)
        
        if not categories:
            return None
        
        fig, axes = plt.subplots(1, len(categories), figsize=(5 * len(categories), 5))
        if len(categories) == 1:
            axes = [axes]
        
        for ax, (category, results) in zip(axes, sorted(categories.items())):
            names = [r.name.split('/')[-1][:20] for r in results]
            times = [r.mean_time_ns / 1e6 for r in results]
            
            bars = ax.barh(names, times, color='steelblue')
            ax.set_xlabel('Time (ms)')
            ax.set_title(f'{category.upper()} Benchmarks')
            ax.grid(True, axis='x', alpha=0.3)
        
        plt.tight_layout()
        plt.savefig(output_path, format='svg', dpi=150)
        plt.close()
        
        return output_path
    
    def update_readme(self, readme_path: Path, report: BenchmarkReport) -> bool:
        """更新 README 中的性能部分"""
        if not readme_path.exists():
            return False
        
        with open(readme_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 查找性能部分的标记
        start_marker = "<!-- BENCHMARK_START -->"
        end_marker = "<!-- BENCHMARK_END -->"
        
        new_section = f"""{start_marker}
{self.generate_readme_section(report)}
{end_marker}"""
        
        if start_marker in content and end_marker in content:
            # 替换现有部分
            import re
            pattern = f"{re.escape(start_marker)}.*?{re.escape(end_marker)}"
            content = re.sub(pattern, new_section, content, flags=re.DOTALL)
        else:
            # 在文件末尾添加
            content += f"\n\n{new_section}\n"
        
        with open(readme_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        return True
    
    def _format_bytes(self, bytes_val: int) -> str:
        """格式化字节数"""
        if bytes_val == 0:
            return "Unknown"
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if bytes_val < 1024:
                return f"{bytes_val:.1f} {unit}"
            bytes_val /= 1024
        return f"{bytes_val:.1f} PB"


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="Generate benchmark reports")
    parser.add_argument("input", type=Path, nargs='?', help="Input JSON file")
    parser.add_argument("-o", "--output", type=Path, help="Output directory")
    parser.add_argument("--format", choices=['markdown', 'summary', 'readme'], 
                        default='markdown', help="Output format")
    parser.add_argument("--google-benchmark", action="store_true",
                        help="Input is Google Benchmark JSON format")
    parser.add_argument("--update-readme", type=Path, help="Update README file")
    parser.add_argument("--charts", action="store_true", help="Generate charts")
    
    args = parser.parse_args()
    
    output_dir = args.output or Path("docs/performance/benchmark-reports")
    generator = ReportGenerator(output_dir)
    
    if args.input:
        if args.google_benchmark:
            report = generator.load_google_benchmark_json(args.input)
        else:
            report = generator.load_result(args.input)
        
        if args.format == 'markdown':
            content = generator.generate_markdown_report(report)
            print(f"Generated report: {output_dir / 'latest.md'}")
        elif args.format == 'summary':
            print(generator.generate_summary_table(report))
        elif args.format == 'readme':
            print(generator.generate_readme_section(report))
        
        if args.charts and HAS_MATPLOTLIB:
            chart_path = generator.generate_comparison_chart(report)
            if chart_path:
                print(f"Generated chart: {chart_path}")
        
        if args.update_readme:
            if generator.update_readme(args.update_readme, report):
                print(f"Updated README: {args.update_readme}")
            else:
                print(f"Failed to update README: {args.update_readme}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
