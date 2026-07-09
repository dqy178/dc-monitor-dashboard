"""MySQL 连接配置（供 app.py 使用）。

密码优先读取环境变量 MYSQL_PASSWORD，未设置时回退到本地默认值，
便于直接运行；公开仓库请勿在代码中硬编码真实密码。
"""

import os

DB_CONFIG = {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "root",
    "password": os.environ.get("MYSQL_PASSWORD", "root1234"),
    "charset": "utf8mb4",
}

DB_NAME = "dc_monitor"
