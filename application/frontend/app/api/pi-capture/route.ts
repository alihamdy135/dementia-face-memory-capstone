import { createHash, createHmac, timingSafeEqual } from "node:crypto";
import { GridFSBucket, ObjectId } from "mongodb";
import { NextRequest, NextResponse } from "next/server";
import { currentUser } from "@/web/lib/auth";
import { database } from "@/web/lib/db";
import { MODEL_VERSION } from "@/web/lib/model-settings";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Result = {
  status: string;
  person: { id: string; name: string; relationship: string } | null;
  score: number;
  model_version: string;
  thresholdStatus: string;
};
type Capture = {
  _id: ObjectId;
  requestId: ObjectId;
  pairSlot: number;
  state: "queued" | "running" | "done";
  expiresAt: Date;
  result?: Result;
  enrollment?: { name: string; relationship: string; personId: ObjectId | null } | null;
  speechText?: string;
  memoryId?: ObjectId;
};
type PiPerson = {
  _id: ObjectId;
  ownerId: ObjectId;
  name: string;
  relationship: string;
  templates: Array<{ embedding: number[]; modelVersion: string; createdAt: Date; captureId?: ObjectId }>;
  createdAt: Date;
  updatedAt: Date;
};

const json = (data: unknown, status = 200) => NextResponse.json(data, { status });
const resultStatuses = new Set(["known", "unknown", "ambiguous", "no_face", "multiple_faces", "capture_failed", "spoken", "speech_failed"]);

type Pairing = { _id: string; ownerId: ObjectId; slot: number; expiresAt: Date };
type CameraControl = { _id: string; ownerId: ObjectId; enabled: boolean; updatedAt: Date; expiresAt: Date };
const pairingId = "shared-pi";
const pairingSlot = () => Math.floor(Date.now() / 120000);
const secret = () => process.env.PI_CAPTURE_TOKEN ?? "";
const digest = (value: string) => createHash("sha256").update(value).digest();
const matches = (left: string, right: string) => timingSafeEqual(digest(left), digest(right));
const pairingCode = (token: string) =>
  createHmac("sha256", token).update("memento-pair:shared-v1").digest("hex").slice(0, 16);
function pairingFilter() {
  return { _id: pairingId, expiresAt: { $gt: new Date() } };
}

export async function GET(request: NextRequest) {
  const downloadId = request.nextUrl.searchParams.get("recordingJob");
  if (downloadId !== null) {
    const token = secret();
    if (token.length < 32 || !matches(request.headers.get("authorization") ?? "", `Bearer ${token}`)) {
      return json({ error: "unauthorized" }, 401);
    }
    if (!ObjectId.isValid(downloadId)) return json({ error: "not_found" }, 404);
    const db = await database();
    const pair = await db.collection<Pairing>("piPairings").findOne(pairingFilter());
    if (!pair) return json({ error: "pi_not_paired" }, 403);
    const job = await db.collection<Capture>("piCaptures").findOne({
      _id: pair.ownerId, pairSlot: pair.slot, requestId: new ObjectId(downloadId),
      state: "running", expiresAt: { $gt: new Date() },
    });
    if (!job?.memoryId) return json({ error: "not_found" }, 404);
    const memory = await db.collection("memories").findOne({ _id: job.memoryId, ownerId: pair.ownerId });
    if (!(memory?.audioFileId instanceof ObjectId)) return json({ error: "not_found" }, 404);
    const chunks: Buffer[] = [];
    try {
      for await (const chunk of new GridFSBucket(db, { bucketName: "conversationRecordings" }).openDownloadStream(memory.audioFileId)) {
        chunks.push(Buffer.from(chunk));
      }
    } catch {
      return json({ error: "recording_not_found" }, 404);
    }
    return new NextResponse(new Uint8Array(Buffer.concat(chunks)), {
      headers: { "Content-Type": "application/octet-stream", "Cache-Control": "private, no-store" },
    });
  }

  const user = await currentUser();
  if (!user) return json({ error: "unauthorized" }, 401);
  if (secret().length < 32) return json({ error: "pi_capture_not_configured" }, 503);
  const db = await database();
  const pairing = await db.collection<Pairing>("piPairings").findOne(pairingFilter());
  const paired = pairing?.ownerId.equals(user._id) ?? false;
  const id = request.nextUrl.searchParams.get("id") ?? "";
  if (!id) return json({
    paired, inUse: !!pairing && !paired, expiresAt: paired ? pairing?.expiresAt : null,
    pairingCode: pairingCode(secret()),
  });
  if (!paired || !pairing) return json({ error: "pi_not_paired" }, 403);
  if (!ObjectId.isValid(id)) return json({ error: "pi_capture_expired" }, 404);
  const job = await db.collection<Capture>("piCaptures").findOne({
    _id: user._id, pairSlot: pairing.slot, requestId: new ObjectId(id), expiresAt: { $gt: new Date() },
  });
  if (!job) return json({ error: "pi_capture_expired" }, 404);
  return json({ state: job.state, result: job.result ?? null });
}

