# Live shop map

`shop.html` shows a 2D top-down map of a shop with an anonymous pixel person for
every person the CCTV cameras see. A side panel counts people per zone
(cash desk, counter, packing, store) and how long each zone was staffed today.

Without the shop PC running (for example on GitHub Pages) the page plays a demo with
fake people. Live positions are only ever served by the shop PC on the shop network.

## How it works

```
NVR (8 cameras) --RTSP sub-stream--> shop PC: shop/tracker.py
    person detection (YOLOv8n, 1 frame/s per camera)
    feet point -> camera-to-map transform -> x, y in metres
    merge the same person seen by 2 cameras, keep dot ids stable
    --> http://localhost:8765/api/positions  --> shop.html
```

Nothing is saved: no video, no pictures, no faces, no names. Only dots in memory
and a per-zone "minutes today" counter. Street-facing cameras are set `"track": false`.

## Phase 1 setup on the shop PC

1. **Python 3.10+** and this repo on the PC.
2. **Map**: copy `shop/map.example.json` to `shop/map.json` and edit zones, items
   and cameras for your shop. `shop/map.json` is git-ignored, so your real layout
   and camera positions stay off GitHub.
3. **Test the page, no cameras**: `python shop/tracker.py --mock`, then open
   http://localhost:8765/shop.html
4. **Install detection**: `pip install -r shop/requirements.txt`
   (OpenCV + Ultralytics; first run downloads the small `yolov8n.pt` model, ~6 MB).
5. **Check the camera feeds**: `python shop/tracker.py --nvr <NVR IP> --snapshot`
   saves one picture per camera to `~/shopmap-snapshots` (outside the repo) and exits.
6. **Run live**: `python shop/tracker.py --nvr <NVR IP>`

The NVR user and password are asked once, or read from `VC_NVR_USER` / `VC_NVR_PASS`.
They are never written to a file.

### NVR stream address

Prama NVRs run Hikvision firmware, so the usual address is
`rtsp://USER:PASS@NVR_IP:554/Streaming/Channels/<camera>02`
(`101` = camera 1 main stream, `102` = camera 1 sub stream). The tracker uses the
sub stream (`--stream 2`). RTSP must be enabled on the NVR (usually on by default).

### Hardware

8 sub streams at 1 detection per camera per second is about 8 small images a
second. A recent Core i5 / Ryzen 5 with 8 GB RAM does this on CPU without a GPU.
If the PC is slower, use `--interval 2`.

### Accuracy: calibrating a camera

Until a camera is calibrated, its view is mapped to its cone on the map (`at`, `dir`,
`fov`, `near`, `far`), which is rough. To calibrate, pick 4 floor points you can see in
the camera snapshot (tile corners, counter legs) and measure them on the floor:

```json
"calib": { "img": [[0.12, 0.80], [0.70, 0.78], [0.85, 0.30], [0.30, 0.28]],
           "map": [[1.0, 15.0],  [4.0, 15.0],  [4.0, 12.5],  [1.0, 12.5]] }
```

`img` is the point in the picture as a fraction of width/height (0 to 1), `map` the
same point on the map in metres.

### More than one floor

Put each floor in a `floors` list (`id`, `name`, `width`, `depth`, `zones`, `items`) and
give every camera a `"floor"`. The page shows a button per floor; zone counts cover all floors.
One-floor maps (like the example) need no `floors` list.

## Seeing it on a phone, privately

Do not open a port on the shop router. Use a private network between the PC and the phone:

1. Install **Tailscale** (free) on the shop PC and on the phone, signed in to the same account.
2. On the PC: `tailscale serve --bg 8765`
3. On the phone open `https://<pc-name>.<tailnet>.ts.net/shop.html`

Only devices signed in to that Tailscale account can open it. The tracker itself
keeps listening on `127.0.0.1` only.

## Privacy

- Tell staff the cameras feed an anonymous floor map; put up a notice.
- Phase 1 has no identity at all. Any later naming of staff (phase 2) should only
  cover staff who agreed in writing, keep face data on the shop PC only, and let
  anyone be removed on request.
