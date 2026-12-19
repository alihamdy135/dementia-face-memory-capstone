# Memora — Personal Memory Assistant

Memora is a capstone prototype that helps a caregiver identify a person from an enrolled face and recall caregiver-provided facts and conversation notes. It is **not a medical device** and must not be used for diagnosis, safety decisions, or unsupervised care.

The system can use the browser camera or a paired Raspberry Pi camera. A caregiver must confirm any suggested identity before using personal information or recording a conversation.

## How it works

1. A caregiver creates a private account and adds a person's name, relationship, and consented face images.
2. The face service detects a face with YuNet, creates an SFace embedding, and compares it with the enrolled templates.
3. The app shows a match suggestion or an unknown/ambiguous result. It does not infer a person's relationship from their face.
4. After confirming the identity, the caregiver can review saved notes and optionally record a consented voice note. Recordings are timestamped in the account's conversation history.
5. With the Raspberry Pi option, the Pi captures frames and sends camera preview or recognition requests through the paired website workflow.

## Project layout

```text
application/
  frontend/          Next.js website and API routes
  python-backend/    FastAPI face service, recognition package, and tests
pi/                   Raspberry Pi camera, recognition, audio, and website bridge scripts
training/
  notebooks/         Place future model-training or experiment notebooks here
docs/                 Deployment and consented-data guidance
reports/public/       Anonymized aggregate benchmark reports and figures
deliverables/          Capstone handoff documents and hardware materials
vercel.json            Vercel multi-service configuration (kept at repository root)
```

The Vercel configuration stays at the repository root. It points the website service to `application/frontend` and the private face service to `application/python-backend`.

## Model and training status

The current face pipeline uses **pretrained YuNet and SFace models**. It does not train or fine-tune model weights. Enrolling a person adds that person's face embedding to the private gallery; it does not change the detector or recognition model. The `training/notebooks/` folder is prepared for future notebooks, but no training notebook is included because the current project has no model-training workflow.

The FEI Face Database was used for a fixed-image benchmark, not to train YuNet or SFace. On the locked test split, the published result is 98.6% known-person Top-1 accuracy (493/500), Macro F1 99.22%, and unknown FPIR 0% (0/700), using a threshold selected on a separate validation split. This is **not** a result for the live camera, Raspberry Pi, or real caregiver use. FEI images and identity manifests are excluded because they cannot be redistributed. See the [benchmark report](reports/public/README.md) and [data guidance](docs/data-collection.md).

## Run locally

Requirements: Node.js 20.9+, Python 3.10+, MongoDB (local or Docker), and the dependencies listed in each application package.

From the repository root, make local environment files from the example and replace all placeholder secrets with random values. Never commit the resulting files:

```bash
cp .env.example application/frontend/.env.local
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ./application/python-backend
python application/python-backend/models/download_models.py
npm --prefix application/frontend install
docker compose up -d mongodb
```

Start the private face service in one terminal:

```bash
source .venv/bin/activate
uvicorn face_memory.http_service:app --host 127.0.0.1 --port 8001 --workers 1
```

Start the website in another terminal:

```bash
npm --prefix application/frontend run dev
```

Open [http://localhost:3000](http://localhost:3000). For local development, set `MODEL_SERVICE_URL=http://127.0.0.1:8001` in `application/frontend/.env.local`. The service downloads the pinned YuNet and SFace model files locally and checks their SHA-256 hashes; the model binaries are not committed.

Optional Whisper transcription requires FFmpeg, `openai-whisper`, and `scipy`. It is not required for face recognition.

## Raspberry Pi

The Pi can perform local recognition and can connect to the website when configured and paired. Follow the [Pi setup and operation guide](pi/README.md) for hardware checks, software installation, camera selection, audio output, and website connection. Check the connected device path before running capture; camera names can vary.

## Evaluation

Use the [consented data-collection guide](docs/data-collection.md) before collecting or evaluating any person images. The Python package provides evaluation commands for a separate gallery, validation set, and locked test set. Keep images, manifests, per-run reports, face embeddings, and consent records under private local storage.

The published benchmark only describes its stated dataset and image-level protocol. It does not establish a real-world accuracy, privacy, reliability, latency, or 30 FPS result for the application or Pi.

## Website and deployment

- [Memora website](https://dementia-face-memory-capstone.vercel.app/)
- [Project overview](https://dementia-face-memory-capstone.vercel.app/project)
- [Vercel deployment guide](docs/vercel-deployment.md)
- The repo's root `vercel.json` configures the public Next.js service and private Python face service.

## Privacy and licenses

- Face embeddings are biometric data. Protect the database and devices with access controls, and do not commit personal photos, embeddings, database backups, voice recordings, or person-export files.
- Get informed consent before enrolling a person or recording a conversation. Confirm a match before speaking about the person or using their notes.
- Keep secrets in local environment files or Vercel environment settings. `.env.example` contains placeholders only.
- The FEI images, original archive, and detailed identity manifest are not included. The public aggregate reports use anonymized labels.
- YuNet and SFace model sources and licenses are documented in `application/python-backend/models/`. Model binaries are downloaded locally and excluded from GitHub.
- The repository is already public. Review any new data or generated output for personal information before adding it.
