"""数据中心运行监控大屏 - Flask 后端服务。

提供静态大屏页面 (index.html) 与 MySQL 数据查询 API。
运行：python app.py  ->  http://127.0.0.1:5000
"""

import os
import pymysql
from flask import Flask, Response, jsonify, request, after_this_request

from db_config import DB_CONFIG, DB_NAME

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(ROOT_DIR, "frontend")

app = Flask(__name__, static_folder=os.path.join(FRONTEND_DIR, "static"),
            static_url_path="/static")


@app.after_request
def add_cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return resp


def get_conn(dict_cursor=False):
    cs = pymysql.cursors.DictCursor if dict_cursor else pymysql.cursors.Cursor
    conn = pymysql.connect(db=DB_NAME, **DB_CONFIG, cursorclass=cs)
    return conn


def query(sql, args=None):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchall()
    finally:
        conn.close()


def query_dict(sql, args=None):
    conn = get_conn(dict_cursor=True)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchall()
    finally:
        conn.close()


def mem_pct(row):
    used = row.get("mem_used") or 0
    free = row.get("mem_free") or 0
    buff = row.get("mem_buff") or 0
    cache = row.get("mem_cache") or 0
    total = used + free + buff + cache
    return round(used / total * 100, 2) if total else None


def latest_pref_ts():
    return query("SELECT MAX(ts) FROM ts_metrics WHERE type='pref'")[0][0]


# ----------------------------- API -----------------------------
@app.route("/")
def index():
    with open(os.path.join(FRONTEND_DIR, "index.html"), "r", encoding="utf-8") as f:
        return Response(f.read(), mimetype="text/html")


@app.route("/api/overview")
def api_overview():
    ts = latest_pref_ts()
    snap = query_dict(
        """
        SELECT hostid,
            MAX(CASE WHEN `mod`='cpu_usage' THEN value END) cpu_usage,
            MAX(CASE WHEN `mod`='cpu_idle'  THEN value END) cpu_idle,
            MAX(CASE WHEN `mod`='load1'     THEN value END) load1,
            MAX(CASE WHEN `mod`='mem_used'  THEN value END) mem_used,
            MAX(CASE WHEN `mod`='mem_free'  THEN value END) mem_free,
            MAX(CASE WHEN `mod`='mem_buff'  THEN value END) mem_buff,
            MAX(CASE WHEN `mod`='mem_cache' THEN value END) mem_cache
        FROM ts_metrics WHERE type='pref' AND ts=%s GROUP BY hostid
        """, (ts,)
    )
    rows = []
    for h in snap:
        rows.append({"cpu_usage": h["cpu_usage"], "load1": h["load1"], "mem_pct": mem_pct(h)})
    n = len(rows) or 1
    avg_cpu = round(sum(r["cpu_usage"] or 0 for r in rows) / n, 2)
    avg_mem = round(sum(r["mem_pct"] or 0 for r in rows) / n, 2)
    avg_load = round(sum(r["load1"] or 0 for r in rows) / n, 2)

    disk = query(
        "SELECT AVG(value) FROM ts_metrics WHERE tag='disk_util_percent'"
    )[0][0]
    avg_disk = round(disk, 2) if disk is not None else None

    hosts = query("SELECT COUNT(*) FROM hosts")[0][0]
    alerts = query_alerts()
    return jsonify({
        "total_hosts": hosts,
        "avg_cpu": avg_cpu,
        "avg_mem": avg_mem,
        "avg_disk": avg_disk,
        "avg_load": avg_load,
        "alert_count": len(alerts),
        "latest_ts": str(ts),
    })


@app.route("/api/trend")
def api_trend():
    metric = request.args.get("metric", "cpu_usage")
    allowed = {"cpu_usage", "cpu_idle", "cpu_user", "cpu_sys", "cpu_wait",
               "load1", "load5", "load15", "net_in", "net_out"}
    if metric not in allowed:
        metric = "cpu_usage"
    rows = query(
        f"""
        SELECT DATE_FORMAT(ts,'%Y-%m-%d %H:00') hh, AVG(value)
        FROM ts_metrics WHERE type='pref' AND `mod`='{metric}'
        GROUP BY hh ORDER BY hh
        """
    )
    return jsonify({"metric": metric,
                    "x": [r[0] for r in rows],
                    "y": [round(r[1], 2) if r[1] is not None else None for r in rows]})


