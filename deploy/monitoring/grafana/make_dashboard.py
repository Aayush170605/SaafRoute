"""Writes saafroute.json, the Grafana page. Run it after changing something here:

    .venv/bin/python deploy/monitoring/grafana/make_dashboard.py

A page has hundreds of lines of JSON. This list is what they say, short enough to read and explain.
"""
import json
from pathlib import Path

GATEWAY = 'job="gateway", http_route=~".*/api/.*"'
TIMES = f"http_server_request_duration_seconds_bucket{{{GATEWAY}}}"
COUNT = "http_server_request_duration_seconds_count"


def p95(series, by="le"):
    return f"histogram_quantile(0.95, sum by ({by}) (rate({series}[1m])))"


# title, kind, width out of 24, unit, what it means, [(name in the legend, question to Prometheus)]
PANELS = [
    ("Requests a second", "stat", 4, "reqps", "Through the gateway, over the last minute.",
     [("", f"sum(rate({COUNT}{{{GATEWAY}}}[1m]))")]),
    ("Failed requests", "stat", 4, "percentunit", "Answers with an error of ours (500 and up).",
     [("", f'(sum(rate({COUNT}{{{GATEWAY}, http_response_status_code=~"5.."}}[1m])) or vector(0)) / sum(rate({COUNT}{{{GATEWAY}}}[1m]))')]),
    ("p95 of a route search", "stat", 4, "s", "95 of 100 searches are faster than this, measured at the gateway.",
     [("", p95('http_server_request_duration_seconds_bucket{job="gateway", http_route="POST /api/routes"}'))]),
    ("Age of the air reading", "stat", 4, "s", "Since the station measured it. The page says \"older data\" after 3 hours.",
     [("", "max(saafroute_air_age_seconds)")]),
    ("From news to use", "stat", 4, "s", "How long after \"new costs are ready\" the slowest routing copy used them. This includes the wait for Kafka.",
     [("", "max(saafroute_costs_delay_seconds)")]),
    ("News waiting for Kafka", "stat", 4, "none", "Saved in the database and not sent yet. It grows while Kafka is down.",
     [("", "max(saafroute_news_waiting)")]),
    ("Requests a second, by call", "timeseries", 12, "reqps", "",
     [("{{http_route}}", f"sum by (http_route) (rate({COUNT}{{{GATEWAY}}}[1m]))")]),
    ("Failed requests a second", "timeseries", 12, "reqps", "Empty is good.",
     [("{{http_route}} {{http_response_status_code}}", f'sum by (http_route, http_response_status_code) (rate({COUNT}{{{GATEWAY}, http_response_status_code=~"5.."}}[1m]))')]),
    ("p95 at each step of a route search", "timeseries", 12, "s", "Each line includes the ones below it.",
     [("gateway", p95('http_server_request_duration_seconds_bucket{job="gateway", http_route="POST /api/routes"}')),
      ("recommendation", p95('http_server_request_duration_seconds_bucket{job="recommendation", http_route="/routes"}')),
      ("routing", p95("rpc_server_duration_seconds_bucket"))]),
    ("Requests a second, by copy of routing", "timeseries", 12, "reqps", "The copies should share the work evenly.",
     [("{{instance}}", "sum by (instance) (rate(rpc_server_duration_seconds_count[1m]))")]),
    ("Road cost version, by copy of routing", "timeseries", 12, "none", "A step up is an update. All copies should step together.",
     [("{{instance}}", "saafroute_costs_version")]),
    ("p95 of each call", "timeseries", 12, "s", "", [("{{http_route}}", p95(TIMES, "le, http_route"))]),
]


def panel(number, title, kind, width, unit, meaning, asks, x, y):
    numbers = {"type": "prometheus", "uid": "numbers"}
    look = {"stat": {"reduceOptions": {"calcs": ["lastNotNull"]}, "graphMode": "area", "colorMode": "none"},
            "timeseries": {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi", "sort": "desc"}}}
    return {"id": number, "title": title, "type": kind, "description": meaning, "datasource": numbers, "options": look[kind],
            "gridPos": {"x": x, "y": y, "w": width, "h": 4 if kind == "stat" else 8},
            "fieldConfig": {"defaults": {"unit": unit, "noValue": "none yet", "custom": {} if kind == "stat" else {"lineWidth": 2, "fillOpacity": 0}}, "overrides": []},
            "targets": [{"refId": chr(65 + i), "expr": ask, "legendFormat": name, "datasource": numbers} for i, (name, ask) in enumerate(asks)]}


def make():
    placed, x, y, row = [], 0, 0, 0
    for i, (title, kind, width, *rest) in enumerate(PANELS, 1):
        if x + width > 24:
            x, y = 0, y + row
        placed.append(panel(i, title, kind, width, *rest, x, y))
        x, row = x + width, placed[-1]["gridPos"]["h"]
    slow = {"type": "jaeger", "uid": "requests"}
    placed.append({"id": 99, "title": "The latest route searches. Click one to see its steps", "type": "table", "datasource": slow,
                   "gridPos": {"x": 0, "y": y + row, "w": 24, "h": 10}, "options": {}, "fieldConfig": {"defaults": {}, "overrides": []},
                   "targets": [{"refId": "A", "datasource": slow, "queryType": "search", "service": "gateway", "operation": "POST /api/routes", "limit": 20}]})
    return {"uid": "saafroute", "title": "SaafRoute", "schemaVersion": 42, "version": 1, "editable": True, "refresh": "10s", "timezone": "browser",
            "time": {"from": "now-15m", "to": "now"}, "panels": placed}


if __name__ == "__main__":
    Path(__file__).with_name("saafroute.json").write_text(json.dumps(make(), indent=1) + "\n")
