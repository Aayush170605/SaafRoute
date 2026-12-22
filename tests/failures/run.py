"""Breaks SaafRoute on purpose while people ask for routes, and writes down what happens (CP-21).

    ./start.sh failures                   everything, about 20 minutes. Needs ./start.sh cluster first
    ./start.sh failures delete kafka      only these

For each test, k6 asks for 50 random routes a second through the gateway, from before the break until after the repair.
A second program asks for one fixed route twice a second, and notes the version and age of the road costs in the answer.
The results go to load/results/failures.json and .md, also when a test fails. Everything is repaired at the end.
"""
import datetime as dt
import json
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "load" / "results"
WEB = "http://localhost:8000"
TRIP = {"start": {"lat": 13.1007, "lon": 77.5963}, "end": {"lat": 13.0484, "lon": 77.6207}, "traffic": "usual"}     # Yelahanka to Manyata
RATE = 50                   # requests a second
OFF_MINUTES = 10            # how long the environment service stays away


def until(what, seconds, why):
    ends = time.monotonic() + seconds
    while time.monotonic() < ends:
        if (found := what()):
            return found
        time.sleep(0.5)
    raise TimeoutError(f"{why} took more than {seconds} seconds")


class Cluster:
    """What the tests may do to Kubernetes. Every command names our own cluster, so it can't touch another one."""
    def kube(self, *words, seconds=180):
        done = subprocess.run(["kubectl", "--context", "kind-saafroute", "--namespace", "saafroute", *words], capture_output=True, text=True, timeout=seconds)
        if done.returncode:
            raise RuntimeError(f"kubectl {' '.join(words[:3])}: {done.stderr.strip()}")
        return done.stdout.strip()

    def settle(self, name):
        self.kube("rollout", "status", f"deployment/{name}", "--timeout=170s")

    def change(self, **settings):
        """Change settings of our Helm chart, and wait until every copy uses them."""
        words = [w for name, value in settings.items() for w in ("--set", f"{name.replace('__', '.')}={value}")]
        done = subprocess.run(["helm", "upgrade", "saafroute", "deploy/helm/saafroute", "--kube-context", "kind-saafroute", "--namespace", "saafroute",
                               "--reuse-values", *words], cwd=ROOT, capture_output=True, text=True, timeout=180)
        if done.returncode:
            raise RuntimeError(f"helm: {done.stderr.strip()}")
        for name in ("gateway", "recommendation"):
            self.settle(name)

    def routing_copies(self):
        """The names of the copies that are ready and not on their way out."""
        pods = json.loads(self.kube("get", "pods", "-l", "app=routing", "-o", "json"))["items"]
        return [p["metadata"]["name"] for p in pods if "deletionTimestamp" not in p["metadata"]
                and any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", []))]

    def delete_routing(self, name, hard):
        self.kube("delete", "pod", name, "--wait=false", *(["--grace-period=0", "--force"] if hard else []))

    def replace_routing(self):
        self.kube("rollout", "restart", "deployment/routing")
        self.settle("routing")

    def hourly_fetch(self, on):
        self.kube("patch", "cronjob", "environment-fetch", "-p", json.dumps({"spec": {"suspend": not on}}))

    def environment(self, on):
        self.kube("scale", "deployment/environment", "deployment/environment-worker", f"--replicas={int(on)}")
        for name in ("environment", "environment-worker"):
            if on:
                self.settle(name)
            else:
                self.kube("wait", "--for=delete", "pod", "-l", f"app={name}", "--timeout=60s")

    def kafka(self, on):
        self.kube("scale", "statefulset/kafka", f"--replicas={int(on)}")
        if on:
            self.kube("rollout", "status", "statefulset/kafka", "--timeout=170s")
        else:
            self.kube("wait", "--for=delete", "pod", "-l", "app=kafka", "--timeout=90s")

    def announce_again(self):
        """Announce the newest air reading once more, as if it had just come in. That makes new road costs."""
        self.kube("exec", "deployment/environment", "--", "python", "-m", "services.environment.fetch", "--again")

    def repeat(self, topic, times):
        self.kube("exec", "deployment/environment-worker", "--", "python", "-m", "services.shared.repeat", topic, str(times))


class People:
    """k6, asking for routes until we stop it."""
    def __init__(self, name, users=None):
        self.out, self.log = RESULTS / f"failures-{name}.json", open(RESULTS / f"failures-{name}.log", "w")
        self.out.unlink(missing_ok=True)
        how = ["-e", f"USERS={users}"] if users else ["-e", f"RATE={RATE}"]
        self.began = time.monotonic()
        self.k6 = subprocess.Popen(["k6", "run", "--quiet", *how, "-e", f"OUT={self.out}", "-e", f"WEB={WEB}", "load/gateway.js"], cwd=ROOT,
                                   stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)

    def stop(self):
        took = time.monotonic() - self.began
        if self.k6.poll() is None:
            self.k6.send_signal(signal.SIGINT)      # it finishes its requests and writes the results
        self.k6.wait(60)
        self.log.close()
        seen = json.loads(self.out.read_text())["metrics"]
        times, checks = seen["http_req_duration"]["values"], seen["checks"]["values"]
        return {"seconds": round(took), "requests": checks["passes"] + checks["fails"], "failed": checks["fails"],
                "not_sent": seen.get("dropped_iterations", {"values": {"count": 0}})["values"]["count"],
                "a_second": round((checks["passes"] + checks["fails"]) / took, 1),
                **{name: round(times[key], 1) for name, key in (("p50_ms", "med"), ("p95_ms", "p(95)"), ("p99_ms", "p(99)"), ("slowest_ms", "max"))}}


class Watcher(threading.Thread):
    """Asks for the same route twice a second, and remembers what the answer says about its road costs."""
    def __init__(self):
        super().__init__(daemon=True)
        self.seen, self.finished = [], threading.Event()
        self.start()

    def run(self):
        web = requests.Session()
        while not self.finished.wait(0.5):
            try:
                reply = web.post(f"{WEB}/api/routes", json=TRIP, timeout=10)
                self.seen.append((time.time(), reply.json()["data"] if reply.ok else None))
            except (requests.RequestException, ValueError, KeyError):
                self.seen.append((time.time(), None))

    def last(self):
        return next((data for _, data in reversed(self.seen) if data), None)

    def seconds_until_used(self):
        """From the moment the newest road costs were made until somebody got a route with them. Exact to half a second."""
        when, data = next((when, data) for when, data in self.seen if data and data["costs_version"] == self.last()["costs_version"])
        return round(when - dt.datetime.fromisoformat(data["costs_made"]).timestamp(), 1)

    def version(self):
        data = self.last()
        return data and int(data["costs_version"])


def version_now(watcher):
    began = len(watcher.seen)
    until(lambda: len(watcher.seen) > began + 1, 20, "an answer")
    return watcher.version()


# --- The tests. Each gets the cluster and the watcher, breaks something and repairs it.
#     Each gives back what was seen, and a list of (what must be true, is it true). ---
def speed(c, w):
    """Nothing is broken: the normal speed"""
    time.sleep(60)
    return {}, []


def update(c, w):
    """New road costs arrive while people ask for routes"""
    before = version_now(w)
    c.announce_again()
    until(lambda: w.version() != before, 60, "using the new costs")
    time.sleep(10)
    return {"seconds_from_made_to_used": w.seconds_until_used()}, [("the version went up", w.version() > before)]


def gone(hard):
    def test(c, w):
        before = c.routing_copies()
        c.delete_routing(before[0], hard)
        began = time.monotonic()
        until(lambda: len(now := c.routing_copies()) >= len(before) and before[0] not in now, 120, "a new copy")
        took = time.monotonic() - began
        time.sleep(10)
        return {"copies": len(before), "seconds_until_replaced": round(took, 1)}, []
    return test


def rollout(c, w):
    """Every copy of routing is replaced by a new one"""
    before = c.routing_copies()
    began = time.monotonic()
    c.replace_routing()
    took = time.monotonic() - began
    time.sleep(10)
    return {"copies": len(before), "seconds": round(took)}, [("every copy is a new one", not set(before) & set(c.routing_copies()))]


def environment(c, w):
    """The environment service is away for ten minutes"""
    before = w.last()
    c.environment(on=False)
    began, first_old = time.monotonic(), None
    try:
        places = requests.get(f"{WEB}/api/places", params={"q": "hebbal"}, timeout=10).status_code
        while time.monotonic() - began < OFF_MINUTES * 60:
            if first_old is None and w.last()["old"]:
                first_old = round((time.monotonic() - began) / 60, 1)
            time.sleep(1)
        during = w.last()
    finally:
        c.environment(on=True)
    until(lambda: w.version() > int(before["costs_version"]), 120, "new costs after it came back")
    return ({"minutes_away": OFF_MINUTES, "marked_older_after_minutes": first_old, "place_search_meanwhile": places},
            [("not marked as older at the start", not before["old"]), ("marked as older data in the end", during["old"]),
             ("the same road costs all the time", during["costs_version"] == before["costs_version"])])


def kafka(c, w):
    """Kafka stops. News arrives meanwhile. Then Kafka starts again"""
    before = version_now(w)
    c.kafka(on=False)
    try:
        c.announce_again()
        time.sleep(20)
        during = version_now(w)
    finally:
        c.kafka(on=True)
    began = time.monotonic()
    until(lambda: w.version() > before, 180, "catching up")
    took = time.monotonic() - began
    time.sleep(5)
    return {"seconds_until_caught_up": round(took, 1)}, [("the news waited while Kafka was away", during == before), ("it arrived afterwards", w.version() > before)]


def restart(c, w):
    """Routing restarts while the environment service is away"""
    before = version_now(w)
    c.environment(on=False)
    try:
        c.replace_routing()
        time.sleep(5)
        after = version_now(w)
    finally:
        c.environment(on=True)
    until(lambda: w.version() > before, 120, "new costs after it came back")
    return {}, [("the new copies got the last costs from Redis", after == before)]


def twice(c, w):
    """The same message arrives three times"""
    before = version_now(w)
    c.announce_again()
    until(lambda: w.version() > before, 60, "the first one")
    after = version_now(w)
    c.repeat("air.readings", 2)
    c.repeat("roads.costs", 2)
    time.sleep(20)
    return {}, [("the first one made new costs", after > before), ("the others changed nothing", version_now(w) == after)]


def busiest(c, w):
    """Nothing is broken: 20 people who ask again as soon as they have an answer"""
    time.sleep(45)
    return {}, []


gone_gently, gone_hard = gone(hard=False), gone(hard=True)
gone_gently.__doc__, gone_hard.__doc__ = "One copy of routing is deleted", "One copy of routing is killed at once, without time to finish"
TESTS = {"speed": speed, "busiest": busiest, "update": update, "delete": gone_gently, "kill": gone_hard, "rollout": rollout, "kafka": kafka,
         "restart": restart, "twice": twice, "environment": environment}


def prepare(c, name):
    """The age at which data counts as old is 3 hours. For the test, make it a few minutes more than the age right now."""
    if name != "environment":
        return
    data = requests.post(f"{WEB}/api/routes", json=TRIP, timeout=20).json()["data"]
    if not data["pm25_time"]:
        raise RuntimeError("there is no air reading yet, so its age can't be tested")
    age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(data["pm25_time"])).total_seconds() / 60
    c.change(recommendation__oldAfterMinutes=int(age + OFF_MINUTES / 2) + 1)