@app.route("/api/mem-trend")
def api_mem_trend():
    rows = query(
        """
        SELECT hh, AVG(mem_pct) FROM (
            SELECT DATE_FORMAT(ts,'%Y-%m-%d %H:00') hh, hostid,
                SUM(CASE WHEN `mod`='mem_used' THEN value END)/
                (SUM(CASE WHEN `mod`='mem_used' THEN value END)
               + SUM(CASE WHEN `mod`='mem_free' THEN value END)
               + SUM(CASE WHEN `mod`='mem_buff' THEN value END)
               + SUM(CASE WHEN `mod`='mem_cache' THEN value END)) mem_pct
            FROM ts_metrics WHERE type='pref'
            GROUP BY hh, hostid
        ) t GROUP BY hh ORDER BY hh
        """
    )
    return jsonify({"x": [r[0] for r in rows],
                    "y": [round(r[1] * 100, 2) if r[1] is not None else None for r in rows]})


@app.route("/api/net-trend")
def api_net_trend():
    inn = query(
        "SELECT DATE_FORMAT(ts,'%Y-%m-%d %H:00') hh, AVG(value) FROM ts_metrics "
        "WHERE type='pref' AND `mod`='net_in' GROUP BY hh ORDER BY hh")
    out = query(
        "SELECT DATE_FORMAT(ts,'%Y-%m-%d %H:00') hh, AVG(value) FROM ts_metrics "
        "WHERE type='pref' AND `mod`='net_out' GROUP BY hh ORDER BY hh")
    return jsonify({
        "x": [r[0] for r in inn],
        "net_in": [round(r[1], 2) for r in inn],
        "net_out": [round(r[1], 2) for r in out],
    })


@app.route("/api/disk-trend")
def api_disk_trend():
    rows = query(
        """
        SELECT hh, AVG(d) FROM (
            SELECT DATE_FORMAT(ts,'%Y-%m-%d %H:00') hh, hostid, AVG(value) d
            FROM ts_metrics WHERE tag='disk_util_percent'
            GROUP BY hh, hostid
        ) t GROUP BY hh ORDER BY hh
        """
    )
    return jsonify({"x": [r[0] for r in rows],
                    "y": [round(r[1], 2) if r[1] is not None else None for r in rows]})


@app.route("/api/disk-util-top")
def api_disk_util_top():
    limit = int(request.args.get("limit", 10))
    rows = query(
        "SELECT hostid, AVG(value) util FROM ts_metrics WHERE tag='disk_util_percent' "
        "GROUP BY hostid ORDER BY util DESC LIMIT %s", (limit,)
    )
    return jsonify({
        "hosts": [r[0] for r in rows],
        "util": [round(r[1], 2) for r in rows],
    })


@app.route("/api/disk-device")
def api_disk_device():
    rows = query(
        "SELECT SUBSTRING(`mod`,1,3) dev, AVG(value) util FROM ts_metrics "
        "WHERE `mod` LIKE '%_util' GROUP BY dev ORDER BY dev"
    )
    return jsonify({"devices": [r[0] for r in rows],
                    "util": [round(r[1], 2) for r in rows]})


@app.route("/api/location-dist")
def api_location_dist():
    rows = query("SELECT location1, COUNT(*) FROM hosts GROUP BY location1 ORDER BY 2 DESC")
    return jsonify({"names": [r[0] for r in rows], "values": [r[1] for r in rows]})


@app.route("/api/owner-dist")
def api_owner_dist():
    rows = query("SELECT owner, COUNT(*) FROM hosts GROUP BY owner ORDER BY 2 DESC")
    return jsonify({"names": [r[0] for r in rows], "values": [r[1] for r in rows]})


@app.route("/api/model-dist")
def api_model_dist():
    rows = query("SELECT model, COUNT(*) FROM hosts GROUP BY model ORDER BY 2 DESC")
    return jsonify({"names": [r[0] for r in rows], "values": [r[1] for r in rows]})


