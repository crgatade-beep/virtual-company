#!/usr/bin/env python3
"""Live shop map: CCTV person detection -> anonymous dots on a 2D map.

Runs on one always-on PC in the shop, on the same network as the NVR.
Nothing is recorded: each frame is read, people are detected, only their
map position (x, y in metres) is kept in memory. No faces, no names, no video
leaves the PC.

  python shop/tracker.py --mock                 # no cameras, fake people (test the page)
  python shop/tracker.py --nvr 192.168.1.64     # live, asks the NVR password once
  python shop/tracker.py --nvr 192.168.1.64 --snapshot   # save 1 frame per camera, then exit

Then open http://localhost:8765/shop.html

The NVR user/password come from VC_NVR_USER / VC_NVR_PASS or a prompt.
They are never written to disk.
Live mode needs: pip install -r shop/requirements.txt
"""
from __future__ import annotations

import argparse
import getpass
import json
import math
import os
import random
import threading
import time
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SHOP = ROOT / "shop"
MERGE_M = 0.9      # detections from 2 cameras closer than this = same person
MATCH_M = 1.5      # max move between updates to keep the same dot id

STATE = {"mode": "starting", "t": 0, "people": [], "zones": {}, "cams": {}}
LOCK = threading.Lock()


# ---------------------------------------------------------------- map helpers
def normalize(m: dict) -> dict:
    """One-floor maps (width/depth/zones/items at the top) become a 1-floor list."""
    if "floors" not in m:
        m["floors"] = [{"id": "f1", "name": "Floor", "width": m["width"], "depth": m["depth"],
                        "zones": m.get("zones", []), "items": m.get("items", [])}]
    first = m["floors"][0]["id"]
    for c in m["cameras"]:
        c.setdefault("floor", first)
    return m


def load_map(path: str | None = None) -> dict:
    for p in ([Path(path)] if path else [SHOP / "map.json", SHOP / "map.example.json"]):
        if p.exists():
            return normalize(json.loads(p.read_text(encoding="utf-8")))
    raise SystemExit("no shop/map.json or shop/map.example.json")


def floor_of(m: dict, fid: str) -> dict:
    return next(f for f in m["floors"] if f["id"] == fid)


def all_zones(m: dict) -> list:
    return [z for f in m["floors"] for z in f["zones"]]


def zone_at(m: dict, fid: str, x: float, y: float) -> dict | None:
    for z in floor_of(m, fid)["zones"]:
        zx, zy, zw, zh = z["rect"]
        if zx <= x < zx + zw and zy <= y < zy + zh:
            return z
    return None


def cone_quad(cam: dict) -> list:
    """Map points for image corners TL, TR, BR, BL, from the camera's view cone.

    Rough until the camera is calibrated: top of the frame = far edge of the
    cone, bottom = near edge. Same cone is drawn on the page.
    """
    x, y = cam["at"]
    a, h = math.radians(cam["dir"]), math.radians(cam["fov"] / 2)

    def pt(r, ang):
        return [x + r * math.cos(ang), y + r * math.sin(ang)]
    near, far = cam.get("near", 0.8), cam.get("far", 6)
    # looking along dir: image left = dir - h, image right = dir + h
    return [pt(far, a - h), pt(far, a + h), pt(near, a + h), pt(near, a - h)]


def cam_homography(cam: dict):
    import numpy as np
    import cv2
    calib = cam.get("calib")
    if calib:   # {"img": [[u, v] x4] in 0..1 frame coords, "map": [[x, y] x4] in metres}
        src, dst = calib["img"], calib["map"]
    else:
        src, dst = [[0, 0], [1, 0], [1, 1], [0, 1]], cone_quad(cam)
    return cv2.getPerspectiveTransform(np.float32(src), np.float32(dst))


def apply_h(H, u: float, v: float):
    d = H[2][0] * u + H[2][1] * v + H[2][2]
    return ((H[0][0] * u + H[0][1] * v + H[0][2]) / d, (H[1][0] * u + H[1][1] * v + H[1][2]) / d)