def one(c, name):
    test = TESTS[name]
    print(f"\n{test.__doc__} ({name})", flush=True)
    result = {"test": name, "what": test.__doc__, "at": dt.datetime.now().astimezone().isoformat(timespec="seconds")}
    checks, people, watcher = [], None, None
    try:
        prepare(c, name)
        watcher, people = Watcher(), People(name, users=20 if name == "busiest" else None)
        time.sleep(10)                              # first some normal seconds
        seen, checks = test(c, watcher)
        result |= seen
    except Exception as problem:                    # write it down and go on: a failed test is a result too
        checks = [*checks, (f"it finished: {type(problem).__name__}: {problem}", False)]
    finally:
        if watcher:
            watcher.finished.set()
        if people:
            result |= people.stop()
    checks.append(("no request failed", result.get("failed") == 0))
    result["checks"] = {text: bool(fine) for text, fine in checks}
    for text, fine in checks:
        print(f"  {'ok' if fine else 'NOT OK'}: {text}")
    print("  " + ", ".join(f"{k} {v}" for k, v in result.items() if k not in ("test", "what", "at", "checks")), flush=True)
    return result


def table(results):
    lines = ["| Test | Requests | Failed | p95 | Slowest | Seen | As it should be |", "|---|---|---|---|---|---|---|"]
    known = {"test", "what", "at", "checks", "requests", "failed", "p50_ms", "p95_ms", "p99_ms", "slowest_ms", "not_sent", "a_second", "seconds"}
    for r in results:
        seen = "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in r.items() if k not in known)
        wrong = [text for text, fine in r["checks"].items() if not fine]
        lines.append(f"| {r['what']} | {r.get('requests', 0):,} ({r.get('a_second', 0)} a second) | {r.get('failed', '?')} | {r.get('p95_ms', '?')} ms | "
                     f"{r.get('slowest_ms', '?')} ms | {seen} | {'yes' if not wrong else 'NO: ' + '; '.join(wrong)} |")
    return "\n".join(lines) + "\n"