export async function POST(request: NextRequest) {
  const token = secret();
  if (token.length < 32) return json({ error: "pi_capture_not_configured" }, 503);
  const authorization = request.headers.get("authorization");
  if (!authorization) {
    const user = await currentUser();
    if (!user) return json({ error: "unauthorized" }, 401);
    const origin = request.headers.get("origin");
    if (origin && origin !== request.nextUrl.origin) return json({ error: "unauthorized" }, 403);
    const input = await request.json().catch(() => null) as {
      mode?: string; code?: string; name?: string; relationship?: string; personId?: string; text?: string; memoryId?: string;
    } | null;
    const db = await database();
    const pairings = db.collection<Pairing>("piPairings");
    if (input?.mode === "pair") {
      const code = typeof input.code === "string" ? input.code.trim().toLowerCase() : "";
      if (!matches(code, pairingCode(token))) return json({ error: "pi_invalid_pairing_code" }, 400);
      const now = new Date();
      const slot = Date.now();
      try {
        await pairings.updateOne({
          _id: pairingId, expiresAt: { $lte: now },
        }, { $set: { ownerId: user._id, slot, expiresAt: new Date(now.getTime() + 15 * 60 * 1000) } },
        { upsert: true });
      } catch (error) {
        if ((error as { code?: number }).code === 11000) return json({ error: "pi_pairing_in_use_or_used" }, 409);
        throw error;
      }
      await db.collection<CameraControl>("piCameraControls").updateOne({ _id: pairingId }, {
        $set: { ownerId: user._id, enabled: false, updatedAt: now, expiresAt: now },
      }, { upsert: true });
      return json({ paired: true });
    }
    if (input?.mode === "unpair") {
      const now = new Date();
      await Promise.all([
        pairings.updateOne({ ...pairingFilter(), ownerId: user._id }, { $set: { expiresAt: now } }),
        db.collection<CameraControl>("piCameraControls").updateOne({ _id: pairingId, ownerId: user._id }, {
          $set: { enabled: false, updatedAt: now, expiresAt: now },
        }),
      ]);
      return json({ paired: false });
    }
    const pairing = await pairings.findOne({ ...pairingFilter(), ownerId: user._id });
    if (!pairing) return json({ error: "pi_not_paired" }, 403);
    let enrollment: Capture["enrollment"] = null;
    let speechText: string | undefined;
    let memoryId: ObjectId | undefined;
    if (input?.mode === "enroll") {
      const name = typeof input.name === "string" ? input.name.trim() : "";
      const relationship = typeof input.relationship === "string" ? input.relationship.trim() : "";
      if (!name || !relationship || name.length > 80 || relationship.length > 80) {
        return json({ error: "name_and_relationship_required" }, 400);
      }
      if (input.personId != null && (typeof input.personId !== "string" || !ObjectId.isValid(input.personId))) {
        return json({ error: "not_found" }, 404);
      }
      enrollment = { name, relationship, personId: input.personId ? new ObjectId(input.personId) : null };
    } else if (input?.mode === "speak") {
      speechText = typeof input.text === "string" ? input.text.trim() : "";
      if (!speechText || speechText.length > 1200) return json({ error: "invalid_speech_text" }, 400);
    } else if (input?.mode === "play_recording") {
      if (typeof input.memoryId !== "string" || !ObjectId.isValid(input.memoryId)) return json({ error: "not_found" }, 404);
      memoryId = new ObjectId(input.memoryId);
      const memory = await db.collection("memories").findOne({ _id: memoryId, ownerId: user._id });
      if (!(memory?.audioFileId instanceof ObjectId)) return json({ error: "not_found" }, 404);
    } else if (input?.mode && input.mode !== "recognize") {
      return json({ error: "invalid_capture_request" }, 400);
    }
    const jobs = db.collection<Capture>("piCaptures");
    const requestId = new ObjectId();
    const now = new Date();
    const jobFields = {
      requestId, pairSlot: pairing.slot, state: "queued" as const, enrollment,
      expiresAt: new Date(now.getTime() + (speechText || memoryId ? 120000 : 15000)),
      ...(speechText ? { speechText } : {}),
      ...(memoryId ? { memoryId } : {}),
    };
    try {
      await jobs.updateOne({
        _id: user._id, $or: [{ state: "done" }, { expiresAt: { $lte: now } }, { pairSlot: { $ne: pairing.slot } }],
      }, {
        $set: jobFields,
        $unset: { result: "", ...(speechText ? {} : { speechText: "" }), ...(memoryId ? {} : { memoryId: "" }) },
      }, { upsert: true });
    } catch (error) {
      if ((error as { code?: number }).code === 11000) return json({ error: "pi_capture_busy" }, 409);
      throw error;
    }
    return json({ id: requestId.toHexString() }, 202);
  }

  if (!matches(authorization, `Bearer ${token}`)) {
    return json({ error: "unauthorized" }, 401);
  }
  const body = await request.json().catch(() => null) as {
    action?: string; id?: string; status?: string; personId?: string; score?: number;
    embedding?: unknown; modelVersion?: string;
  } | null;
  const db = await database();
  const jobs = db.collection<Capture>("piCaptures");
  const now = new Date();
  const slot = pairingSlot();
  const pairing = await db.collection<Pairing>("piPairings").findOne(pairingFilter());
  if (!pairing) return body?.action === "claim" ? json({ id: null, slot, paired: false, preview: false }) : json({ error: "pi_capture_expired" }, 404);
  const { ownerId } = pairing;
  if (body?.action === "claim") {
    const preview = await db.collection<CameraControl>("piCameraControls").findOne({
      _id: pairingId, ownerId, enabled: true, expiresAt: { $gt: now },
    }, { projection: { _id: 1 } });
    const job = await jobs.findOneAndUpdate(
      { _id: ownerId, pairSlot: pairing.slot, state: "queued", expiresAt: { $gt: now } },
      { $set: { state: "running", expiresAt: new Date(now.getTime() + 120000) } },
      { returnDocument: "after" },
    );
    if (job?.memoryId) await jobs.updateOne({ _id: ownerId, requestId: job.requestId }, { $set: { expiresAt: new Date(now.getTime() + 600000) } });
    if (!job) return json({ id: null, slot, paired: true, preview: !!preview });
    const id = job.requestId.toHexString();
    if (job.memoryId) return json({ id, slot, paired: true, preview: !!preview, mode: "play_recording" });
    if (job.speechText) return json({ id, slot, paired: true, preview: !!preview, mode: "speak", text: job.speechText });
    if (job.enrollment) return json({ id, slot, paired: true, preview: !!preview, mode: "enroll" });
    const people = await db.collection<PiPerson>("people").find({ ownerId: ownerId }, {
      projection: { name: 1, relationship: 1, templates: 1 },
    }).toArray();
    return json({
      id, slot, paired: true, preview: !!preview, mode: "recognize", people: people.map((person) => ({
        id: person._id.toHexString(), name: person.name, relationship: person.relationship,
        templates: (person.templates ?? []).filter((template) => template.modelVersion === MODEL_VERSION)
          .map((template) => template.embedding),
      })).filter((person) => person.templates.length > 0),
    });
  }
  if (body?.action !== "finish" || typeof body.id !== "string" || !ObjectId.isValid(body.id)
      || typeof body.status !== "string" || !(resultStatuses.has(body.status) || body.status === "enrolled")) {
    return json({ error: "invalid_capture_result" }, 400);
  }
  const requestId = new ObjectId(body.id);
  const filter = { _id: ownerId, pairSlot: pairing.slot, requestId, state: "running" as const, expiresAt: { $gt: now } };
  const job = await jobs.findOne(filter);
  if (!job) return json({ error: "pi_capture_expired" }, 404);
  if (job.speechText || job.memoryId) {
    if (body.status !== "spoken" && body.status !== "speech_failed") {
      return json({ error: "invalid_speech_result" }, 400);
    }
    const result = { status: body.status, person: null, score: 0, model_version: MODEL_VERSION, thresholdStatus: "" };
    const updated = await jobs.updateOne(filter, { $set: {
      state: "done", result, expiresAt: new Date(now.getTime() + 60000),
    } });
    return updated.matchedCount ? json({ ok: true }) : json({ error: "pi_capture_expired" }, 404);
  }
  if (job.enrollment) {
    let status = body.status;
    let person = null;
    if (status === "enrolled") {
      const { embedding, modelVersion } = body;
      if (modelVersion !== MODEL_VERSION || !Array.isArray(embedding) || embedding.length !== 128
          || !embedding.every((value) => typeof value === "number" && Number.isFinite(value) && Math.abs(value) <= 1.01)
          || Math.abs(embedding.reduce((sum, value) => sum + value * value, 0) - 1) > 0.02) {
        status = "capture_failed";
      } else {
        const { name, relationship, personId } = job.enrollment;
        const id = personId ?? requestId;
        const people = db.collection<PiPerson>("people");
        const template = { embedding, modelVersion: MODEL_VERSION, createdAt: now, captureId: requestId };
        if (personId) {
          const updated = await people.updateOne({
            _id: id, ownerId: ownerId,
            templates: { $not: { $elemMatch: { $or: [
              { captureId: requestId }, { modelVersion: { $ne: MODEL_VERSION } },
            ] } } },
          }, { $push: { templates: template }, $set: { name, relationship, updatedAt: now } });
          if (!updated.matchedCount && !await people.findOne({
            _id: id, ownerId: ownerId, "templates.captureId": requestId,
          }, { projection: { _id: 1 } })) status = "pi_enrollment_unavailable";
        } else {
          await people.updateOne({ _id: id, ownerId: ownerId }, { $setOnInsert: {
            ownerId: ownerId, name, relationship, templates: [template], createdAt: now, updatedAt: now,
          } }, { upsert: true });
        }
        if (status === "enrolled") person = { id: id.toHexString(), name, relationship };
      }
    } else if (!["no_face", "multiple_faces", "capture_failed"].includes(status)) status = "capture_failed";
    const updated = await jobs.updateOne(filter, { $set: {
      state: "done", result: { status, person, score: 0, model_version: MODEL_VERSION, thresholdStatus: "" },
      expiresAt: new Date(now.getTime() + 60000),
    } });
    return updated.matchedCount ? json({ ok: true }) : json({ error: "pi_capture_expired" }, 404);
  }
  if (body.status === "enrolled") return json({ error: "invalid_capture_result" }, 400);
  const row = body.status === "known" && typeof body.personId === "string" && ObjectId.isValid(body.personId)
    ? await db.collection("people").findOne({ _id: new ObjectId(body.personId), ownerId: ownerId },
      { projection: { name: 1, relationship: 1 } })
    : null;
  const person = row ? { id: row._id.toHexString(), name: String(row.name), relationship: String(row.relationship) } : null;
  const status = body.status === "known" && !person ? "unknown" : body.status;
  const score = typeof body.score === "number" && Number.isFinite(body.score)
    ? Math.max(-1, Math.min(1, body.score)) : 0;
  const result = { status, person, score, model_version: MODEL_VERSION, thresholdStatus: "provisional_not_calibrated" };
  if (status !== "capture_failed") {
    await db.collection("recognitions").updateOne({ _id: requestId }, { $setOnInsert: {
      ownerId: ownerId, personId: person ? new ObjectId(person.id) : null,
      personName: person?.name ?? null, status, score, modelVersion: MODEL_VERSION,
      thresholdStatus: result.thresholdStatus, source: "raspberry_pi", createdAt: now,
    } }, { upsert: true });
  }
  const updated = await jobs.updateOne(filter, {
    $set: { state: "done", result, expiresAt: new Date(now.getTime() + 60000) },
  });
  return updated.matchedCount ? json({ ok: true }) : json({ error: "pi_capture_expired" }, 404);
}