@app.route("/api/hosts")
def api_hosts():
    ts = latest_pref_ts()
    snap = query_dict(
        """
        SELECT hostid,
            MAX(CASE WHEN `mod`='cpu_usage' THEN value END) cpu_usage,
            MAX(CASE WHEN `mod`='load1'     THEN value END) load1,
            MAX(CASE WHEN `mod`='mem_used'  THEN value END) mem_used,
            MAX(CASE WHEN `mod`='mem_free'  THEN value END) mem_free,
            MAX(CASE WHEN `mod`='mem_buff'  THEN value END) mem_buff,
            MAX(CASE WHEN `mod`='mem_cache' THEN value END) mem_cache,
            MAX(CASE WHEN `mod`='net_in'    THEN value END) net_in,
            MAX(CASE WHEN `mod`='net_out'   THEN value END) net_out
        FROM ts_metrics WHERE type='pref' AND ts=%s GROUP BY hostid
        """, (ts,)
    )
    disk = query("SELECT hostid, AVG(value) FROM ts_metrics WHERE tag='disk_util_percent' GROUP BY hostid")
    disk_map = {r[0]: round(r[1], 2) for r in disk}
    hosts = query("SELECT hostid, hostname, owner, model, location1, location2 FROM hosts")
    meta = {r[0]: r for r in hosts}
    out = []
    for h in snap:
        hid = h["hostid"]
        m = meta.get(hid, (hid, hid, "", "", "", ""))
        out.append({
            "hostid": hid,
            "hostname": m[1],
            "owner": m[2],
            "model": m[3],
            "location1": m[4],
            "location2": m[5],
            "cpu_usage": round(h["cpu_usage"], 2) if h["cpu_usage"] is not None else None,
            "load1": round(h["load1"], 2) if h["load1"] is not None else None,
            "mem_pct": mem_pct(h),
            "disk_util": disk_map.get(hid),
            "net_in": round(h["net_in"], 2) if h["net_in"] is not None else None,
            "net_out": round(h["net_out"], 2) if h["net_out"] is not None else None,
        })
    return jsonify(out)


@app.route("/api/alerts")
def api_alerts_route():
    return jsonify(query_alerts())


def query_alerts():
    ts = latest_pref_ts()
    snap = query_dict(
        """
        SELECT hostid,
            MAX(CASE WHEN `mod`='cpu_usage' THEN value END) cpu_usage,
            MAX(CASE WHEN `mod`='load1'     THEN value END) load1,
            MAX(CASE WHEN `mod`='mem_used'  THEN value END) mem_used,
            MAX(CASE WHEN `mod`='mem_free'  THEN value END) mem_free,
            MAX(CASE WHEN `mod`='mem_buff'  THEN value END) mem_buff,
            MAX(CASE WHEN `mod`='mem_cache' THEN value END) mem_cache
        FROM ts_metrics WHERE type='pref' AND ts=%s GROUP BY hostid
        """, (ts,)
    )
    disk = query("SELECT hostid, AVG(value) FROM ts_metrics WHERE tag='disk_util_percent' GROUP BY hostid")
    disk_map = {r[0]: r[1] for r in disk}
    hosts = query("SELECT hostid, hostname, owner, location1 FROM hosts")
    meta = {r[0]: r for r in hosts}

    CPU_T, MEM_T, DISK_T, LOAD_T = 80, 85, 85, 20
    alerts = []
    for h in snap:
        hid = h["hostid"]
        mp = mem_pct(h) or 0
        cpu = h["cpu_usage"] or 0
        load = h["load1"] or 0
        dutil = disk_map.get(hid) or 0
        m = meta.get(hid, (hid, hid, "", ""))
        reasons = []
        if cpu >= CPU_T:
            reasons.append(f"CPU {cpu:.1f}%")
        if mp >= MEM_T:
            reasons.append(f"内存 {mp:.1f}%")
        if dutil >= DISK_T:
            reasons.append(f"磁盘 {dutil:.1f}%")
        if load >= LOAD_T:
            reasons.append(f"负载 {load:.1f}")
        if reasons:
            level = "严重" if (cpu >= 90 or mp >= 95 or dutil >= 95) else "警告"
            alerts.append({
                "hostid": hid,
                "hostname": m[1],
                "location": m[3],
                "level": level,
                "reasons": reasons,
                "text": "，".join(reasons),
            })
    alerts.sort(key=lambda a: 0 if a["level"] == "严重" else 1)
    return alerts


@app.route("/api/host-trend")
def api_host_trend():
    hid = request.args.get("host", "")
    if not hid or not hid.replace("-", "").isalnum():
        return jsonify({})
    rows = query(
        f"""
        SELECT DATE_FORMAT(ts,'%Y-%m-%d %H:00') hh,
            AVG(CASE WHEN `mod`='cpu_usage' THEN value END) cpu,
            AVG(CASE WHEN `mod`='load1'     THEN value END) load1,
            AVG(CASE WHEN `mod`='net_in'    THEN value END) net_in,
            AVG(CASE WHEN `mod`='net_out'   THEN value END) net_out
        FROM ts_metrics WHERE type='pref' AND hostid='{hid}'
        GROUP BY hh ORDER BY hh
        """
    )
    out = {"x": [], "cpu": [], "load1": [], "net_in": [], "net_out": []}
    for r in rows:
        out["x"].append(r[0])
        out["cpu"].append(round(r[1], 2) if r[1] is not None else None)
        out["load1"].append(round(r[2], 2) if r[2] is not None else None)
        out["net_in"].append(round(r[3], 2) if r[3] is not None else None)
        out["net_out"].append(round(r[4], 2) if r[4] is not None else None)
    return jsonify(out)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
