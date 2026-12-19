"""Send live video only while the paired browser holds a preview lease."""

import asyncio
from contextlib import contextmanager
from threading import Event, Lock, Thread
from urllib.request import Request, urlopen
import json
import sys

import cv2
from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
from aiortc.mediastreams import MediaStreamError
from av import VideoFrame


class CameraTrack(VideoStreamTrack):
    def __init__(self, read_frame):
        super().__init__()
        self.read_frame = read_frame

    def capture(self):
        ok, frame = self.read_frame()
        if not ok or frame is None:
            raise MediaStreamError
        height, width = frame.shape[:2]
        scale = min(640 / width, 480 / height, 1)
        if scale < 1:
            frame = cv2.resize(frame, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
        return VideoFrame.from_ndarray(frame, format="bgr24")

    async def recv(self):
        pts, time_base = await self.next_timestamp()
        frame = await asyncio.to_thread(self.capture)
        frame.pts = pts
        frame.time_base = time_base
        return frame


def signal(url, token, payload=None):
    headers = {"Authorization": "Bearer " + token}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode()
    with urlopen(Request(url, data=data, headers=headers), timeout=4) as response:
        return json.load(response)


async def stream_sessions(url, token, read_frame, stopped):
    peer = None
    session_id = None
    try:
        while not stopped.is_set():
            try:
                session = (await asyncio.to_thread(signal, url, token)).get("session")
                next_id = session["id"] if session else None
                if next_id != session_id:
                    if peer is not None:
                        await peer.close()
                        peer = None
                    session_id = None
                    if session:
                        servers = [RTCIceServer(**server) for server in session["iceServers"]]
                        peer = RTCPeerConnection(RTCConfiguration(iceServers=servers))
                        await peer.setRemoteDescription(RTCSessionDescription(type="offer", sdp=session["offer"]))
                        peer.addTrack(CameraTrack(read_frame))
                        await asyncio.wait_for(peer.setLocalDescription(await peer.createAnswer()), timeout=12)
                        if stopped.is_set():
                            break
                        await asyncio.to_thread(signal, url, token, {
                            "action": "answer", "id": next_id, "sdp": peer.localDescription.sdp,
                        })
                        session_id = next_id
                        print("WebRTC camera answer sent", flush=True)
            except Exception as error:
                if peer is not None:
                    await peer.close()
                    peer = None
                if session_id is not None or not isinstance(error, OSError):
                    print(f"WebRTC preview ended: {type(error).__name__}", file=sys.stderr)
                session_id = None
            await asyncio.sleep(1)
    finally:
        if peer is not None:
            await peer.close()


@contextmanager
def share_camera(read_frame, url, token):
    lock = Lock()
    stopped = Event()

    def read():
        with lock:
            return read_frame()

    thread = Thread(target=lambda: asyncio.run(stream_sessions(url, token, read, stopped)), daemon=True)
    thread.start()
    try:
        yield read
    finally:
        stopped.set()
        thread.join()