def main(c, names):
    if unknown := set(names) - set(TESTS):
        sys.exit(f"Unknown: {', '.join(sorted(unknown))}. Choose from: {', '.join(TESTS)}")
    if not shutil.which("k6"):
        sys.exit("k6 is missing. Run: brew install k6")
    RESULTS.mkdir(parents=True, exist_ok=True)
    results = []
    try:
        c.hourly_fetch(on=False)                    # a real new reading in the middle of a test would confuse it
        c.change(gateway__perMinute=1_000_000)      # k6 is one visitor, and normally one visitor gets 60 requests a minute
        until(lambda: len(c.routing_copies()) >= 3, 120, "three copies of routing")
        for name in names or TESTS:
            results.append(one(c, name))
    finally:
        print("\nPutting the normal settings back", flush=True)
        c.change(gateway__perMinute=60, recommendation__oldAfterMinutes=180)
        c.hourly_fetch(on=True)
        (RESULTS / "failures.json").write_text(json.dumps(results, indent=1) + "\n")
        (RESULTS / "failures.md").write_text(table(results))
    print("\n" + table(results))
    print("Saved in load/results/failures.json and failures.md")
    return 0 if all(all(r["checks"].values()) for r in results) else 1


if __name__ == "__main__":
    sys.exit(main(Cluster(), sys.argv[1:]))
