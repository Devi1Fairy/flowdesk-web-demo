# FlowDesk 网络流量控制台

FlowDesk 将 C/libpcap 分析器输出的双向流 CSV 转成可浏览的 Web 控制台。Vue 3 负责界面和交互，Flask 提供 HTTP API，SQLite 保存流记录、导入批次和告警处置结果。

**[在线预览](https://devi1fairy.github.io/flowdesk-web-demo/)** 使用合成数据。可以切换时间范围、查看协议占比、筛选端点及查看样例告警。CSV 上传、SQLite 入库及告警确认在本地完整版体验。

## 本地运行

需要 Python 3.10+ 与 Node.js 20.19+ 或 22.12+。Windows 可双击 启动Demo.cmd，首次运行会安装依赖并构建前端。服务启动后访问 http://127.0.0.1:5087 。也可手动运行下列命令。

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci
npm run build
.\.venv\Scripts\python.exe serve.py
~~~

SQLite 默认保存在 instance/flowdesk.sqlite。启动前设置 FLOWDESK_DB 可使用独立数据库。修改前端后重建，或另开终端运行 npm run dev 从 Vite 访问页面。

## 演示流程

1. 在「数据导入」下载并上传样例 CSV。首次新增 3 条，重复导入新增 0 条、跳过 3 条。
2. 在「流量明细」选 TCP 并搜索 192.0.2.51。匹配记录的双向流量为 12 MiB。
3. 在「告警记录」确认该条告警并填写备注。刷新页面后检查保存的状态。

CSV 接收原分析器的 16 个基础字段，包括协议编号 6、17、1。两侧线上字节数累加得到各流的流量。批次通过字段校验才会入库，使用唯一指纹去重。单流达到 5 MiB 触发关注，达到 10 MiB 触发高优先级告警。

## 目录与验证

| 文件 | 职责 |
| --- | --- |
| src/ | Vue 页面、流量图表和静态预览适配 |
| flow_data.py | CSV 校验、流记录指纹、合成数据 |
| app.py | 统计、筛选分页、导入、告警确认与 SQLite |
| test_app.py | 接口回归测试 |
| docs/ | GitHub Pages 使用的生成产物 |

~~~powershell
.\.venv\Scripts\python.exe -m unittest -v
~~~

重建在线预览时，先运行 .\.venv\Scripts\python.exe make_preview.py 生成合成数据快照，再运行 npm run build:pages。将生成的 docs/ 随源码提交，GitHub Pages 从 main 分支的 /docs 发布。
