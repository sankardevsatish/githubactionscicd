# githubactionscicd

A small Flask website about Kanyakumari, packaged as a Docker image. A GitHub Actions pipeline builds and tests it, and pushes the image to Azure Container Registry (ACR).

Deployment is handled separately in [platform-devops](https://github.com/sankardevsatish/platform-devops), where Flux picks up each new image and deploys it to Kubernetes.

## Flow

```mermaid
flowchart TD
    A[Developer] --> B[Application GitHub Repository]

    subgraph CI["GitHub Actions - CI"]
        C[Build Docker Image] --> D[Automated Testing]
        D --> E[Multi-Architecture Build]
        E --> F[Push Image]
    end

    B --> C
    F --> G[Azure Container Registry]

    subgraph FluxImage["Flux Image Automation"]
        H[Image Reflector Controller]
        I[ImagePolicy]
        J[Image Automation Controller]
        H --> I --> J
    end

    G --> H
    J -->|Update tag and commit via SSH| K[GitOps Repository]

    subgraph CD["Flux Continuous Delivery"]
        L[Source Controller]
        M[Kustomize Controller]
        N[Helm Controller]
        L --> M --> N
    end

    K --> L

    subgraph K8S["Minikube"]
        O[Kubernetes Deployment]
        P[Application Pods]
        Q[ClusterIP Service]
        O --> P
        Q --> P
    end

    N --> O
    G -->|Pull image| P
    R[User Browser] -->|Port Forwarding| Q

    classDef blue fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef green fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef orange fill:#ffedd5,stroke:#ea580c,color:#7c2d12

    class C,D,E,F blue
    class H,I,J,L,M,N green
    class G,K orange
```

## What's in here

```text
static-site/
  app.py, attractions.py   Flask app
  templates/, static/      HTML and CSS
  Dockerfile               Python 3.13 slim, gunicorn on port 8000, runs as non-root
.github/workflows/
  docker-acr.yml           the pipeline
```

## Pipeline

Two jobs:

1. **Build and test image** runs on every push and pull request (changes to only `.md` files like this README are skipped). It builds the image, starts it, and checks the health endpoint, the home page, the stylesheet and a 404 page. It also checks that the container doesn't run as root.
2. **Push to ACR** runs only on `main`, after the tests pass. It builds the image for both `amd64` and `arm64` (so it also runs on Apple Silicon) and pushes it straight to ACR.

Each push to `main` creates three tags:

| Tag | Why |
|---|---|
| `main-<timestamp>-<sha>` | sortable, this is the one Flux deploys |
| `<commit sha>` | find the image for an exact commit |
| `latest` | handy for a quick manual pull |

The pipeline signs in to Azure with OIDC, so no Azure password is stored in GitHub. It needs these repo settings:

- Variable: `ACR_NAME`
- Secrets: `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`

## Run it locally

```bash
docker build -t kanyakumari-tourism ./static-site
docker run --rm -p 8080:8000 kanyakumari-tourism
```

Then open http://localhost:8080. The health check is at `/health`.
