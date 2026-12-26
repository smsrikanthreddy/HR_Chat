---
name: cloud-run-deploy
description: >-
  Use this skill when the user asks to containerize a repository, create
  Dockerfiles or Cloud Build configs, deploy one or more services to Google
  Cloud Run (free-tier friendly), or delete old container images from Artifact
  Registry.
---

# Cloud Run Deploy & Image Cleanup

End-to-end runbook for taking a repository, generating minimal Dockerfiles and
Cloud Build configs, deploying to Google Cloud Run, and cleaning up old
Artifact Registry images to stay within free-tier storage limits.

## 1. Inspect Repo & Prerequisites

1. Inspect the repository layout to identify:
   - Single-service vs. multi-service (e.g., `backend/` + `frontend/`).
   - Runtime & dependencies (`requirements*.txt`, `pyproject.toml`, `package.json`).
   - Required environment variables (from `.env.example` or config files) — never bake `.env` or secrets into images.
   - Any heavy ML dependencies (e.g., `torch`, `sentence-transformers`) that benefit from CPU-only wheels and build-time model caching.

2. Verify `gcloud` setup:
   ```sh
   gcloud auth list
   gcloud config get-value project
   ```
   Enable required APIs if not already enabled:
   ```sh
   gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
   ```
   Ensure an Artifact Registry Docker repository exists (default free-tier region `us-central1`):
   ```sh
   gcloud artifacts repositories describe hr-chat --location=us-central1 2>/dev/null || \
     gcloud artifacts repositories create hr-chat --repository-format=docker --location=us-central1
   ```

## 2. Create Container & Cloud Build Files (if missing)

1. **`.dockerignore`**: Exclude `.git/`, `.env`, `.env.*`, `.venv/`, `venv/`, `__pycache__/`, `*.py[cod]`, `.DS_Store`, and local-only data/docs folders not needed at runtime.
2. **Dockerfile(s)**:
   - Use a slim base image (e.g., `python:3.12-slim`).
   - Listen on `0.0.0.0:${PORT:-8080}` via `sh -c` so Cloud Run's injected `$PORT` is respected.
   - For PyTorch + SentenceTransformers backends, install CPU-only `torch` first (`--index-url https://download.pytorch.org/whl/cpu`) and pre-download the embedding model during `docker build` to speed up cold starts.
   - Split `requirements.backend.txt` and `requirements.frontend.txt` when deploying separate services so the frontend image stays small.
3. **Cloud Build config (`cloudbuild.<service>.yaml` or `cloudbuild.yaml`)**:
   ```yaml
   steps:
     - name: gcr.io/cloud-builders/docker
       args: [build, -f, Dockerfile.backend, -t, "${_IMAGE}", .]
   images:
     - "${_IMAGE}"
   ```

## 3. Build & Deploy to Cloud Run

1. Build remotely using `--region=us-central1` (avoids global `<PROJECT_ID>_cloudbuild` bucket permission collisions):
   ```sh
   PROJECT_ID=$(gcloud config get-value project)
   gcloud builds submit \
     --region=us-central1 \
     --config=cloudbuild.<service>.yaml \
     --substitutions=_IMAGE=us-central1-docker.pkg.dev/$PROJECT_ID/<REPO>/<IMAGE>:latest .
   ```
2. Deploy with free-tier-friendly defaults (`--min-instances=0`, `--max-instances=2`):
   ```sh
   gcloud run deploy <SERVICE_NAME> \
     --image=us-central1-docker.pkg.dev/$PROJECT_ID/<REPO>/<IMAGE>:latest \
     --region=us-central1 \
     --platform=managed \
     --allow-unauthenticated \
     --memory=1Gi \
     --cpu=1 \
     --min-instances=0 \
     --max-instances=2 \
     --set-env-vars="KEY1=VAL1,KEY2=VAL2"
   ```
   - Use `--memory=512Mi` for lightweight frontends; `--memory=1Gi` for ML/embedding backends.
   - When deploying both backend and frontend, deploy the backend first, capture its Service URL, and pass it as `BACKEND_URL` to the frontend.

## 4. Delete Old Images in Artifact Registry

Artifact Registry's free tier is **0.5 GB/month**. After deploying a new image, clean up older image digests while keeping the latest version(s) using [cleanup_old_images.sh](./scripts/cleanup_old_images.sh):

```sh
# Dry-run first to preview what will be deleted (keeps newest 1 digest per image)
./.agents/skills/cloud-run-deploy/scripts/cleanup_old_images.sh \
  --region=us-central1 --repo=hr-chat --keep=1 --dry-run

# Delete old digests
./.agents/skills/cloud-run-deploy/scripts/cleanup_old_images.sh \
  --region=us-central1 --repo=hr-chat --keep=1
```

If no older digests exist, the script exits cleanly with a message.

## 5. Verify Deployment

1. Confirm the service URL and ready status:
   ```sh
   gcloud run services describe <SERVICE_NAME> --region=us-central1 --format='value(status.url)'
   ```
2. Hit `/health` (for APIs) and verify protected endpoints return `401` when called without credentials.
3. Open the frontend URL and run one end-to-end authenticated request.
