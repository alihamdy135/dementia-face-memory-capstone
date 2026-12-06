import { createHash, timingSafeEqual } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { currentUser } from "@/web/lib/auth";
import { database } from "@/web/lib/db";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const sharedPiId = "shared-pi";
const maxFrameBytes = 200 * 1024;
const frameLifetimeMs = 30_000;
const previewLeaseMs = 20_000;

type Pairing = { _id: string; ownerId: import("mongodb").ObjectId; expiresAt: Date };
type Frame = { _id: string; ownerId: import("mongodb").ObjectId; jpegBase64: string; updatedAt: Date; expiresAt: Date };
type CameraControl = { _id: string; ownerId: import("mongodb").ObjectId; enabled: boolean; updatedAt: Date; expiresAt: Date };

const json = (data: unknown, status = 200) => NextResponse.json(data, { status });
let frameIndex: Promise<string> | undefined;

function validDeviceToken(request: NextRequest): boolean {
  const expected = process.env.PI_CAPTURE_TOKEN ?? "";
  const supplied = request.headers.get("authorization")?.replace(/^Bearer\s+/i, "") ?? "";
  if (expected.length < 32 || !supplied) return false;
  const expectedHash = createHash("sha256").update(expected).digest();
  const suppliedHash = createHash("sha256").update(supplied).digest();
  return timingSafeEqual(expectedHash, suppliedHash);
}

async function activePairing(ownerId?: Pairing["ownerId"]) {
  const now = new Date();
  return (await database()).collection<Pairing>("piPairings").findOne({
    _id: sharedPiId,
    expiresAt: { $gt: now },
    ...(ownerId ? { ownerId } : {}),
  });
}

async function ensureFrameExpiryIndex() {
  const frames = (await database()).collection<Frame>("piCameraFrames");
  frameIndex ??= frames.createIndex({ expiresAt: 1 }, { expireAfterSeconds: 0 }).catch((error) => {
    frameIndex = undefined;
    throw error;
  });
  await frameIndex;
  return frames;
}

export async function GET() {
  const user = await currentUser();
  if (!user) return json({ error: "unauthorized" }, 401);
  const pairing = await activePairing(user._id);
  if (!pairing) return json({ error: "pi_not_paired" }, 403);
  const control = await (await database()).collection<CameraControl>("piCameraControls").findOne({
    _id: sharedPiId,
    ownerId: user._id,
    enabled: true,
    expiresAt: { $gt: new Date() },
  });
  if (!control) return json({ error: "live_preview_not_requested" }, 403);

  const frame = await (await database()).collection<Frame>("piCameraFrames").findOne({
    _id: sharedPiId,
    ownerId: user._id,
    expiresAt: { $gt: new Date() },
    updatedAt: { $gt: new Date(Date.now() - 8_000) },
  });
  if (!frame) return json({ error: "camera_frame_waiting" }, 503);
  return new NextResponse(Buffer.from(frame.jpegBase64, "base64"), {
    headers: {
      "Content-Type": "image/jpeg",
      "Cache-Control": "no-store, no-cache, must-revalidate, private",
      "X-Camera-Updated-At": frame.updatedAt.toISOString(),
      "X-Content-Type-Options": "nosniff",
    },
  });
}

export async function POST(request: NextRequest) {
  const authorization = request.headers.get("authorization");
  if (authorization) {
    if (!validDeviceToken(request)) return json({ error: "unauthorized" }, 401);
    const pairing = await activePairing();
    if (!pairing) return json({ error: "pi_not_paired" }, 403);
    const control = await (await database()).collection<CameraControl>("piCameraControls").findOne({
      _id: sharedPiId,
      ownerId: pairing.ownerId,
      enabled: true,
      expiresAt: { $gt: new Date() },
    });
    if (!control) return json({ error: "live_preview_not_requested" }, 409);
    if (!request.headers.get("content-type")?.toLowerCase().startsWith("image/jpeg")) {
      return json({ error: "jpeg_required" }, 415);
    }
    const declaredLength = Number(request.headers.get("content-length") ?? 0);
    if (declaredLength > maxFrameBytes) return json({ error: "frame_too_large" }, 413);
    const bytes = Buffer.from(await request.arrayBuffer());
    if (bytes.length < 4 || bytes.length > maxFrameBytes || bytes[0] !== 0xff || bytes[1] !== 0xd8) {
      return json({ error: "invalid_jpeg" }, 400);
    }
    const now = new Date();
    const frames = await ensureFrameExpiryIndex();
    await frames.updateOne({ _id: sharedPiId }, {
      $set: {
        ownerId: pairing.ownerId,
        jpegBase64: bytes.toString("base64"),
        updatedAt: now,
        expiresAt: new Date(now.getTime() + frameLifetimeMs),
      },
    }, { upsert: true });
    return json({ received: true, expiresAt: new Date(now.getTime() + frameLifetimeMs).toISOString() }, 202);
  }

  const user = await currentUser();
  if (!user) return json({ error: "unauthorized" }, 401);
  const origin = request.headers.get("origin");
  if (origin && origin !== request.nextUrl.origin) return json({ error: "unauthorized" }, 403);
  const pairing = await activePairing(user._id);
  if (!pairing) return json({ error: "pi_not_paired" }, 403);
  const body = await request.json().catch(() => null) as { mode?: string } | null;
  if (!["start", "keepalive", "stop"].includes(body?.mode ?? "")) {
    return json({ error: "invalid_preview_request" }, 400);
  }

  const controls = (await database()).collection<CameraControl>("piCameraControls");
  const now = new Date();
  if (body?.mode === "stop") {
    await controls.updateOne({ _id: sharedPiId, ownerId: user._id }, {
      $set: { enabled: false, updatedAt: now, expiresAt: now },
    });
    return json({ enabled: false });
  }

  await controls.updateOne({ _id: sharedPiId }, {
    $set: {
      ownerId: user._id,
      enabled: true,
      updatedAt: now,
      expiresAt: new Date(now.getTime() + previewLeaseMs),
    },
  }, { upsert: true });
  return json({ enabled: true, expiresInSeconds: previewLeaseMs / 1000 });
}
