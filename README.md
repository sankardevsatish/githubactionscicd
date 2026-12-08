# githubactionscicd

This repo has a small static website and the CI/CD pipeline that ships it.

The site is a Python Flask app packaged as a Docker image. Every change goes through a GitHub Actions pipeline that builds the image, runs it, tests it, and, once it's on `main`, pushes it to a private Azure Container Registry (ACR).

Deployment to Kubernetes is handled separately in [platform-devops](https://github.com/sankardevsatish/platform-devops), which picks up each new image from ACR.

## Pipeline flow

```mermaid
flowchart TD
    A[Developer pushes code] --> B{Only .md files changed?}
    B -->|Yes| Z[Pipeline skipped]
    B -->|No| C

    subgraph T["Job 1: Build and test image (every branch and PR)"]
        C[Check out code] --> D[docker build]
        D --> E[Start container]
        E --> F[Test the website]
        F --> G[Check it runs as non-root]
    end

    G --> H{Branch is main?}
    H -->|No| Y[Done: tests only]
    H -->|Yes| I

    subgraph P["Job 2: Push to ACR (main only)"]
        I[Check ACR settings] --> J[Set up QEMU and Buildx]
        J --> K[Sign in to Azure with OIDC]
        K --> L[Build for amd64 and arm64]
        L --> M[Push 3 tags]
    end

    M --> N[(Azure Container Registry)]

    classDef job fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef reg fill:#ffedd5,stroke:#ea580c,color:#7c2d12
    class C,D,E,F,G,I,J,K,L,M job
    class N reg
```

## The application

| File | What it does |
|---|---|
| `static-site/app.py` | Flask app with two routes: `/` renders the home page, `/health` returns `{"status":"ok"}` for health checks |
| `static-site/attractions.py` | The content shown on the page. Edit this to change the cards |
| `static-site/templates/index.html` | Page layout |
| `static-site/templates/_art.html` | Small inline SVG illustrations used on each card |
| `static-site/static/style.css` | Styling |
| `static-site/requirements.txt` | Flask and gunicorn |
| `static-site/Dockerfile` | Builds the image |

### The Docker image

- Based on `python:3.13-slim` to keep it small.
- Dependencies are installed before the code is copied, so rebuilds after a code change are fast (the pip layer is cached).
- Runs as a non-root user (`appuser`).
- Served by **gunicorn** with 2 workers on port **8000**, not Flask's dev server.
- Has a Docker `HEALTHCHECK` that calls `/health` every 30 seconds.

## The pipeline

File: `.github/workflows/docker-acr.yml`

### When it runs

| Event | What happens |
|---|---|
| Push to any branch | Build and test |
| Pull request into `main` | Build and test |
| Merge to `main` | Build and test, then push to ACR |
| Manual run (`workflow_dispatch`) | Same as above for the chosen branch |
| Only `.md` files changed | Nothing. Documentation changes don't trigger a build |

If you push twice quickly to a feature branch, the older run is cancelled. Runs on `main` are never cancelled, so every merge gets its image.

### Job 1: Build and test image

Runs on every branch. Everything happens on the same runner, so nothing is passed between jobs.

1. **Build** the image with `docker build`.
2. **Start** it as a container on port 8080.
3. **Test** the running site with `curl`:
   - waits until `/health` responds (up to 20 seconds)
   - `/health` returns `"status":"ok"`
   - the home page loads with its heading and content
   - the stylesheet loads
   - an unknown page returns `404`
4. **Security check**: the container must not run as root.
5. If anything fails, the container logs are printed. The container is always removed at the end.

If any step fails, the pipeline stops and nothing gets pushed.

### Job 2: Push to ACR

Runs only on `main`, and only after Job 1 passes.

1. **Checks the settings**: fails early with a clear message if any Azure value is missing.
2. **Sets up QEMU and Docker Buildx**, which lets an Intel GitHub runner also build ARM images.
3. **Signs in to Azure** using OIDC. GitHub and Azure trust each other directly, so no password is stored anywhere.
4. **Builds for two CPU types** in one go:
   - `linux/amd64`: Intel/AMD machines and most cloud VMs
   - `linux/arm64`: Apple Silicon Macs (like the minikube cluster this runs on) and ARM servers
5. **Pushes to ACR** with three tags and writes them to the run summary.

### Image tags

Every merge to `main` pushes the same image under three tags:

| Tag | Example | Used for |
|---|---|---|
| `main-<timestamp>-<sha>` | `main-20261205101500-abc1234` | Deployments. The timestamp makes tags sortable, so the newest one is easy to find. Flux deploys this one |
| `<full commit sha>` | `abc1234…` | Finding the exact image for a commit |
| `latest` | `latest` | Quick manual pulls |

## Setup

The pipeline needs these in **Settings > Secrets and variables > Actions**:

| Name | Type | What it is |
|---|---|---|
| `ACR_NAME` | Variable | Registry name, e.g. `myregistry` |
| `AZURE_CLIENT_ID` | Secret | App registration used by the pipeline |
| `AZURE_TENANT_ID` | Secret | Azure tenant |
| `AZURE_SUBSCRIPTION_ID` | Secret | Azure subscription |

On the Azure side, the app registration needs a federated credential for this repo's `main` branch and the `AcrPush` role on the registry.

## Run it locally

With Docker:

```bash
docker build -t static-site ./static-site
docker run --rm -p 8080:8000 static-site
```

Open http://localhost:8080. Health check: http://localhost:8080/health

Without Docker:

```bash
cd static-site
pip install -r requirements.txt
python app.py
```

This runs on http://127.0.0.1:8000.

## Making a change

1. Create a branch from `main` and make your change.
2. Push it. The pipeline builds and tests it.
3. Open a pull request. Tests run again on the PR.
4. Merge. The pipeline pushes a new image to ACR, and platform-devops deploys it.
