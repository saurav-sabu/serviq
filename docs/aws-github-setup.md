# AWS & GitHub Deployment Setup Guide

This guide walks through setting up AWS (Amazon Bedrock + EC2) and GitHub Actions (GHCR + `production` environment + self-hosted runner) to deploy **Serviq** using [.github/workflows/ci-cd.yaml](../.github/workflows/ci-cd.yaml).

---

## 1. AWS Setup

### 1.1 Enable Amazon Bedrock Models (`us-east-1`)
1. Open the AWS Console in **`us-east-1`** and go to **Amazon Bedrock → Model access**.
2. Ensure access is enabled for:
   - `amazon.nova-lite-v1:0` (chat model)
   - `amazon.titan-embed-text-v2:0` (1024-dimension embeddings)

### 1.2 Create IAM Credentials for Bedrock
1. Go to **IAM → Users → Create user** (e.g., `serviq-app-user`).
2. Attach a policy granting Bedrock invocation permissions:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": [
           "bedrock:InvokeModel",
           "bedrock:InvokeModelWithResponseStream"
         ],
         "Resource": [
           "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-lite-v1:0",
           "arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0"
         ]
       }
     ]
   }
   ```
3. Under **Security credentials**, create an **Access key** (`AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`).

> [!NOTE]
> If your AWS account belongs to an AWS Organization with a Service Control Policy (SCP) that blocks Amazon ECR (`ecr:GetAuthorizationToken`), you do not need ECR—the CI/CD pipeline uses GitHub Container Registry (`ghcr.io`) instead.

### 1.3 Launch the EC2 Instance
In **EC2 → Instances → Launch instance** (`us-east-1`):
- **Name:** `serviq-ec2`
- **AMI:** Ubuntu Server 24.04 LTS (**64-bit x86** — must be `x64` to match `runs-on: [self-hosted, linux, x64, serviq-ec2]`)
- **Instance type:** `t3.small` (2 vCPU, 2 GiB RAM) or `t3.medium` (2 vCPU, 4 GiB RAM)
- **Storage:** `20 GB` or `30 GB` `gp3`
- **Key pair:** Create or select a `.pem` key pair for SSH access
- **Security Group (Inbound rules):**
  - `SSH (22)` → **My IP**
  - `Custom TCP (8000)` → **0.0.0.0/0** *(or your IP, to access the UI/API)*

### 1.4 Install Docker on EC2
SSH into your EC2 instance (`ssh -i your-key.pem ubuntu@<EC2_PUBLIC_IP>`) and run:

```bash
sudo apt-get update
sudo apt-get install -y docker.io curl

# Allow the ubuntu user (and the GitHub runner service) to run Docker without sudo
sudo usermod -aG docker "$USER"
newgrp docker

