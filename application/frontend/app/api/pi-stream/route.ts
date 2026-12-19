import { createHash, timingSafeEqual } from "node:crypto";
import type { ObjectId } from "mongodb";
import { NextRequest, NextResponse } from "next/server";
import { currentUser } from "@/web/lib/auth";
import { database } from "@/web/lib/db";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

type Pair = { _id: string; ownerId: ObjectId; slot: number; expiresAt: Date };
type Signal = {
  _id: string;
  id: string;
  offer: string;
  answer?: string;
  expiresAt: Date;
};
const leaseMs = 20_000;
let expiryIndex: Promise<string> | undefined;

function reply(value: unknown, status = 200) {
  return NextResponse.json(value, { status, headers: { "Cache-Control": "private, no-store" } });
}

function iceServers() {
  const url = process.env.PI_WEBRTC_TURN_URL;
  const username = process.env.PI_WEBRTC_TURN_USERNAME;
  const credential = process.env.PI_WEBRTC_TURN_PASSWORD;
  return [
    { urls: "stun:stun.l.google.com:19302" },
    ...(url && username && credential ? [{ urls: url, username, credential }] : []),
  ];
}

async function handle(request: NextRequest) {
  const authorization = request.headers.get("authorization");
  const device = authorization !== null;
  let ownerId: ObjectId | undefined;
  if (device) {
    const token = process.env.PI_CAPTURE_TOKEN ?? "";
    const digest = (value: string) => createHash("sha256").update(value).digest();
    if (token.length < 32 || !timingSafeEqual(digest(authorization), digest("Bearer " + token))) {
      return reply({ error: "unauthorized" }, 401);
    }
  } else {
    const origin = request.headers.get("origin");
    if (origin && origin !== request.nextUrl.origin) return reply({ error: "unauthorized" }, 403);
    ownerId = (await currentUser())?._id;
    if (!ownerId) return reply({ error: "unauthorized" }, 401);
  }

  const db = await database();
  const now = new Date();
  const pair = await db.collection<Pair>("piPairings").findOne({
    _id: "shared-pi", expiresAt: { $gt: now }, ...(ownerId ? { ownerId } : {}),
  });
  if (!pair) return reply({ error: "pi_not_paired" }, 403);
  const signals = db.collection<Signal>("piStreamSignals");
  const key = String(pair.slot);
  const active = { _id: key, expiresAt: { $gt: now } };
  if (request.method === "GET") {
    const signal = await signals.findOne(active);
    return reply(device
      ? { session: signal ? { id: signal.id, offer: signal.offer, iceServers: iceServers() } : null }
      : { iceServers: iceServers() });
  }
  const body = await request.json().catch(() => null) as { action?: string; id?: string; sdp?: string } | null;
  if (!body || typeof body.id !== "string" || !/^[a-f0-9-]{36}$/.test(body.id)) {
    return reply({ error: "invalid_stream_request" }, 400);
  }
  const session = { ...active, id: body.id };
  if (device ? body.action === "answer" : body.action === "start") {
    if (typeof body.sdp !== "string" || !body.sdp.startsWith("v=0") || body.sdp.length > 24_000) {
      return reply({ error: "invalid_stream_description" }, 400);
    }
    if (device) {
      const result = await signals.updateOne(session, { $set: { answer: body.sdp } });
      return reply({ ok: !!result.matchedCount }, result.matchedCount ? 200 : 409);
    }
    expiryIndex ??= signals.createIndex({ expiresAt: 1 }, { expireAfterSeconds: 0 }).catch((error) => {
      expiryIndex = undefined;
      throw error;
    });
    await expiryIndex;
    await signals.replaceOne({ _id: key }, {
      id: body.id, offer: body.sdp, expiresAt: new Date(now.getTime() + leaseMs),
    }, { upsert: true });
    return reply({ ok: true });
  }
  if (!device && body.action === "poll") {
    const signal = await signals.findOneAndUpdate(session, {
      $set: { expiresAt: new Date(now.getTime() + leaseMs) },
    }, { returnDocument: "after" });
    return signal ? reply({ answer: signal.answer ?? null }) : reply({ error: "stream_expired" }, 409);
  }
  if (!device && body.action === "stop") {
    await signals.deleteOne({ _id: key, id: body.id });
    return reply({ ok: true });
  }
  return reply({ error: "invalid_stream_request" }, 400);
}

export const GET = handle;
export const POST = handle;
