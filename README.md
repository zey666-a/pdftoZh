# pdftoZh

用于 Zotero 的 PDF 翻译服务，支持 pdf2zh、pdf2zh_next 和 wenyi。

启动与配置请参阅 [服务说明](doc/server.md) 和 [使用指南](doc/server-usage.md)。本地配置从 config 目录下的示例文件创建，实际凭据、日志和论文不纳入版本控制。

## 行内公式

本地 Python 版 pdf2zh_next 默认检查所选页面的数学字体，遇到支持的字体时在临时副本上处理。请求顶层传入 `"mathCompatibility": false` 可以关闭兼容处理。强制 OCR 和独立 EXE 使用原生流程。
