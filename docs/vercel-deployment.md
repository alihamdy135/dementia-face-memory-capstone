# Deploy with Vercel Services and MongoDB Atlas

The repository is configured as one Vercel multi-service project. The public Next.js website and API source is in `application/frontend`. The private FastAPI face-processing container is in `application/python-backend`. The root `vercel.json` points each service at its folder and binds the model service URL to the website at runtime. MongoDB Atlas is used by the Next.js API; the model service does not connect to MongoDB.

Vercel Services and the container runtime may have plan or runtime limits. Check your Vercel account before relying on this setup for a live service.

## Import the repository

1. Push the latest `main` branch to GitHub and refresh the repository scan on the Vercel import page.
2. Confirm the root `vercel.json` is present and choose **Import multi-service project**.
3. Keep the repository root as the project root. Do not change the project root to `application/frontend`; the Vercel configuration at repository root defines both services.
4. Expand **Environment Variables** before importing, or add the same values later in Project Settings → Environment Variables.

The `face-model` service is not publicly routed. Only the Next.js app is exposed to visitors. Its binding injects the URL into `MODEL_SERVICE_URL` at runtime.

## Add environment variables

Set these variables for the environments you will deploy. Use separate random secrets for production and preview where practical.

| Name | Value | Used by |
| --- | --- | --- |
| `MONGODB_URI` | Atlas application connection string from Atlas → Connect → Drivers. Replace the password placeholder with the database user's password. | Next.js app |
| `MONGODB_DB` | `dementia_face_memory` | Next.js app |
| `SESSION_SECRET` | A unique secret, at least 32 random bytes. Do not reuse the example or local development value. | Next.js app |
| `DEVICE_SYNC_TOKEN` | A separate long random token for optional Raspberry Pi event sync. | Next.js app |
| `PI_CAPTURE_TOKEN` | A separate random secret of at least 32 characters. Use the exact same value in Vercel and the paired Raspberry Pi's private environment file. | Next.js app and Raspberry Pi |
| `MODEL_SERVICE_TOKEN` | A long random token; set the identical value for Next.js and the `face-model` service. | Next.js app and face model |
| `MODEL_SERVICE_URL` | Provided automatically by the service binding in `vercel.json`. Do not set this manually in Vercel. | Next.js app |

Generate each random secret locally and paste it directly into Vercel's value field. Never put secrets in GitHub, `vercel.json`, a source file, or a message:

```bash
python3 -c 'import secrets; print(secrets.token_hex(32))'
```

Use the Atlas URI in `MONGODB_URI`. The code selects the database using `MONGODB_DB`; it defaults to `dementia_face_memory`. A typical Atlas URI looks like this:

```text
mongodb+srv://<database-user>:<url-encoded-password>@<cluster-host>/dementia_face_memory?retryWrites=true&w=majority
```

The Atlas password must be URL-encoded if it contains reserved characters. Do not share the completed URI in chat or commit it. In the Vercel form, the variable name is `MONGODB_URI` and the complete URI goes in its **Value** field.

The backend Dockerfile listens on port 80 by default, matching Vercel's container routing. `docker-compose.yml` overrides the port for local container use.

For the Raspberry Pi webcam bridge, deploy the website with `PI_CAPTURE_TOKEN` configured before starting the Pi service. If you change that secret later, redeploy the production project so the API receives its new value, then restart the Pi client. Pairing assigns the shared Pi to one signed-in account at a time. The account holder must explicitly start a preview or request one-frame recognition.

## Atlas network access

The Atlas cluster must accept connections from the Vercel runtime. Prefer a Vercel static egress IP or an appropriate private networking option when available on your plan. If the app cannot connect, check Atlas Network Access and Vercel outbound networking options. Avoid leaving a broad `0.0.0.0/0` rule enabled as a default.

## Before using a live deployment

- Confirm the deployment build includes both services and the service binding.
- Check the website health route and verify the model service can process an authorized test image.
- Confirm Pi pairing, camera capture, recognition, audio, and account scoping on the actual target hardware.
- Treat recognition as a suggestion and get consent before enrollment or recording.
