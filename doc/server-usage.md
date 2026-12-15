# Zotero PDF2zh Server 使用说明

> 适用于 server.py v4.1.7（zotero-pdf2zh 后端服务，作者 guaguastandup）
> 主页：<https://github.com/guaguastandup/zotero-pdf2zh> ｜ <https://gitee.com/guaguastandup/zotero-pdf2zh>

## 1. 启动方法

服务必须从**它自己的目录**启动。示例（路径按你的实际位置修改）：

```bat
cd /d E:\docker\zotero\server\server
python server.py
```

看到下面的输出就说明启动成功了，**翻译期间不要关闭这个窗口**：

```text
🌐 Server将启动在: http://127.0.0.1:8890
📊 翻译进度监控页面: http://localhost:8890/
💡 健康检查端点: http://localhost:8890/health
```

然后在 Zotero 插件设置里把 Server 地址填为 `http://127.0.0.1:8890` 即可。

## 2. 目录要求（移动服务时注意）

`server.py` 所在的文件夹必须包含以下内容，**整个文件夹一起搬，缺一不可**：

```
server.py          # 主程序（启动入口）
index.html         # 翻译进度监控页面
config/            # 配置文件（首次启动自动生成，无需手动改）
translated/        # 翻译结果输出目录（自动生成）
```

## 3. 常用启动方式

```bat
:: 默认端口 8890 启动（最常用）
python server.py

:: 更换端口（改完要同步修改 Zotero 插件里的端口）
python server.py --port 8891

:: 不想自动检查更新时
python server.py --check_update False
```

其他参数（如 `--env_tool uv|conda`、`--enable_winexe True`）一般用不到，需要时执行 `python server.py --help` 查看。

## 4. 使用中会用到的东西

| 用途 | 地址 / 命令 |
| ---- | ----------- |
| 健康检查 | `http://127.0.0.1:8890/health` |
| 翻译进度监控页 | 浏览器打开 `http://127.0.0.1:8890/` |
| 翻译输出目录 | `<服务目录>/translated/` |
| 更新翻译依赖（一般不需要） | `python update_packages.py` |

## 5. 常见问题

- **端口被占用**：换端口启动 `python server.py --port XXXX`，并同步改插件设置。
- **首次启动较慢**：首次会自动创建翻译环境并装依赖，耐心等待即可。
- **插件连不上**：确认插件里的地址和端口与服务端一致。
- **国内网络安装失败**：默认已开启镜像加速，一般无需处理。
