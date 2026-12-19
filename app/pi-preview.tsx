"use client";

import { useEffect, useRef, useState } from "react";

async function signal<T>(body?: object, abort?: AbortSignal): Promise<T> {
  const response = await fetch("/api/pi-stream", {
    cache: "no-store",
    signal: abort ? AbortSignal.any([abort, AbortSignal.timeout(8000)]) : AbortSignal.timeout(8000),
    ...(body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });
  if (!response.ok) throw new Error("Preview session unavailable");
  return response.json();
}

export function PiPreview({ enabled }: { enabled: boolean }) {
  const video = useRef<HTMLVideoElement>(null);
  const [status, setStatus] = useState("Connecting to the Raspberry Pi…");
  const [playing, setPlaying] = useState(false);
  const [fps, setFps] = useState<number>();

  useEffect(() => {
    if (!enabled) return;
    const player = video.current;
    const abort = new AbortController();
    const id = crypto.randomUUID();
    let peer: RTCPeerConnection | undefined;
    let timer: number | undefined;
    let published = false;
    let previous: { frames: number; time: number } | undefined;
    let answered = false;
    const started = performance.now();
    const stop = () => {
      window.clearTimeout(timer);
      peer?.close();
      if (player) player.srcObject = null;
      if (published) {
        published = false;
        void fetch("/api/pi-stream", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "stop", id }), keepalive: true,
        }).catch(() => undefined);
      }
    };
    const fail = (message: string) => {
      if (abort.signal.aborted) return;
      setPlaying(false);
      setFps(undefined);
      setStatus(message);
      stop();
    };
    async function poll(connection: RTCPeerConnection) {
      try {
        const { answer } = await signal<{ answer: string | null }>({ action: "poll", id }, abort.signal);
        if (abort.signal.aborted) return;
        if (answer && !answered) {
          await connection.setRemoteDescription({ type: "answer", sdp: answer });
          answered = true;
        }
        const reports = await connection.getStats();
        if (abort.signal.aborted) return;
        reports.forEach((report) => {
          if (report.type !== "inbound-rtp" || report.kind !== "video" || typeof report.framesDecoded !== "number") return;
          if (previous && report.timestamp > previous.time) {
            setFps(Math.round(1000 * (report.framesDecoded - previous.frames) / (report.timestamp - previous.time)));
          }
          previous = { frames: report.framesDecoded, time: report.timestamp };
        });
        if (connection.connectionState === "failed" || (performance.now() - started > 30_000 && !player?.videoWidth)) {
          fail("The Pi stream did not start. Check that the Pi sender is running, then stop and try again.");
          return;
        }
        timer = window.setTimeout(() => void poll(connection), answered ? 2500 : 900);
      } catch {
        fail("The Pi preview connection ended. Stop and start it again.");
      }
    }
    async function connect() {
      try {
        const { iceServers } = await signal<{ iceServers: RTCIceServer[] }>(undefined, abort.signal);
        if (abort.signal.aborted) return;
        const connection = new RTCPeerConnection({ iceServers });
        peer = connection;
        connection.addTransceiver("video", { direction: "recvonly" });
        connection.ontrack = ({ track }) => {
          if (player && !abort.signal.aborted) player.srcObject = new MediaStream([track]);
        };
        await connection.setLocalDescription(await connection.createOffer());
        const gathered = new Promise<void>((resolve) => {
          function check() {
            if (connection.iceGatheringState === "complete") {
              connection.removeEventListener("icegatheringstatechange", check);
              resolve();
            }
          }
          connection.addEventListener("icegatheringstatechange", check);
          check();
        });
        await Promise.race([gathered, new Promise<void>((resolve) => window.setTimeout(resolve, 4500))]);
        if (abort.signal.aborted) return;
        published = true;
        await signal({ action: "start", id, sdp: connection.localDescription?.sdp }, abort.signal);
        if (!abort.signal.aborted) void poll(connection);
      } catch {
        fail("Could not start the Pi preview. Stop and try again.");
      }
    }
    void connect();
    return () => {
      abort.abort();
      stop();
    };
  }, [enabled]);

  return <>
    <div className={`camera-stage ${playing ? "live" : ""}`} aria-label="Raspberry Pi live camera preview">
      <video ref={video} className="device-camera-video" autoPlay muted playsInline
        onPlaying={() => setPlaying(true)} style={{ display: playing ? "block" : "none" }} />
      {!playing && <div className="camera-placeholder"><strong>{enabled ? status : "Start the preview to see the Raspberry Pi camera."}</strong></div>}
    </div>
    {playing && fps !== undefined && <p className="muted">{fps} FPS received</p>}
  </>;
}
