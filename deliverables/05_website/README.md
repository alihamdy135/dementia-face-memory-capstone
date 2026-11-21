# Website Source and Deployment

`website_source.zip` contains the English Next.js application, Next.js API routes, FastAPI face model service, Raspberry Pi runtime, configuration, and project documentation. It excludes `.env`, private data, FEI images/manifests, model weights, local databases, uploads, virtual environments, and build outputs.

The website uses Next.js for the interface/API, FastAPI for face processing, and MongoDB Atlas for persistence. The Pi model files are downloaded separately by the pinned SHA-256-verifying script.

The deployment and repository URLs are in [`links.txt`](links.txt). The deployment exists, but a prior browser login attempt showed HTTP 500; verify/fix the live deployment before sharing it as a working demo.