# ----------------------------------------------------------- dots + zone time
class Tracker:
    def __init__(self, m: dict):
        self.m, self.prev, self.next_id = m, {}, 1
        self.day, self.secs, self.last_t = date.today(), {}, time.time()

    def update(self, pts: list, cams_of: list) -> list:
        """pts: (floor_id, x, y) per detection; cams_of: camera id per detection."""
        # merge the same person seen by 2+ cameras on the same floor
        clusters = []
        for (fid, x, y), c in zip(pts, cams_of):
            for cl in clusters:
                if cl["f"] == fid and math.dist((x, y), cl["c"]) < MERGE_M:
                    cl["p"].append((x, y)); cl["cams"].add(c)
                    cl["c"] = tuple(sum(v) / len(cl["p"]) for v in zip(*cl["p"]))
                    break
            else:
                clusters.append({"f": fid, "c": (x, y), "p": [(x, y)], "cams": {c}})
        # keep ids stable: nearest previous dot within MATCH_M
        out, used = [], set()
        for cl in clusters:
            best, bd = None, MATCH_M
            for pid, (pf, px, py) in self.prev.items():
                d = math.dist(cl["c"], (px, py))
                if pid not in used and pf == cl["f"] and d < bd:
                    best, bd = pid, d
            if best is None:
                best, self.next_id = self.next_id, self.next_id + 1
            used.add(best)
            z = zone_at(self.m, cl["f"], *cl["c"])
            if z and z["side"] == "excluded":
                continue
            out.append({"id": best, "floor": cl["f"], "x": round(cl["c"][0], 2), "y": round(cl["c"][1], 2),
                        "zone": z["id"] if z else None, "cams": sorted(cl["cams"])})
        self.prev = {p["id"]: (p["floor"], p["x"], p["y"]) for p in out}
        # person-seconds per zone, reset each day
        now = time.time()
        if date.today() != self.day:
            self.day, self.secs = date.today(), {}
        dt = min(now - self.last_t, 10)
        self.last_t = now
        for p in out:
            if p["zone"]:
                self.secs[p["zone"]] = self.secs.get(p["zone"], 0) + dt
        return out

    def publish(self, mode: str, people: list, cams: dict):
        counts = {}
        for p in people:
            if p["zone"]:
                counts[p["zone"]] = counts.get(p["zone"], 0) + 1
        zones = {z["id"]: {"now": counts.get(z["id"], 0), "secs_today": round(self.secs.get(z["id"], 0))}
                 for z in all_zones(self.m)}
        with LOCK:
            STATE.update(mode=mode, t=time.time(), people=people, zones=zones, cams=cams)


# ------------------------------------------------------------------ mock mode
def run_mock(m: dict, interval: float):
    tr = Tracker(m)
    inside = [(f["id"], z) for f in m["floors"] for z in f["zones"] if z["side"] != "excluded"]

    def rnd(fz):
        x, y, w, h = fz[1]["rect"]
        return [x + 0.3 + random.random() * (w - 0.6), y + 0.3 + random.random() * (h - 0.6)]
    walkers = [{"p": rnd(z), "t": rnd(z), "z": z} for z in random.sample(inside, min(7, len(inside)))]
    while True:
        for w in walkers:
            dx, dy = w["t"][0] - w["p"][0], w["t"][1] - w["p"][1]
            d = math.hypot(dx, dy)
            if d < 0.2:
                if random.random() < 0.15:
                    w["z"] = random.choice(inside)
                w["t"] = rnd(w["z"])
            else:
                s = min(0.7, d)
                w["p"] = [w["p"][0] + dx / d * s, w["p"][1] + dy / d * s]
        people = tr.update([(w["z"][0], *w["p"]) for w in walkers], ["mock"] * len(walkers))
        tr.publish("mock", people, {})
        time.sleep(interval)


# ------------------------------------------------------------------ live mode
class Cam(threading.Thread):
    """Keeps only the latest frame of one RTSP stream; reconnects on failure."""

    def __init__(self, cam_id: str, url: str):
        super().__init__(daemon=True)
        self.cam_id, self.url, self.frame, self.ok = cam_id, url, None, False

    def run(self):
        import cv2
        os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
        while True:
            cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG)
            while cap.isOpened():
                ok, f = cap.read()
                if not ok:
                    break
                self.frame, self.ok = f, True
            self.ok = False
            cap.release()
            time.sleep(5)


