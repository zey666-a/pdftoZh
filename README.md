# pdftoZh

用于 Zotero 的 PDF 翻译服务，支持 pdf2zh、pdf2zh_next 和 wenyi。

启动与配置请参阅 [服务说明](doc/server.md) 和 [使用指南](doc/server-usage.md)。本地配置从 config 目录下的示例文件创建，实际凭据、日志和论文不纳入版本控制。

## 行内公式

本地 Python 版 pdf2zh_next 默认检查所选页面的数学字体，遇到支持的字体时在临时副本上处理。请求顶层传入 `"mathCompatibility": false` 可以关闭兼容处理。强制 OCR 和独立 EXE 使用原生流程。

### 文档内字体学习

本地 BabelDOC 0.8.2 使用现有版面结果，从高置信度行间公式和全篇字符分布推断数学字体。相同字体在不同任务之间不共享统计。普通水平正文中的上下标、函数和等式还会按相邻位置合并。该路径不额外调用检测模型或翻译接口。显式关闭数学兼容、指定公式匹配模式、强制 OCR 和非支持的布局后端会跳过通用分析。

为利用后文的证据，首个版面结果在本批页面检测结束后返回。缓存占用随本批文本量增加，分卷文档按批学习。旋转页、裁切坐标不一致的页面、跨行表达式、纯图像及复杂矩阵不在通用合并范围内。新增的局部框仅给引擎提供保护信息，复杂编码仍可能漏检。

日志中的 `Inline math analysis` 汇总本批页数、候选字体数、行内框数与分析时间。任务结果的 `effects.math.inline` 为新增框数量，单个公式可能有多个框。`analysisMs` 不含原有 PDF 重写、模型推理、网络翻译及 PDF 输出。

在项目根目录使用安装了依赖的 Python 执行以下命令。基准程序在内存中生成 10 页、500 个表达式并复用固定版面，无需访问外网。

```shell
python -m unittest discover -s tests -p "test_math*.py"
python tests/benchmark_math_analysis.py
```