docker --version
```

### 1.5 Approximate AWS Cost (`us-east-1`)
- **`t3.small`** (2 GiB RAM): ~\$15.18/month (`$0.0208/hr`) + 20 GB `gp3` (\$1.60/month) ≈ **~\$16.80/month**
- **`t3.medium`** (4 GiB RAM): ~\$30.37/month (`$0.0416/hr`) + 20 GB `gp3` (\$1.60/month) ≈ **~\$32.00/month**
- **Bedrock:** \$0.06 / 1M input tokens & \$0.24 / 1M output tokens (`amazon.nova-lite-v1:0`); \$0.02 / 1M input tokens (`amazon.titan-embed-text-v2:0`)
- **Cost tip:** Stop the EC2 instance when not demoing to pay only for EBS storage (~\$1.60/month).

---

## 2. GitHub Setup

### 2.1 Enable Workflow Permissions for GHCR
1. Open your GitHub repository → **Settings → Actions → General**.
2. Under **Workflow permissions**, select **Read and write permissions** and click **Save**.
3. If a `serviq` package already exists under **Your GitHub Profile → Packages**, open **Package settings → Manage Actions access** and add `saurav-sabu/serviq` with **Write** access.

### 2.2 Register the Self-Hosted Runner on EC2
1. Open **Settings → Actions → Runners → New self-hosted runner**.
2. Select **Linux** and **x64**.
3. On your EC2 instance, download and extract the runner into `~/actions-runner` using the commands shown by GitHub.
4. Configure the runner with the **`serviq-ec2`** label:
   ```bash
   ./config.sh --url https://github.com/<YOUR_ORG_OR_USER>/serviq --token <RUNNER_TOKEN> --labels serviq-ec2
   ```
5. Install and start the runner as a systemd service so it stays online after you close SSH (and restarts automatically on reboot):
   ```bash
   sudo ./svc.sh install
   sudo ./svc.sh start
   sudo ./svc.sh status
   ```
6. Confirm the runner shows **Idle** (green) in **GitHub → Settings → Actions → Runners** with labels `self-hosted`, `linux`, `x64`, `serviq-ec2`.

> [!IMPORTANT]
> If you added `$USER` to the `docker` group *after* installing the runner service, run `sudo ./svc.sh restart` so the service picks up the new group membership.

### 2.3 Create the `production` Environment & Secrets
1. Go to **Settings → Environments → New environment** and name it **`production`**.
2. Add all **15 environment secrets** (validated by the `Validate Application Secrets` step in `ci-cd.yaml`):

| Secret Name | Example / Description |
| --- | --- |
| `DATABASE_URL` | Neon PostgreSQL connection string (`postgresql://...?sslmode=require`) |
| `PINECONE_API_KEY` | Pinecone API key |
| `PINECONE_INDEX_NAME` | `serviq-knowledge` |
| `PINECONE_CLOUD` | `aws` |
| `PINECONE_REGION` | `us-east-1` |
| `AWS_ACCESS_KEY_ID` | IAM access key for Bedrock |
| `AWS_SECRET_ACCESS_KEY` | IAM secret key for Bedrock |
| `AWS_REGION` | `us-east-1` |
| `BEDROCK_CHAT_MODEL` | `amazon.nova-lite-v1:0` |
| `BEDROCK_EMBED_MODEL` | `amazon.titan-embed-text-v2:0` |
| `LANGSMITH_API_KEY` | LangSmith API key |
| `LANGSMITH_TRACING` | `true` |
| `LANGSMITH_AGENT_ENVIRONMENT` | `production` |
| `NEMOGUARDRAILS_LLM_FRAMEWORK` | `langchain` |
| `ENABLE_NEMO` | `true` |

---

## 3. Deploy & Verify

1. Push to `main` (or run **Actions → Serviq CI/CD → Run workflow**).
2. The pipeline runs three stages:
   - **`integration`:** Checks Python syntax and JSON seed files.
   - **`build-and-push-image`:** Builds the Docker image and pushes it to `ghcr.io/<owner>/serviq`.
   - **`continuous-deployment`:** Pulls the image on `serviq-ec2`, injects all 15 secrets, starts the `serviq` container on port `8000`, and polls `/api/health` for up to 90 seconds.
3. Once green, open:
   - Web UI: `http://<EC2_PUBLIC_IP>:8000`
   - Health check: `http://<EC2_PUBLIC_IP>:8000/api/health`

---

## 4. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `error from registry: denied` on GHCR push | `GITHUB_TOKEN` lacks write access or an existing `serviq` package isn't linked to this repo | Set **Workflow permissions** to **Read and write**, or grant **Write** in **Package settings → Manage Actions access** |
| `Waiting for a runner to pick up this job...` | Runner is offline or missing the `serviq-ec2` label | SSH to EC2 → `cd ~/actions-runner && sudo ./svc.sh start`, and verify `serviq-ec2` label in GitHub |
| `docker: permission denied` in deploy job | Runner service started before user joined the `docker` group | Run `sudo usermod -aG docker ubuntu && cd ~/actions-runner && sudo ./svc.sh restart` |
| `Connection reset by peer` or health check timeout | Container is still running `lifespan` startup (`db.init()` + `seed_policies()`), or crashed | Check container logs on EC2: `docker logs --tail 100 serviq` |
