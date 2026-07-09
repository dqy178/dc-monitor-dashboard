"""数据中心运行监控大屏 - 数据导入脚本。

解析 data 目录下的原始数据文件，加工处理后写入 MySQL 数据库。

数据文件说明：
  host_detail.dat  主机静态信息：hostid, hostname, owner, model, location1, location2
  mod_detail.dat   指标元数据：  mod, type, desc, unit, tag
  pref_tsar.dat    主机性能时序： ts, hostid, type, mod, value, tag  (CPU/内存/网络/负载/进程)
  disk_tsar.dat    磁盘性能时序： ts, hostid, type, mod, value, tag  (磁盘利用率/延迟/吞吐)

运行：
  python data_importer.py
"""

import os
import pymysql

# ------------------------- MySQL 连接配置 -------------------------
DB_CONFIG = {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "root",
    "password": "root1234",
    "charset": "utf8mb4",
}

DB_NAME = "dc_monitor"
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, "data")


def _read_tsv(path):
    """读取以制表符分隔的数据文件，返回 (表头, 数据行列表)。"""
    with open(path, "r", encoding="utf-8") as f:
        lines = [ln.rstrip("\n") for ln in f if ln.strip() != ""]
    header = lines[0].split("\t")
    rows = [ln.split("\t") for ln in lines[1:]]
    return header, rows


def _epoch_ms_to_dt(epoch_ms):
    from datetime import datetime
    return datetime.fromtimestamp(int(epoch_ms) / 1000.0).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


def create_schema(conn):
    with conn.cursor() as cur:
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` "
                    f"DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci")
        cur.execute(f"USE `{DB_NAME}`")

        cur.execute("DROP TABLE IF EXISTS hosts")
        cur.execute("""
            CREATE TABLE hosts (
                hostid    VARCHAR(32)  NOT NULL,
                hostname  VARCHAR(128) NOT NULL,
                owner     VARCHAR(64),
                model     VARCHAR(64),
                location1 VARCHAR(64),
                location2 VARCHAR(64),
                PRIMARY KEY (hostid)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        cur.execute("DROP TABLE IF EXISTS metric_meta")
        cur.execute("""
            CREATE TABLE metric_meta (
                `mod`  VARCHAR(64) NOT NULL,
                type   VARCHAR(32),
                `desc` VARCHAR(128),
                unit   VARCHAR(32),
                tag    VARCHAR(64),
                PRIMARY KEY (`mod`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        cur.execute("DROP TABLE IF EXISTS ts_metrics")
        cur.execute("""
            CREATE TABLE ts_metrics (
                id      BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                ts      DATETIME     NOT NULL,
                hostid  VARCHAR(32)  NOT NULL,
                type    VARCHAR(32)  NOT NULL,
                `mod`   VARCHAR(64)  NOT NULL,
                value   DOUBLE,
                tag     VARCHAR(64),
                PRIMARY KEY (id),
                INDEX idx_host_ts (hostid, ts),
                INDEX idx_mod_ts (`mod`, ts),
                INDEX idx_type (type)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
    conn.commit()


def load_hosts(conn):
    path = os.path.join(DATA_DIR, "host_detail.dat")
    header, rows = _read_tsv(path)
    cols = ["hostid", "hostname", "owner", "model", "location1", "location2"]
    data = [(r[0], r[1], r[2], r[3], r[4], r[5]) for r in rows]
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO hosts (hostid, hostname, owner, model, location1, location2) "
            "VALUES (%s,%s,%s,%s,%s,%s)", data)
    conn.commit()
    return len(data)


def load_metric_meta(conn):
    path = os.path.join(DATA_DIR, "mod_detail.dat")
    header, rows = _read_tsv(path)
    cols = ["mod", "type", "desc", "unit", "tag"]
    data = [(r[0], r[1], r[2], r[3], r[4]) for r in rows]
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO metric_meta (`mod`, type, `desc`, unit, tag) "
            "VALUES (%s,%s,%s,%s,%s)", data)
    conn.commit()
    return len(data)


def load_timeseries(conn, filename, chunk=5000):
    path = os.path.join(DATA_DIR, filename)
    header, rows = _read_tsv(path)
    total = 0
    with conn.cursor() as cur:
        buf = []
        for r in rows:
            ts = _epoch_ms_to_dt(r[0])
            buf.append((ts, r[1], r[2], r[3], _to_float(r[4]), r[5]))
            if len(buf) >= chunk:
                cur.executemany(
                    "INSERT INTO ts_metrics (ts, hostid, type, `mod`, value, tag) "
                    "VALUES (%s,%s,%s,%s,%s,%s)", buf)
                total += len(buf)
                buf.clear()
        if buf:
            cur.executemany(
                "INSERT INTO ts_metrics (ts, hostid, type, `mod`, value, tag) "
                "VALUES (%s,%s,%s,%s,%s,%s)", buf)
            total += len(buf)
    conn.commit()
    return total


def _to_float(v):
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def main():
    conn = pymysql.connect(**DB_CONFIG)
    try:
        print("==> 创建数据库与表结构 ...")
        create_schema(conn)

        print("==> 导入主机静态信息 host_detail.dat ...")
        n_hosts = load_hosts(conn)
        print(f"    主机记录: {n_hosts}")

        print("==> 导入指标元数据 mod_detail.dat ...")
        n_meta = load_metric_meta(conn)
        print(f"    指标元数据: {n_meta}")

        print("==> 导入性能时序 pref_tsar.dat ...")
        n_pref = load_timeseries(conn, "pref_tsar.dat")
        print(f"    性能时序: {n_pref}")

        print("==> 导入磁盘时序 disk_tsar.dat ...")
        n_disk = load_timeseries(conn, "disk_tsar.dat")
        print(f"    磁盘时序: {n_disk}")

        with conn.cursor() as cur:
            cur.execute(f"USE `{DB_NAME}`")
            cur.execute("SELECT COUNT(*) FROM ts_metrics")
            total = cur.fetchone()[0]
        print(f"\n完成。数据库 {DB_NAME} 中时序指标总数: {total}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
