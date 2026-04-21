# Agentic Platform Engineering — POC

A hands-on demo of the three-act agentic platform engineering model from the
[Microsoft blog post](https://devblogs.microsoft.com/all-things-azure/agentic-platform-engineering-with-github-copilot/).

Instead of GitHub Copilot Extensions (which require an enterprise plan), this POC uses the **Claude API** — same agentic loop pattern, no vendor lock-in.

---

## What Was Built and Why

### The Sample App (`app/`)

A tiny Python web server with `/health` and `/ready` endpoints. This is the "workload" — the thing running in Kubernetes that can break. It is packaged in a Docker container so Kubernetes can run it.

---

### Kubernetes Manifests (`k8s/`)

Four config files that tell Kubernetes how to run the app:

- **namespace.yaml** — creates an isolated space called `demo-app`
- **deployment.yaml** — the healthy version: 2 copies of the app, with proper resource limits and health checks
- **service.yaml** — makes the app reachable inside the cluster
- **broken-deployment.yaml** — intentionally broken version (bad image tag, too-tight memory limits) used to simulate a real failure for the demo

---

### Argo CD Config (`argocd/app.yaml`)

Tells Argo CD to watch your GitHub repo and automatically sync whatever is in the `k8s/` folder to the cluster. When you push a change to GitHub, Argo CD picks it up and applies it. If the app goes degraded, Argo CD detects it.

---

### The Cluster Doctor Agent (`cluster-doctor/`)

This is the main piece. Two files:

**`tools.py`** — defines the "hands" of the agent. It gives Claude six real tools it can call:
- List pods and their status
- Read pod logs
- Get deployment details
- Fetch Kubernetes events
- Run `kubectl describe pod`
- Propose a fix (writes it to disk, never applies it)

**`doctor.py`** — the brain. It runs a loop: send a message to Claude → Claude calls a tool → we run the tool → send the result back to Claude → repeat until Claude says it is done and proposes a fix. This is the "agentic loop" pattern.

---

### GitHub Actions Workflows (`.github/workflows/`)

**`standards-check.yml`** — runs automatically on every code push. It checks that every Kubernetes manifest has resource limits, health probes, and that Dockerfiles are written correctly. If anything is missing, the push fails with a clear error.

**`cluster-doctor.yml`** — runs the Cluster Doctor agent in CI. You can trigger it manually from the GitHub Actions tab, or in a real setup it gets triggered automatically by Argo CD when a deployment breaks. After the agent finishes, the workflow opens a Pull Request with the proposed fix so a human can review and approve it.

---

### Setup Scripts (`scripts/`)

Three shell scripts to make the demo easy to run:

- **`setup-cluster.sh`** — creates a local Kubernetes cluster on your laptop, builds the Docker image, and deploys the app
- **`install-argocd.sh`** — installs Argo CD on that cluster and prints the login password
- **`simulate-failure.sh`** — applies the broken deployment to put the app into a failure state, ready for the Cluster Doctor to diagnose

---

### The Full Demo Flow

1. Run `setup-cluster.sh` → healthy app running locally
2. Run `simulate-failure.sh` → app breaks (bad image tag)
3. Run `doctor.py` → Claude investigates the cluster, figures out the image tag is wrong, proposes a YAML fix
4. The fix is printed and written to a file — **nothing is applied automatically**
5. In the GitHub Actions version, that fix becomes a Pull Request that a human merges

The key point for your team: **the agent reasons, but a human decides**. The agent never touches the cluster directly.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      GitHub Repository                      │
│                                                             │
│  ┌──────────────────┐      ┌──────────────────────────┐    │
│  │  GitHub Actions   │      │   Pull Request (fix)     │    │
│  │  (Act 2 + Act 3)  │      │   (human approval gate)  │    │
│  └────────┬─────────┘      └──────────────────────────┘    │
└───────────┼─────────────────────────────────────────────────┘
            │ triggers
            ▼
┌───────────────────────┐     ┌─────────────────────────────┐
│   Cluster Doctor       │────▶│   Claude claude-opus-4-6    │
│   (doctor.py)          │◀────│   Agentic loop (tool use)   │
└───────────┬───────────┘     └─────────────────────────────┘
            │ kubectl / k8s API
            ▼
┌───────────────────────┐     ┌─────────────────────────────┐
│   Kubernetes          │◀────│   Argo CD                   │
│   (kind / AKS)        │     │   (GitOps sync + health)    │
└───────────────────────┘     └─────────────────────────────┘
```

---

## The Three Acts

| Act | What it shows | Where it lives |
|-----|--------------|----------------|
| **Act 1** — Platform Awareness | Agent understands your infra by reading real cluster state | `cluster-doctor/tools.py` — agent calls k8s API directly |
| **Act 2** — Standards Enforcement | Every push is validated automatically | `.github/workflows/standards-check.yml` |
| **Act 3** — Cluster Doctor | Agent diagnoses degraded deployments and proposes a fix | `cluster-doctor/doctor.py` + `.github/workflows/cluster-doctor.yml` |

---

## Services You Need

| Service | Purpose | Cost |
|---------|---------|------|
| **GitHub** | Repo hosting + GitHub Actions | Free tier works |
| **Anthropic** | Claude API key for the Cluster Doctor agent | Pay-per-use; a full demo run costs ~$0.05 |
| **kind** (local tool, no account) | Local Kubernetes cluster — no Azure needed for the demo | Free |
| **Argo CD** | GitOps deployment + health monitoring | Free, open-source |
| **Azure / AKS** | Production Kubernetes (optional) | Only needed for a cloud demo |

---

## Prerequisites

```bash
brew install kind kubectl docker
pip install -r cluster-doctor/requirements.txt
```

---

## Step-by-Step Setup

### 1. Clone and configure

```bash
git clone https://github.com/YOUR_ORG/agentic-platform-poc
cd agentic-platform-poc
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY
```

### 2. Bootstrap the local cluster and deploy the app

```bash
chmod +x scripts/*.sh
./scripts/setup-cluster.sh
```

Verify it is working:
```bash
kubectl port-forward svc/demo-app 8080:80 -n demo-app &
curl http://localhost:8080/
# Expected: {"service":"demo-app","status":"healthy",...}
```

### 3. Install Argo CD (optional, for full GitOps demo)

```bash
./scripts/install-argocd.sh
```

Then update `argocd/app.yaml` with your repo URL and apply it:
```bash
kubectl apply -f argocd/app.yaml
```

### 4. Set up GitHub repository secrets

In your GitHub repo → Settings → Secrets → Actions, add:

| Secret | Value |
|--------|-------|
| `ANTHROPIC_API_KEY` | Your Anthropic API key |
| `KUBECONFIG_B64` | `base64 ~/.kube/config` (lets CI reach your cluster) |

---

## Demo Walkthrough

### Act 2: Standards Enforcement

Push any change to a branch and watch the `Standards Check` workflow run automatically.

To see it catch a violation, remove the `livenessProbe` from `k8s/deployment.yaml`, commit, and push.

### Act 3: Cluster Doctor

**Step 1 — Break the deployment:**
```bash
./scripts/simulate-failure.sh
```

**Step 2 — Run the Cluster Doctor locally:**
```bash
source .env
python cluster-doctor/doctor.py --namespace demo-app --app demo-app --verbose
```

Watch the agent:
1. List pods and spot the `ImagePullBackOff` state
2. Fetch events to confirm the bad image tag
3. Read the deployment spec
4. Propose a YAML patch (corrected image tag + adjusted resources)
5. Print the fix for human review — it never applies anything automatically

**Step 3 — Trigger via GitHub Actions:**
```
GitHub repo → Actions → "Cluster Doctor" → Run workflow
  namespace: demo-app
  app_name:  demo-app
```

The workflow runs the agent and opens a Pull Request with the proposed fix.

**Step 4 — Restore:**
```bash
kubectl apply -f k8s/deployment.yaml
```

---

## File Structure

```
.
├── app/                         # The sample workload (Flask API)
│   ├── main.py
│   ├── Dockerfile
│   └── requirements.txt
├── k8s/                         # Kubernetes manifests
│   ├── namespace.yaml
│   ├── deployment.yaml          # Healthy deployment
│   ├── service.yaml
│   └── broken-deployment.yaml   # Intentionally broken (for demo)
├── argocd/
│   └── app.yaml                 # Argo CD Application manifest
├── cluster-doctor/
│   ├── doctor.py                # Main agentic loop
│   ├── tools.py                 # kubectl/k8s tools exposed to the agent
│   └── requirements.txt
├── .github/workflows/
│   ├── standards-check.yml      # Act 2: validate every push
│   └── cluster-doctor.yml       # Act 3: diagnose + open PR
└── scripts/
    ├── setup-cluster.sh         # Bootstrap kind + deploy app
    ├── install-argocd.sh        # Install Argo CD
    └── simulate-failure.sh      # Break the deployment for demo
```
