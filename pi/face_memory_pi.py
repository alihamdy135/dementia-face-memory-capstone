#!/usr/bin/env python3
"""Offline Pi 3 runner, sharing the website/evaluator YuNet-SFace pipeline."""

from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import contextmanager, ExitStack
import hmac
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import statistics
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import uuid


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "face_memory_system" / "src"))

from face_memory.core import IdentityMatcher  # noqa: E402
from face_memory.opencv_backend import OpenCVFaceEncoder, NoFaceError, MultipleFacesError  # noqa: E402
from face_memory.settings import IDENTITY_THRESHOLD, MIN_MARGIN, MODEL_VERSION  # noqa: E402


DB_PATH = Path(os.environ.get("FACE_MEMORY_PI_DB", Path.home() / ".local/share/face-memory/face-memory.sqlite3"))
AUDIO_DIR = Path(os.environ.get("FACE_MEMORY_PI_AUDIO_DIR", Path.home() / ".local/share/face-memory/audio"))
DEVICE_ID = os.environ.get("FACE_MEMORY_DEVICE_ID", "pi3-face-memory")


class PiStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self.connect() as db:
            db.executescript("""
                PRAGMA foreign_keys=ON;
                CREATE TABLE IF NOT EXISTS people (
                    person_id TEXT PRIMARY KEY, name TEXT NOT NULL, relationship TEXT NOT NULL,
                    model_version TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS face_templates (
                    template_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    person_id TEXT NOT NULL REFERENCES people(person_id) ON DELETE CASCADE,
                    embedding_json TEXT NOT NULL, model_version TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS event_queue (
                    event_id TEXT PRIMARY KEY, payload_json TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
                );
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def import_person(self, payload: dict[str, object]) -> None:
        if payload.get("schemaVersion") != 1 or payload.get("modelVersion") != MODEL_VERSION:
            raise ValueError("Export schema or model version does not match this Pi build")
        person = payload.get("person")
        if not isinstance(person, dict):
            raise ValueError("Export file has no person object")
        person_id = str(person.get("personId", "")).strip()
        name = str(person.get("name", "")).strip()
        relationship = str(person.get("relationship", "")).strip()
        templates = person.get("templates")
        if not person_id or not name or not relationship or not isinstance(templates, list) or not templates:
            raise ValueError("Export needs person ID, name, relationship, and face templates")
        normalized = []
        for template in templates:
            vector = [float(value) for value in template]
            if not vector or not all(value == value and abs(value) < 1e6 for value in vector):
                raise ValueError("Export contains an invalid embedding")
            normalized.append(json.dumps(vector, separators=(",", ":")))
        with self.connect() as db:
            db.execute("DELETE FROM people WHERE person_id=?", (person_id,))
            db.execute("INSERT INTO people(person_id,name,relationship,model_version,updated_at) VALUES(?,?,?,?,?)",
                       (person_id, name, relationship, MODEL_VERSION, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())))
            db.executemany("INSERT INTO face_templates(person_id,embedding_json,model_version) VALUES(?,?,?)",
                           [(person_id, item, MODEL_VERSION) for item in normalized])

    def gallery(self) -> tuple[dict[str, list[list[float]]], dict[str, dict[str, str]]]:
        with self.connect() as db:
            rows = db.execute("""SELECT p.person_id,p.name,p.relationship,p.model_version,t.embedding_json,t.model_version AS template_version
                               FROM people p JOIN face_templates t USING(person_id) ORDER BY p.person_id,t.template_id""").fetchall()
        gallery: dict[str, list[list[float]]] = defaultdict(list)
        people = {}
        for row in rows:
            if row["model_version"] != MODEL_VERSION or row["template_version"] != MODEL_VERSION:
                continue
            gallery[row["person_id"]].append(json.loads(row["embedding_json"]))
            people[row["person_id"]] = {"name": row["name"], "relationship": row["relationship"]}
        return dict(gallery), people

    def enqueue(self, event_type: str, status: str, response_ms: float | None = None) -> None:
        payload = {"deviceId": DEVICE_ID, "eventType": event_type, "status": status,
                   "responseMs": response_ms, "observedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        with self.connect() as db:
            db.execute("INSERT INTO event_queue(event_id,payload_json,created_at) VALUES(?,?,?)",
                       (uuid.uuid4().hex, json.dumps(payload), payload["observedAt"]))

    def upload_queue(self) -> tuple[int, int]:
        url = os.environ.get("FACE_MEMORY_SYNC_URL", "").rstrip("/")
        token = os.environ.get("FACE_MEMORY_DEVICE_TOKEN", "")
        uploaded = 0
        if url and token:
            with self.connect() as db:
                rows = db.execute("SELECT event_id,payload_json FROM event_queue ORDER BY created_at LIMIT 100").fetchall()
        else:
            rows = []
        for row in rows:
            request = Request(url + "/api/device/events", data=row["payload_json"].encode(), method="POST",
                              headers={"content-type": "application/json", "authorization": f"Bearer {token}"})
            try:
                with urlopen(request, timeout=5) as response:
                    if response.status not in (200, 202):
                        break
                with self.connect() as db:
                    db.execute("DELETE FROM event_queue WHERE event_id=?", (row["event_id"],))
                uploaded += 1
            except (URLError, TimeoutError, OSError):
                with self.connect() as db:
                    db.execute("UPDATE event_queue SET attempts=attempts+1 WHERE event_id=?", (row["event_id"],))
                break
        with self.connect() as db:
            remaining = db.execute("SELECT COUNT(*) FROM event_queue").fetchone()[0]
        return uploaded, int(remaining)


def percentile95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, int((0.95 * len(ordered) + 0.999999999)) - 1)]


def announce(person_id: str, people: dict[str, dict[str, str]], audio_dir: Path, now: float, last: dict[str, float], cooldown: float) -> bool:
    if now - last.get(person_id, -1e9) < cooldown:
        return False
    wav = audio_dir / f"{person_id}.wav"
    if not wav.is_file():
        print(f"No local WAV for {person_id}; create {wav} with caregiver-approved speech.")
        return False
    try:
        subprocess.Popen(["aplay", "-q", str(wav)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        last[person_id] = now
        print(f"ANNOUNCED {people[person_id]['name']} · {people[person_id]['relationship']}")
        return True
    except FileNotFoundError:
        print("`aplay` is unavailable; install alsa-utils and check the 3.5 mm output.")
        return False


def speak_result(status, person=None, wav=None):
    message = {
        "unknown": "I do not recognize this person.",
        "ambiguous": "I am not sure who this is.",
        "multiple_faces": "Please point the camera at one person.",
        "no_face": "No face detected.",
    }.get(status, "I could not identify this person.")
    if person is not None:
        message = f"{person['name']}. Relationship: {person['relationship']}."
    if wav is not None and wav.is_file():
        try:
            subprocess.run(["aplay", "-q", str(wav)], check=True)
            return True
        except (OSError, subprocess.CalledProcessError):
            print("Could not play the saved reminder. Trying synthesized speech.", file=sys.stderr)
    try:
        subprocess.run(["espeak-ng", "--stdin"], input=message.encode("utf-8"), check=True)
        return True
    except (OSError, subprocess.CalledProcessError):
        print("Could not speak the result. Check the audio output and espeak-ng.", file=sys.stderr)
        return False


def speak_text_on_pi(text: str) -> bool:
    voice = "ar" if any("\u0600" <= character <= "\u06ff" for character in text) else "en"
    try:
        subprocess.run(["espeak-ng", "-v", voice, "--stdin"], input=text.encode("utf-8"),
                       check=True, timeout=110)
        return True
    except subprocess.CalledProcessError:
        if voice == "ar":
            try:
                subprocess.run(["espeak-ng", "--stdin"], input=text.encode("utf-8"),
                               check=True, timeout=110)
                return True
            except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
                pass
        print("Could not play transcript through the Pi speaker; check espeak-ng and audio output.", file=sys.stderr)
        return False
    except (OSError, subprocess.TimeoutExpired):
        print("Could not play transcript through the Pi speaker; check espeak-ng and audio output.", file=sys.stderr)
        return False


def run_frame(frame, encoder, matcher, gallery, people, audio_dir, latencies, last_audio, cooldown, *, website_result=None):
    start = time.perf_counter()
    try:
        vector = encoder.encode_frame(frame)
        matched = matcher.match(vector, gallery)
        elapsed = (time.perf_counter() - start) * 1000
        if matched.status == "identified" and matched.person_id in people:
            pid = str(matched.person_id)
            if website_result is not None:
                person = people[pid]
                print(f"{person['name']} · {person['relationship']}", flush=True)
                website_result.update(personId=pid, score=matched.score)
                spoken = speak_result("known", person, audio_dir / f"{pid}.wav")
            else:
                spoken = announce(pid, people, audio_dir, time.monotonic(), last_audio, cooldown)
            if spoken:
                latencies.append(elapsed)
            print(f"known score={matched.score:.3f} margin={matched.score-matched.second_score:.3f} response_ms={elapsed:.1f}")
            return "known", elapsed
        print(f"{matched.status} response_ms={elapsed:.1f}")
        if website_result is not None:
            website_result["score"] = matched.score
            speak_result(matched.status)
        return matched.status, elapsed
    except (NoFaceError, MultipleFacesError) as error:
        status = "no_face" if isinstance(error, NoFaceError) else "multiple_faces"
        print(status)
        if website_result is not None:
            speak_result(status)
        return status, None


def request_website_capture(url, token, payload):
    request = Request(url, data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
                      method="POST")
    with urlopen(request, timeout=5) as response:
        return json.load(response)


def request_website_preview(url, token, frame):
    import cv2

    height, width = frame.shape[:2]
    scale = min(640 / max(width, 1), 480 / max(height, 1), 1.0)
    if scale < 1.0:
        frame = cv2.resize(frame, (max(1, round(width * scale)), max(1, round(height * scale))))
    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 60])
    if not ok:
        raise RuntimeError("Could not encode the live camera preview")
    request = Request(url, data=encoded.tobytes(),
                      headers={"Content-Type": "image/jpeg", "Authorization": f"Bearer {token}"},
                      method="POST")
    with urlopen(request, timeout=5) as response:
        return json.load(response)


@contextmanager
def open_camera(args):
    import cv2

    if args.usb_camera:
        camera = cv2.VideoCapture(args.usb_camera, cv2.CAP_V4L2)
        if not camera.isOpened():
            camera.release()
            raise RuntimeError(f"Cannot open USB camera {args.usb_camera}")
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        camera.set(cv2.CAP_PROP_FPS, 30)
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        try:
            width = int(camera.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(camera.get(cv2.CAP_PROP_FRAME_HEIGHT))
            print(f"USB webcam ready: {args.usb_camera} ({width}x{height})", flush=True)
            yield camera.read
        finally:
            camera.release()
        return

    from picamera2 import Picamera2

    camera = Picamera2()
    camera.configure(camera.create_video_configuration(main={"size": (1280, 720), "format": "RGB888"}))
    camera.start()
    try:
        print("CSI camera ready", flush=True)
        yield lambda: (True, camera.capture_array())
    finally:
        camera.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Pi face memory from an image, video, CSI camera, or USB webcam")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--image", type=Path, help="Local test image (one frame)")
    source.add_argument("--video", type=Path, help="Local test video")
    source.add_argument("--camera", action="store_true", help="Use Picamera2 CSI camera")
    source.add_argument("--usb-camera", metavar="DEVICE", help="Use a USB webcam, for example /dev/video0")
    parser.add_argument("--webrtc", action="store_true", help="Enable WebRTC preview for the USB website camera")
    parser.add_argument("--website", action="store_true", help="Wait for paired website requests and optional live preview")
    parser.add_argument("--import-person", type=Path, action="append", default=[], help="Import one downloaded private person export")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--audio-dir", type=Path, default=AUDIO_DIR)
    parser.add_argument("--scan-interval", type=float, default=1.0)
    parser.add_argument("--cooldown", type=float, default=12.0)
    parser.add_argument("--preview-interval", type=float, default=0.2, help="Seconds between 640x480 website preview frames (5 fps)")
    args = parser.parse_args()
    if args.website and not (args.camera or args.usb_camera):
        parser.error("--website requires --camera or --usb-camera")
    if args.webrtc and not (args.website and args.usb_camera):
        parser.error("--webrtc requires --website and --usb-camera")
    if args.preview_interval < 0.2:
        parser.error("--preview-interval must be at least 0.2 seconds")
    if args.website:
        site = os.environ.get("FACE_MEMORY_SYNC_URL", "").rstrip("/")
        token = os.environ.get("PI_CAPTURE_TOKEN", "")
        parsed_site = urlsplit(site)
        if (parsed_site.scheme != "https" or not parsed_site.hostname or parsed_site.path
                or parsed_site.query or parsed_site.fragment or len(token) < 32):
            parser.error("website capture requires an HTTPS FACE_MEMORY_SYNC_URL and a PI_CAPTURE_TOKEN")
    store = PiStore(args.db)
    for export_path in args.import_person:
        store.import_person(json.loads(export_path.read_text(encoding="utf-8")))
    gallery, people = store.gallery()
    if not gallery and not args.website:
        print("No compatible face templates are installed. Export a selected person from the website first.", file=sys.stderr)
        return 2
    model_dir = Path(os.environ.get("FACE_MEMORY_MODEL_DIR", ROOT / "face_memory_system/models"))
    encoder = OpenCVFaceEncoder(
        model_dir / "face_detection_yunet_2023mar.onnx",
        model_dir / "face_recognition_sface_2021dec.onnx",
        fallback_width=320 if args.website and args.usb_camera else None,
    )
    matcher = IdentityMatcher(IDENTITY_THRESHOLD, MIN_MARGIN)
    store.enqueue("device_status", "online")
    uploaded, pending = store.upload_queue()
    print(f"Device online · {len(people)} selected people · model {MODEL_VERSION} · uploaded={uploaded} queued={pending}")
    latencies: list[float] = []
    last_audio: dict[str, float] = {}
    try:
        if args.image:
            import cv2
            frame = cv2.imread(str(args.image), cv2.IMREAD_COLOR)
            if frame is None:
                raise FileNotFoundError(f"Cannot read image {args.image}")
            status, response = run_frame(frame, encoder, matcher, gallery, people, args.audio_dir, latencies, last_audio, args.cooldown)
            store.enqueue("recognition", status, response)
        elif args.video:
            import cv2
            capture = cv2.VideoCapture(str(args.video))
            if not capture.isOpened():
                raise FileNotFoundError(f"Cannot open video {args.video}")
            try:
                while True:
                    started = time.monotonic()
                    ok, frame = capture.read()
                    if not ok:
                        break
                    status, response = run_frame(frame, encoder, matcher, gallery, people, args.audio_dir, latencies, last_audio, args.cooldown)
                    store.enqueue("recognition", status, response)
                    store.upload_queue()
                    time.sleep(max(0.0, args.scan_interval - (time.monotonic() - started)))
            finally:
                capture.release()
        else:
            import cv2
            with ExitStack() as stack:
                read_frame = stack.enter_context(open_camera(args))
                if args.webrtc:
                    from webrtc_preview import share_camera
                    read_frame = stack.enter_context(share_camera(read_frame, site + "/api/pi-stream", token))
                capture_url = site + "/api/pi-capture" if args.website else ""
                preview_url = site + "/api/pi-camera" if args.website else ""
                if args.website:
                    print("Website camera client ready. Pair the Pi from the signed-in Memora account.", flush=True)
                displayed_pair_code = False
                last_preview_upload = 0.0
                while True:
                    if args.website:
                        try:
                            job = request_website_capture(capture_url, token, {"action": "claim"})
                        except (OSError, ValueError) as error:
                            print(f"Website connection unavailable; retrying: {error}", file=sys.stderr)
                            time.sleep(3)
                            continue
                        if not job.get("paired") and not displayed_pair_code:
                            code = hmac.digest(token.encode("utf-8"), b"memento-pair:shared-v1", "sha256").hex()[:16]
                            print(f"Pairing code: {code}", flush=True)
                            displayed_pair_code = True

                        has_job = bool(job.get("id"))
                        preview = bool(job.get("preview"))
                        if not has_job and not preview:
                            time.sleep(1 if job.get("paired") else 5)
                            continue
                        if has_job and job.get("mode") == "play_recording":
                            status = "speech_failed"
                            try:
                                request = Request(f"{capture_url}?recordingJob={job['id']}",
                                                  headers={"Authorization": f"Bearer {token}"})
                                limit = 4 * 1024 * 1024
                                with urlopen(request, timeout=20) as response:
                                    audio = response.read(limit + 1)
                                if not audio or len(audio) > limit:
                                    raise ValueError("Invalid recording size")
                                with tempfile.TemporaryDirectory() as directory:
                                    source = Path(directory) / "recording.audio"
                                    wav = Path(directory) / "recording.wav"
                                    source.write_bytes(audio)
                                    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(source),
                                                    "-vn", "-ac", "2", "-ar", "48000", "-t", "570", str(wav)],
                                                   check=True, timeout=20)
                                    subprocess.run(["aplay", "-q", "-D", "plughw:CARD=Headphones,DEV=0", str(wav)],
                                                   check=True, timeout=575)
                                status = "spoken"
                            except (OSError, ValueError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                                print(f"Pi recording playback failed: {type(error).__name__}", file=sys.stderr)
                            try:
                                request_website_capture(capture_url, token, {
                                    "action": "finish", "id": job["id"], "status": status,
                                })
                            except (OSError, ValueError) as error:
                                print(f"Could not report Pi playback result: {error}", file=sys.stderr)
                            continue
                        if has_job and job.get("mode") == "speak":
                            text = job.get("text")
                            spoken = isinstance(text, str) and speak_text_on_pi(text)
                            try:
                                request_website_capture(capture_url, token, {
                                    "action": "finish", "id": job["id"],
                                    "status": "spoken" if spoken else "speech_failed",
                                })
                            except (OSError, ValueError) as error:
                                print(f"Could not report Pi speaker result: {error}", file=sys.stderr)
                            continue
                        try:
                            ok, frame = read_frame()
                            if has_job and args.usb_camera:
                                # Discard the queued frame from before the capture request.
                                ok, frame = read_frame()
                            if not ok or frame is None:
                                raise RuntimeError("USB/CSI camera returned no frame")
                            if preview and not has_job and time.monotonic() - last_preview_upload >= args.preview_interval:
                                request_website_preview(preview_url, token, frame)
                                last_preview_upload = time.monotonic()
                        except (RuntimeError, OSError, cv2.error, ValueError) as error:
                            print(f"Camera/preview error: {type(error).__name__}: {error}", file=sys.stderr)
                            if has_job:
                                request_website_capture(capture_url, token, {
                                    "action": "finish", "id": job["id"], "status": "capture_failed",
                                })
                            time.sleep(1)
                            continue

                        if not has_job:
                            time.sleep(max(0.0, args.preview_interval))
                            continue
                        result = {"action": "finish", "id": job["id"]}
                        try:
                            if job.get("mode") == "enroll":
                                try:
                                    result.update(embedding=list(map(float, encoder.encode_frame(frame))),
                                                  modelVersion=MODEL_VERSION)
                                    status = "enrolled"
                                except NoFaceError:
                                    status = "no_face"
                                except MultipleFacesError:
                                    status = "multiple_faces"
                            else:
                                profiles = job.get("people", [])
                                live_gallery = {profile["id"]: profile["templates"] for profile in profiles}
                                live_people = {profile["id"]: profile for profile in profiles}
                                status, _ = run_frame(frame, encoder, matcher, live_gallery, live_people,
                                                      args.audio_dir, latencies, last_audio, args.cooldown,
                                                      website_result=result)
                        except (RuntimeError, OSError, cv2.error, TypeError, ValueError, KeyError) as error:
                            print(f"Capture failed: {type(error).__name__}", file=sys.stderr)
                            status = "capture_failed"
                        result["status"] = status
                        try:
                            request_website_capture(capture_url, token, result)
                        except (OSError, ValueError) as error:
                            print(f"Could not report website capture: {error}", file=sys.stderr)
                        continue

                    started = time.monotonic()
                    ok, frame = read_frame()
                    if not ok or frame is None:
                        raise RuntimeError("Camera returned no frame")
                    if not args.usb_camera:
                        frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
                    status, response = run_frame(frame, encoder, matcher, gallery, people,
                                                 args.audio_dir, latencies, last_audio, args.cooldown)
                    if response is not None:
                        store.enqueue("recognition", status, response)
                    store.upload_queue()
                    time.sleep(max(0.0, args.scan_interval - (time.monotonic() - started)))
    except KeyboardInterrupt:
        pass
    print("Pi hardware status: PENDING — test this flow on the Raspberry Pi 3 before reporting hardware results.")
    print(json.dumps({"spoken_response_count": len(latencies), "latency_max_ms": max(latencies) if latencies else None,
                      "latency_p95_ms": percentile95(latencies), "measurement_status": "pending_pi3_hardware_test"}, indent=2))
    uploaded, pending = store.upload_queue()
    print(f"Event sync: uploaded={uploaded}, queued={pending}; queued events contain status and timing only.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
