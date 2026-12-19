# Application

This folder contains the website and its Python face-recognition service.

- `frontend/`: Next.js pages, browser UI, API routes, static assets, and JavaScript package files.
- `python-backend/`: FastAPI service and reusable Python face-memory package.

The Vercel multi-service configuration is kept at the repository root. Its app service points to `application/frontend`; the private face-model service points to `application/python-backend`. For local setup, follow the root [README](../README.md) and [deployment guide](../docs/vercel-deployment.md).
