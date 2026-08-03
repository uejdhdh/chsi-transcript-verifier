# 学信网成绩单验证大师 (CHSI Transcript Verifier)

[![GitHub](https://img.shields.io/badge/GitHub-uejdhdh%2Fchsi--transcript--verifier-blue)](https://github.com/uejdhdh/chsi-transcript-verifier)
[![Python](https://img.shields.io/badge/Python-3.8%2B-blue)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

> **通用成绩单解析引擎** — 自动检测任意大学、任意版式的PDF成绩单布局，精准对照学信网上传版Excel，一键修正学期划分错误。

## 解决的问题

上传成绩单到学信网(CHSI)时，经常因为**学期划分错误**被退回。手动逐门对照79+门课程费时且容易遗漏——尤其是中国大学成绩单常见的**多栏流式布局**，课程跨栏时学期极易推断错误。

本工具：
1. **自动检测** PDF成绩单的列数、阅读顺序、学期作用域——无需配置
2. **通用解析** 支持1-5栏、栏优先/行优先、全局/按栏学期继承等任意布局
3. **配置兜底** 当自动检测不确定时，可通过JSON配置文件精确指定布局参数
4. 与学信网上传版Excel逐项对照，列出所有差异
5. 支持一键修正学期划分错误

## 快速开始

```bash
# 安装
pip install -e .

# 验证：对照PDF与Excel
chsi-verify verify --pdf 成绩单.pdf --excel 学信网上传版.xls

# 修正：自动修正学期错误
chsi-verify fix --pdf 成绩单.pdf --excel 学信网上传版.xls --output 修正后.xls

# 检测布局：查看PDF的布局参数
chsi-verify detect-layout --pdf 成绩单.pdf
```

### 兼容旧版调用方式

```bash
# v1.x 风格仍然可用
python src/verify.py --pdf 成绩单.pdf --excel 学信网上传版.xls
python src/fix.py --pdf 成绩单.pdf --excel 学信网上传版.xls --output 修正后.xls
```

## 架构

```
                          ┌─────────────────────────┐
                          │   CLI (click)            │
                          │   chsi-verify            │
                          └───────────┬─────────────┘
                                      │
                          ┌───────────▼─────────────┐
                          │   PdfParser              │
                          │   (主解析器/编排器)       │
                          └───────┬───────┬─────────┘
                                  │       │
            ┌─────────────────────┘       └─────────────────────┐
            ▼                                                     ▼
┌───────────────────────┐                         ┌───────────────────────┐
│  layout_detector.py   │                         │  config_loader.py     │
│  • 1D直方图峰值检测    │                         │  • JSON加载/验证      │
│  • 自动识别1-5栏       │                         │  • 默认配置           │
│  • 阅读顺序推断        │                         │  • 自动+配置合并      │
└───────────┬───────────┘                         └───────────────────────┘
            │
            ▼
┌───────────────────────┐
│  semester_detector.py │     ┌───────────────────────┐
│  • 8种正则模式匹配     │     │  row_extractor.py      │
│  • 中英文/数字/中文数字│     │  • y坐标行分组          │
│  • 年份上下文解析      │     │  • 噪声行过滤           │
│  • 作用域推断          │     │  • 课程行识别           │
└───────────────────────┘     └───────────┬───────────┘
                                          │
                                          ▼
                              ┌───────────────────────┐
                              │  field_mapper.py       │
                              │  • 类别关键词分割       │
                              │  • 表头学习映射         │
                              │  • 位置启发式兜底       │
                              └───────────────────────┘
```

### 解析流水线

```
PDF文件
  │
  ▼
pdfplumber → 提取所有单词 + 坐标 (x0, y0, x1, y1)
  │
  ▼
layout_detector → 直方图 → 高斯平滑 → 峰值检测 → N个列边界
  │
  ▼
页面/分栏分桶 → (page, column) 单词组
  │
  ▼
row_extractor → y坐标分组为行 → 过滤噪声行
  │
  ├─→ semester_detector → 学期标题? → 更新当前学期
  │
  └─→ field_mapper → 课程行? → 映射字段 → Course对象
  │
  ▼
Transcript { courses, metadata, source_file }
```

## 支持的布局模式

| 特性 | 自动检测 | 配置驱动 |
|------|:--------:|:--------:|
| 1-5栏布局 | ✅ | ✅ |
| 栏内优先阅读 (column_first) | ✅ | ✅ |
| 行优先阅读 (row_first) | ✅ | ✅ |
| 全局学期继承 | ✅ | ✅ |
| 按栏学期继承 | ✅ | ✅ |
| 中文学期标题 (2022-2023学年 第1学期) | ✅ | ✅ |
| 英文学期标题 (2022-2023, 1st Semester) | ✅ | ✅ |
| 中文数字学期 (第一学期) | ✅ | ✅ |
| 季节学期 (春季学期) | ✅ | ✅ |
| 中英文课程类别 | ✅ | ✅ |
| 等级制成绩 (优秀/良好/及格) | ✅ | ✅ |
| 表头自动学习 | ✅ | — |

## 配置驱动模式

当自动检测不确定时，创建JSON配置文件精确指定布局：

```json
{
  "layout": {
    "columns": 3,
    "column_boundaries": [[0, 200], [200, 400], [400, 600]],
    "reading_order": "column_first",
    "semester_inheritance": "cross_column"
  },
  "fields": {
    "course_name": {"column": 0, "regex": null},
    "credit": {"column": 1, "regex": "^\\d+(\\.\\d+)?$"},
    "score": {"column": 2, "regex": "^(\\d+|优秀|良好|中等|及格|不及格)$"},
    "category": {"column": null, "regex": null}
  },
  "semester_detection": {
    "regex": "\\d{4}-\\d{4}-\\d",
    "scope": "global"
  },
  "categories": ["专业必修课程", "专业选修课程", "公共基础课程"],
  "skip_patterns": ["苏州大学", "姓名:", "学号:"]
}
```

使用方式：

```bash
# 1. 先自动检测，查看结果
chsi-verify detect-layout --pdf 成绩单.pdf

# 2. 基于检测结果微调，保存为 layout.json

# 3. 使用配置文件解析
chsi-verify parse --pdf 成绩单.pdf --config layout.json --output result.json
chsi-verify verify --pdf 成绩单.pdf --excel 上传版.xls --config layout.json
```

## CLI 命令参考

```
chsi-verify parse --pdf FILE [--output FILE.json] [--config layout.json] [--lang cn|en]
chsi-verify verify --pdf FILE --excel FILE [--lang cn|en|bilingual] [--json] [--config layout.json]
chsi-verify fix --pdf FILE --excel FILE [--output fixed.xls] [--dry-run] [--config layout.json]
chsi-verify detect-layout --pdf FILE [--output layout.json] [--lang cn|en]

全局选项:
  --verbose    启用DEBUG日志
  --quiet      仅显示ERROR日志
```

## 项目结构

```
chsi-transcript-verifier/
├── src/
│   ├── __init__.py             # 包入口，版本号
│   ├── models.py               # Course, Transcript, LayoutProfile 数据模型
│   ├── utils.py                # 异常体系 + 日志配置
│   ├── cli.py                  # Click统一命令行
│   ├── extract_pdf.py          # 向后兼容包装层 (v1.x API)
│   ├── verify.py               # PDF vs Excel 验证 (兼容v1.x CLI)
│   ├── fix.py                  # 自动修正学期 (兼容v1.x CLI)
│   └── parser/
│       ├── __init__.py
│       ├── base.py             # TranscriptParser 抽象基类
│       ├── layout_detector.py  # 分栏检测 + 阅读顺序推断
│       ├── semester_detector.py # 学期标题识别 + 作用域推断
│       ├── row_extractor.py    # 行分组 + 课程行识别
│       ├── field_mapper.py     # 字段映射 (课程名/学分/成绩/类别)
│       ├── pdf_parser.py       # 主解析器，编排流水线
│       └── config_loader.py    # JSON配置加载与验证
├── tests/
│   ├── conftest.py             # 合成测试数据 fixtures
│   ├── test_layout_detector.py
│   ├── test_semester_detector.py
│   ├── test_field_mapper.py
│   └── test_integration.py     # 端到端测试
├── .claude/skills/
│   └── chsi-verify.md          # Claude Code Skill
├── pyproject.toml              # 构建系统 + 工具配置
├── CHANGELOG.md
├── CONTRIBUTING.md
├── requirements.txt
├── LICENSE
└── README.md
```

## 技术约束

- Python >= 3.8
- 核心依赖：`pdfplumber`, `click`, `xlrd`, `xlwt`, `openpyxl`
- 开发依赖：`pytest`, `black`, `isort`
- **不引入** PyTorch、TensorFlow、spaCy 等重型库
- 聚类/统计算法仅使用Python标准库
- 安装时间 < 10秒

## 作为 Claude Code Skill 使用

在 Claude Code 中输入：

```
/学信网成绩单验证
```

Skill 会自动引导你完成验证流程。安装方法：将 `.claude/skills/chsi-verify.md` 复制到你的项目 `.claude/skills/` 目录。

## License

MIT
