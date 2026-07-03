# 学信网成绩单验证大师 (CHSI Transcript Verifier)

[![GitHub](https://img.shields.io/badge/GitHub-uejdhdh%2Fchsi--transcript--verifier-blue)](https://github.com/uejdhdh/chsi-transcript-verifier)

> 自动对照原始成绩单PDF与学信网上传版Excel，精准检测课程学期划分、成绩、学分等差异，确保上传数据与原始成绩单一模一样。

## 解决的问题

上传成绩单到学信网(CHSI)时，经常因为**学期划分错误**被退回。手动逐门对照79+门课程费时且容易遗漏——尤其是中国大学成绩单常见的**三栏流式布局**，课程跨栏时学期极易推断错误。

本工具：
1. 自动解析PDF成绩单的三栏布局，按正确的流式阅读规则提取每门课程的学期
2. 与学信网上传版Excel逐项对照
3. 列出所有差异并支持一键修正

## 核心规则：三栏流式布局

中国大学成绩单通常是三栏布局，阅读规则为：

```
第1栏（左）从上到下 → 第2栏（中）从上到下 → 第3栏（右）从上到下
学期标题一旦出现持续有效，直到遇到下一个学期标题
```

这是学信网验证中最容易出错的地方——溢出到第2、3栏顶部的课程，由于所在栏没有独立的学期标题，学期完全靠流式继承推断。

## 安装

```bash
pip install -r requirements.txt
```

依赖：`pdfplumber`, `xlrd`, `xlwt`, `openpyxl`

## 使用

### 1. 验证模式（检查差异）

```bash
python src/verify.py \
  --pdf "成绩单.pdf" \
  --excel "学信网上传版.xls" \
  --lang cn
```

输出每门课程的对照结果，标注学期/成绩/学分/类别的差异。

### 2. 修正模式（自动修正学期）

```bash
python src/fix.py \
  --pdf "成绩单.pdf" \
  --excel "学信网上传版.xls" \
  --output "修正后.xls"
```

自动检测并修正学期划分错误，保存为新文件。

### 3. 双语验证

```bash
python src/verify.py \
  --pdf-cn "中文成绩单.pdf" \
  --pdf-en "英文成绩单.pdf" \
  --excel-cn "中文上传版.xls" \
  --excel-en "英文上传版.xls"
```

同时验证中英文版本，确保两者学期一致。

## 作为 Claude Code Skill 使用

在 Claude Code 中输入：

```
/学信网成绩单验证
```

Skill 会自动引导你完成验证流程。

安装方法：将 `.claude/skills/chsi-verify.md` 复制到你的项目 `.claude/skills/` 目录。

## 支持的格式

| 类型 | 格式 |
|------|------|
| 原始成绩单 | PDF（三栏布局，中/英文） |
| 学信网Excel | .xls / .xlsx（中文版或中英双语版） |

## 示例

```
$ python src/verify.py --pdf "成绩单.pdf" --excel "上传版.xls"

============================================================
学信网成绩单验证报告
============================================================
PDF原始成绩单: 79门课程
学信网Excel:   79门课程

[2022-2023-1] 15门 ✓
[2022-2023-2] 13门 ✓
[2023-2024-1] 13门 ✓
[2023-2024-2] 17门 ✓
...

🔴 发现 6 个学期划分错误:
  社会学原理: Excel=2022-2023-1, PDF应为=2022-2023-2
  社会研究方法: Excel=2022-2023-1, PDF应为=2022-2023-2
  马克思主义基本原理: Excel=2022-2023-1, PDF应为=2023-2024-2
  ...
```

## 项目结构

```
chsi-transcript-verifier/
├── src/
│   ├── extract_pdf.py   # PDF三栏布局解析
│   ├── verify.py        # 验证/对照
│   └── fix.py           # 自动修正
├── .claude/skills/
│   └── chsi-verify.md   # Claude Code Skill
├── requirements.txt
└── README.md
```

## License

MIT
