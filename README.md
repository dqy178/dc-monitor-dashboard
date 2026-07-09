# 数据中心运行监控大屏｜DC Monitor Dashboard

DC Monitor Dashboard 是一个教学型数据中心可视化大屏项目。它从原始运维监控数据出发，加工处理后写入 **MySQL**，再由 **Flask** 提供数据接口，前端用 **ECharts** 渲染一个完整的运行监控大屏，适合用来学习“数据清洗入库 → 后端 API → 前端可视化”的端到端工程链路。

## 项目预览

打开 `http://127.0.0.1:5000` 即可看到深蓝科技风的大屏：顶部 KPI、趋势图、分布图、磁盘分析、实时告警与主机明细表。

## 项目简介

本项目面向大数据 / 运维可视化课程作业与初学者。它把 `data/` 下若干制表符分隔的监控数据文件，解析、转换后存入 MySQL，再用一个轻量级 Flask 服务暴露聚合接口，最终由单页 `index.html`（ECharts）绘制监控大屏。

项目当前是“MySQL + Flask + 原生 ECharts”的已实现可运行版本，并不是一个空壳：数据真实来源于磁盘与性能时序采样，后端按聚合维度实时查询，前端按 30 秒周期刷新。

## 核心特性

- 16:9 风格的深色科技感大屏布局，信息分区清晰，适合课堂演示与截图。
- 数据端到端打通：原始 `.dat` 文件 → MySQL → Flask API → ECharts 渲染。
- 主机性能（CPU / 内存 / 网络 / 负载）与磁盘性能（利用率 / 延迟 / 吞吐）双时序来源统一建模。
- 顶部 KPI 卡片：主机总数、平均 CPU、平均内存、平均磁盘利用率、平均负载、实时告警数。
- 多类图表：趋势折线、占比饼图、磁盘 TOP 柱状、各设备利用率、实时告警流、主机明细表、单主机联动趋势。
- 实时告警：基于阈值（CPU≥80% / 内存≥85% / 磁盘≥85% / 负载≥20）自动研判并分级。
- 前端已开启跨域（CORS）并指向绝对地址，既可通过 `http://127.0.0.1:5000` 访问，也可直接双击 `index.html` 打开。
- ECharts 本地内置（`static/echarts.min.js`），无需联网即可渲染。
- 页面每 30 秒自动刷新，呈现“运行监控”的实时感。

## 技术栈

- 语言：Python 3.8+
- Web 框架：Flask 3
- 数据库：MySQL 5.7+（本作业使用本地 MySQL 5.7，库名 `dc_monitor`）
- 数据库驱动：PyMySQL
- 前端图表：ECharts 5（本地内置）
- 数据格式：原始数据为制表符分隔的 `.dat` 文件

## 页面内容

### 头部区域
- 标题：**数据中心运行监控大屏**
- 数据更新时间：显示当前数据最新时间戳
- 系统时钟：每秒更新的实时时间

### KPI 指标卡片（6 个）
- **主机总数**：20 台
- **平均 CPU 使用率**：全部主机最新快照均值
- **平均内存使用率**：按 `mem_used / (mem_used+mem_free+mem_buff+mem_cache)` 计算
- **平均磁盘利用率**：磁盘 `util` 指标均值
- **平均系统负载**：`load1` 均值
- **实时告警数**：触发阈值的主机数量

### 主要图表区域
1. **CPU 使用率趋势**（折线） - 全量主机每小时平均 CPU 使用率
2. **内存使用率趋势**（折线） - 全量主机每小时平均内存使用率
3. **网络流量趋势**（折线） - 入流量 / 出流量（MB/s）对比
4. **磁盘利用率趋势**（折线） - 主机平均磁盘利用率随时间变化
5. **各机房主机分布**（饼图） - 按 `location1` 统计
6. **各负责人主机数**（饼图） - 按 `owner` 统计
7. **服务器型号分布**（饼图） - 按 `model` 统计
8. **磁盘利用率 TOP10**（柱状） - 磁盘利用率最高的主机
9. **各磁盘设备平均利用率**（柱状） - sda~sde 五块盘对比

### 实时动态区域
- **实时告警**：滚动/列表展示触发阈值的主机及其原因（CPU / 内存 / 磁盘 / 负载）
- **单主机趋势**：下拉选择主机，查看其 CPU / 负载 / 入出流量的小时级趋势
- **主机运行明细**：所有主机的 CPU / 内存 / 磁盘 / 负载实时快照表格

## 数据说明

| 文件 | 内容 | 入库表 |
| --- | --- | --- |
| `data/host_detail.dat` | 主机静态信息（hostid、hostname、负责人、型号、机房/机柜） | `hosts` |
| `data/mod_detail.dat` | 指标元数据（指标名、类型、描述、单位、标签） | `metric_meta` |
| `data/pref_tsar.dat` | 主机性能时序（CPU/内存/网络/负载/进程），168 时间点 × 20 主机 × 20 指标 | `ts_metrics` |
| `data/disk_tsar.dat` | 磁盘性能时序（各磁盘利用率/延迟/吞吐） | `ts_metrics` |

说明：

- 原始时间戳为毫秒级 epoch，导入时转换为 `DATETIME`。
- 性能与磁盘时序统一存入 `ts_metrics` 表，通过 `type` 字段区分（`pref` / `disk`）。
- `mod`（指标名）、`desc` 为 MySQL 保留字，建表与查询均用反引号转义。
- 全部数据真实来源于采样，并非随机生成的演示数据。