def rtsp_url(a, user: str, pw: str, ch: int) -> str:
    # Prama (Hikvision firmware): channel N, stream 1 = main, 2 = sub. Sub is enough.
    return f"rtsp://{quote(user, safe='')}:{quote(pw, safe='')}@{a.nvr}:{a.rtsp_port}/Streaming/Channels/{ch}0{a.stream}"


def run_live(m: dict, a):
    user = os.environ.get("VC_NVR_USER") or input("NVR user [admin]: ").strip() or "admin"
    pw = os.environ.get("VC_NVR_PASS") or getpass.getpass("NVR password (not saved): ")
    cams = [c for c in m["cameras"] if c.get("track", True)]
    threads = {c["id"]: Cam(c["id"], rtsp_url(a, user, pw, int(c["id"]))) for c in cams}
    for t in threads.values():
        t.start()

    if a.snapshot:
        import cv2
        out = Path(a.snapshot_dir).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        time.sleep(8)
        for cid, t in threads.items():
            if t.frame is not None:
                cv2.imwrite(str(out / f"camera_{cid}.jpg"), t.frame)
            print(f"camera {cid}: {'saved' if t.frame is not None else 'NO FEED'}")
        print(f"snapshots in {out}")
        os._exit(0)

    from ultralytics import YOLO
    model = YOLO(a.model)
    H = {c["id"]: cam_homography(c) for c in cams}
    FLOOR = {c["id"]: c["floor"] for c in cams}
    tr = Tracker(m)
    print(f"live: {len(cams)} cameras, model {a.model}, every {a.interval}s")
    while True:
        t0 = time.time()
        live = [(cid, t.frame) for cid, t in threads.items() if t.frame is not None]
        pts, cams_of = [], []
        if live:
            res = model([f for _, f in live], classes=[0], conf=a.conf, imgsz=a.imgsz, verbose=False)
            for (cid, f), r in zip(live, res):
                fh, fw = f.shape[:2]
                for x1, y1, x2, y2 in r.boxes.xyxy.tolist():
                    # feet = bottom-centre of the box, the point that touches the floor
                    x, y = apply_h(H[cid], (x1 + x2) / 2 / fw, y2 / fh)
                    fl = floor_of(m, FLOOR[cid])
                    if 0 <= x <= fl["width"] and 0 <= y <= fl["depth"]:
                        pts.append((fl["id"], x, y)); cams_of.append(cid)
        people = tr.update(pts, cams_of)
        tr.publish("live", people, {cid: t.ok for cid, t in threads.items()})
        time.sleep(max(0.0, a.interval - (time.time() - t0)))


# ---------------------------------------------------------------- web server
class Handler(SimpleHTTPRequestHandler):
    shop_map: dict = {}

    def log_message(self, *args):
        pass

    def _json(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/positions"):
            with LOCK:
                return self._json(STATE)
        if self.path.startswith("/api/map"):
            return self._json(self.shop_map)
        if self.path == "/":
            self.path = "/shop.html"
        return super().do_GET()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mock", action="store_true", help="fake people, no cameras")
    ap.add_argument("--map", help="map file (default shop/map.json, else the example)")
    ap.add_argument("--nvr", help="NVR IP address on the shop network")
    ap.add_argument("--rtsp-port", type=int, default=554)
    ap.add_argument("--stream", type=int, default=2, help="1 main, 2 sub (default)")
    ap.add_argument("--model", default="yolov8n.pt")
    ap.add_argument("--conf", type=float, default=0.4)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--interval", type=float, default=1.0, help="seconds between updates")
    ap.add_argument("--snapshot", action="store_true", help="save one frame per camera and exit")
    ap.add_argument("--snapshot-dir", default="~/shopmap-snapshots")
    ap.add_argument("--host", default="127.0.0.1", help="127.0.0.1 = this PC only")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    if not a.mock and not a.nvr:
        ap.error("give --nvr IP, or --mock")

    m = load_map(a.map)
    Handler.shop_map = m
    if not a.snapshot:
        srv = ThreadingHTTPServer((a.host, a.port), partial(Handler, directory=str(ROOT)))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        print(f"map: {m['name']}  ->  http://{'localhost' if a.host == '127.0.0.1' else a.host}:{a.port}/shop.html")
    try:
        run_mock(m, a.interval) if a.mock else run_live(m, a)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
