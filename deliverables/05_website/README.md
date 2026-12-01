# Memora Website Source and Deployment

The public project overview at `/project` presents the hardware photos, wiring diagram, YuNet and SFace inference pseudocode, and a printable QR code. The app is branded **Memora**.

The live site is `https://dementia-face-memory-capstone.vercel.app/`. The project page and downloadable QR code are at `https://dementia-face-memory-capstone.vercel.app/project` and `https://dementia-face-memory-capstone.vercel.app/memora-qr.png`. A print-ready copy is [`Memora-Website-QR.png`](Memora-Website-QR.png).

`website_source.zip` contains the English Next.js application, Next.js API routes, FastAPI face model service, Raspberry Pi runtime, configuration, and project documentation. It excludes `.env`, private data, FEI images/manifests, model weights, local databases, uploads, virtual environments, and build outputs.

The website uses Next.js for the interface/API, FastAPI for face processing, and MongoDB Atlas for persistence. The Pi model files are downloaded separately by the pinned SHA-256-verifying script.

The project page separates the public hardware/model explanation from the private sign-in workspace. The QR code opens the public project page; the **Open the Memora app** button leads to the sign-in screen.