## 项目结构

前后端分离：后端为 Flask 服务，前端为独立的静态页面，原始数据在根目录 `data/` 下共享。

```text
dc-monitor-dashboard/
├─ backend/                       # 后端（Flask + PyMySQL）
│  ├─ app.py                      # Flask 服务：托管前端页面 + 13 个数据 API
│  ├─ data_importer.py            # 数据解析与入库脚本（建库建表 + 批量写入）
│  ├─ db_config.py                # MySQL 连接配置（host/port/user/password/db）
│  └─ requirements.txt            # 后端依赖
├─ frontend/                      # 前端（原生 HTML + ECharts）
│  ├─ index.html                  # 大屏页面（ECharts，单文件）
│  └─ static/
│     └─ echarts.min.js           # 本地内置的 ECharts 库
├─ data/                          # 原始数据（前后端共享）
│  ├─ host_detail.dat
│  ├─ mod_detail.dat
│  ├─ pref_tsar.dat
│  └─ disk_tsar.dat
└─ README.md
```

后端接口所在模块：`app.py`

- `index()`：返回大屏页面
- `api_overview()`：KPI 汇总
- `api_trend()` / `api_mem_trend()` / `api_net_trend()` / `api_disk_trend()`：各类趋势
- `api_disk_util_top()` / `api_disk_device()`：磁盘分析
- `api_location_dist()` / `api_owner_dist()` / `api_model_dist()`：分布统计
- `api_hosts()`：主机明细快照
- `api_alerts()`：实时告警
- `api_host_trend()`：单主机趋势

## 快速开始

### 1. 准备 MySQL
确保本地 MySQL 已启动，并知道 root 账号密码。连接配置在 `db_config.py`：

```python
DB_CONFIG = {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "root",
    "password": "root1234",
    "charset": "utf8mb4",
}
DB_NAME = "dc_monitor"
```

### 2. 安装依赖
```powershell
pip install flask pymysql
```

### 3. 导入数据到 MySQL（只需执行一次）
```powershell
cd "F:\大三小学期\7.8\dc-monitor-dashboard\backend"
python data_importer.py
```
脚本会自动建库 `dc_monitor`、建表并写入约 7.9 万条时序记录，可重复执行（会先 DROP 再重建）。

### 4. 启动大屏服务
```powershell
cd "F:\大三小学期\7.8\dc-monitor-dashboard\backend"
python app.py
```
终端显示 `Running on http://127.0.0.1:5000`，**保持窗口不要关闭**。

### 5. 打开大屏
浏览器地址栏访问：
```text
http://127.0.0.1:5000
```
（也可直接双击 `index.html` 打开，已兼容。）

## 常用命令

```bash
# 导入数据到 MySQL（建库建表 + 写入）
python data_importer.py

# 启动大屏后端服务
python app.py

# 查看数据库结构
mysql -u root -proot1234 -e "USE dc_monitor; SHOW TABLES;"

# 查看各表行数
mysql -u root -proot1234 -e "USE dc_monitor; SELECT 'hosts' t,COUNT(*) n FROM hosts UNION ALL SELECT 'metric_meta',COUNT(*) FROM metric_meta UNION ALL SELECT 'ts_metrics',COUNT(*) FROM ts_metrics;"
```

## 数据源说明

当前项目直接连接 MySQL，由 Flask 在请求时实时聚合查询，不存在独立“mock / api”切换。

若后续要切换为远程 API 或接入其它后端，只需修改 `db_config.py` 中的连接地址，或把 `app.py` 的 `query()` 替换为远程 HTTP 请求；前端 `index.html` 的 `BASE` 常量已指向 `http://127.0.0.1:5000`，改为对应地址即可平滑切换。

## 自定义修改

### 修改 MySQL 连接
编辑 `db_config.py` 的 `DB_CONFIG` / `DB_NAME`。

### 修改告警阈值
编辑 `app.py` 中 `query_alerts()` 的 `CPU_T / MEM_T / DISK_T / LOAD_T`。

### 修改刷新频率
编辑 `index.html` 末尾的 `setInterval(loadAll, 30000)`，单位毫秒。

### 修改主题配色
编辑 `index.html` 顶部 `<style>` 与图表 `color` 参数（主色 `#36cfff`、强调 `#ff7a59`、背景 `#060c1a` 等）。

### 调整大屏指标口径
- 内存使用率 = `mem_used / (mem_used + mem_free + mem_buff + mem_cache) × 100`
- 磁盘利用率 = `ts_metrics` 中 `tag='disk_util_percent'` 的均值
- 上述聚合逻辑集中在 `app.py` 各接口 SQL 中，可直接改写。

## 适合学习什么

- 原始监控数据（`.dat` 文本）的解析、清洗与建模入库。
- MySQL 表设计、批量写入与聚合查询（CASE WHEN 透视、按小时 GROUP BY）。
- Flask 提供静态页面与 JSON API 的基本结构。
- 前后端分离：前端通过 `fetch` 拉取接口、ECharts `option` 驱动渲染。
- 数据大屏的 KPI / 趋势 / 占比 / 排名 / 告警等常见可视化形态。
- 实时刷新、跨域（CORS）与本地化第三方库（离线可用）的工程处理。

## License

本项目用于课程作业与教学演示。
