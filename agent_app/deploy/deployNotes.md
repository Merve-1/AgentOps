# AgentOps: Deployment Notes

How the AgentOps app was deployed to the home server, step by step, and how the server was later switched to deploy from the Git repository.

> Placeholders used in this document: `<SERVER_IP>` is the server's address, and `<user>` is your server login.

## Overview

```
Browser  ->  frontend container (nginx, port 8080)  ->  backend container (FastAPI, port 8000, internal only)
```

| Part | Where it runs | What it is |
|---|---|---|
| Frontend | Docker container `agentops-frontend-1` | React app served by nginx. It forwards `/api` to the backend and adds the service token. |
| Backend | Docker container `agentops-backend-1` | FastAPI + LangChain agent service. Not published to the network. |
| Settings and secrets | `agent_app/deploy/.env` on the server | Never stored in Git. |
| Config in Git | `agent_app/deploy/docker-compose.yml` | The stack definition. |

Every step below says where to run it: **Laptop** (Windows) or **Server** (Linux over SSH).

---

# Part 1: First deployment

## Step 1: Package the project

**Where:** Laptop, in the folder that contains `AgentOps`

Create an archive that leaves out secrets and bulky folders: the virtual environment, `node_modules`, build output, caches, `.env` files and `.git`.

```
tar -czf agentops.tgz --exclude=.venv --exclude=node_modules --exclude=dist --exclude=__pycache__ --exclude=.env --exclude=.env.local --exclude=.git AgentOps
```

![Creating the archive on the laptop](deploymentSteps/image-2.png)

*Screenshot: the `tar -czf` command with the exclusions.*

## Step 2: Copy the archive to the server

**Where:** Laptop

```
scp agentops.tgz <user>@<SERVER_IP>:~/
```

![Copying the archive with scp](deploymentSteps/image.png)

*Screenshot: `scp` finishing at 100%.*

## Step 3: Check the archive contains no secrets

**Where:** Server, in the folder that holds `agentops.tgz` (your home folder)

```bash
tar -tzf ~/agentops.tgz | grep -E "\.venv|node_modules|/dist/|__pycache__|\.git/|\.env$|\.env\.local"
```

The command must print **nothing**. Any line it prints is a file that should not be on the server. If it says "No such file or directory", you are looking in the wrong folder, or the archive is already deleted. Run the check before you unpack and delete it.

![Checking the archive for secrets](deploymentSteps/image-7.png)

*Screenshot: the `tar -tzf ... | grep` check.*

## Step 4: Install Docker

**Where:** Server

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2 openssl
```

![Installing Docker and OpenSSL](deploymentSteps/image-1.png)

*Screenshot: `ls` showing the archive, then `apt update` and `apt install`.*

## Step 5: Allow your user to run Docker

**Where:** Server

```bash
sudo usermod -aG docker $USER
newgrp docker
docker ps
```

`newgrp docker` applies the new group in the current session. Without it you would have to log out and in again. `docker ps` should run without `sudo`.

![Adding the user to the docker group](deploymentSteps/image-8.png)

*Screenshot: `usermod`, `newgrp`, then `docker ps`. The lower part of this screenshot is used again in Step 9.*

## Step 6: Unpack the project

**Where:** Server

```bash
cd ~
tar -xzf agentops.tgz
mv AgentOps agentops
rm agentops.tgz
```

The project lives in `~/agentops`. In the current layout the stack files are in `~/agentops/agent_app/deploy`.

## Step 7: Create the settings file

**Where:** Server

Create the `.env` file in the deploy folder. The token is generated on the server, so it never travels through chat, email or Git. `umask 077` makes the file readable only by you.

```bash
cd ~/agentops/deploy        # first layout; the final layout uses agent_app/deploy
TOKEN=$(openssl rand -hex 32)
umask 077
cat > .env <<EOF
LLM_PROVIDER=mock
LLM_MODEL=claude-sonnet-4-6
LLM_API_KEY=
SERVICE_TOKENS=$TOKEN
AGENTOPS_SERVICE_TOKEN=$TOKEN
MAX_STEPS=5
MAX_INPUT_CHARS=4000
RATE_LIMIT_PER_MIN=30
TOOL_ALLOWLIST=get_time,calculate,search_docs
INJECTION_THRESHOLD=5
LOG_LEVEL=INFO
EOF
```

`SERVICE_TOKENS` and `AGENTOPS_SERVICE_TOKEN` hold the **same** value. The backend checks the first, and the frontend's nginx sends the second. `LLM_PROVIDER=mock` runs the offline test model. Switch to `anthropic` and fill `LLM_API_KEY` only when you want the real model.

![Creating the .env file](deploymentSteps/image-3.png)

*Screenshot: generating the token and writing `.env` (no secret values are shown).*

## Step 8: Test the backend on its own

**Where:** Server

Before starting the whole stack, build and run only the backend, bound to the server's own loopback address so nobody else can reach it.

```bash
sudo docker build -t agentops-backend ../agent_app/backend
sudo docker run -d --name backend --env-file .env -p 127.0.0.1:8001:8000 agentops-backend
sudo docker ps
```

![Building the backend image](deploymentSteps/image-4.png)

*Screenshot: `docker build` pulling the Python base image.*

![Running the backend container](deploymentSteps/image-5.png)

*Screenshot: `docker ps` showing the container `Up` with health `starting`.*

Then call it:

```bash
curl -s localhost:8001/healthz
curl -s localhost:8001/v1/agent/run \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"input":"what is 6*7"}'
```

Expected: `{"status":"ok","version":"0.1.0"}` and an answer containing `42` with `"tools_used":["calculate"]`.

![Testing the backend with curl](deploymentSteps/image-6.png)

*Screenshot: the health check and the calculation reply.*

## Step 9: Start the full stack with Docker Compose

**Where:** Server

The compose file first pointed at `../agent_app/backend` and `../agent_app/frontend`. Once the compose file lived in `agent_app/deploy`, the paths had to become `../backend` and `../frontend`. Fix them with `sed`, then confirm:

```bash
cd ~/agentops/agent_app/deploy
sed -i 's#\.\./agent_app/backend#../backend#; s#\.\./agent_app/frontend#../frontend#' docker-compose.yml
grep build docker-compose.yml
```

*Screenshot: the lower part of the image from Step 5 shows `sed` and `grep build` printing `build: ../backend` and `build: ../frontend`.*

Remove the single test container from Step 8, then start both services:

```bash
docker rm -f backend 2>/dev/null
ls -a                      # should show .env and docker-compose.yml
docker compose up -d --build
docker compose ps
```

![Starting the stack with docker compose up](deploymentSteps/image-9.png)

*Screenshot: `docker compose up -d --build` building the images.*

![Both containers running and healthy](deploymentSteps/image-10.png)

*Screenshot: backend `Healthy`, frontend `Started`, port `8080` published.*

## Step 10: Verify

**Where:** Laptop

From PowerShell, ask for the front page:

```
curl.exe -i http://<SERVER_IP>:8080/
```

Expected: `HTTP/1.1 200 OK` and the page's HTML.

![The frontend answering with HTTP 200](deploymentSteps/image-12.png)

*Screenshot: the HTTP 200 response with the frontend HTML.*

Then open `http://<SERVER_IP>:8080` in a browser and send a message such as `5-2`.

![The AgentOps web interface](deploymentSteps/image-11.png)

*Screenshot: AI Playground showing API status Online, agent Ready, and the calculator tool answering.*

## Step 11: Stop and start the stack

**Where:** Server

```bash
cd ~/agentops/agent_app/deploy
docker compose stop      # stops both containers, keeps them
docker compose start     # starts them again
docker compose down      # removes the containers (images stay)
```

![Stopping the stack](deploymentSteps/image-13.png)

*Screenshot: `docker compose stop` stopping both containers.*

---

# Part 2: Deploy from the Git repository

After the first deployment, the deployment files were committed to GitHub, and the server was switched to pull the repository instead of copying archives. This gives you history, review, and a repeatable update.

## Step 12: Create a read-only deploy key

**Where:** Server

```bash
ssh-keygen -t ed25519 -f ~/.ssh/agentops_deploy -N "" -C "agentops-server-deploy"
cat ~/.ssh/agentops_deploy.pub
```

The **private** key (`agentops_deploy`) stays on the server. Only the **public** key (the line starting with `ssh-ed25519`) is shared with GitHub.

![Generating the deploy key](deploymentSteps/image-16.png)

*Screenshot: `ssh-keygen` output with the fingerprint (hidden) and the public key.*

## Step 13: Add the public key to GitHub

**Where:** Browser

Open the repository, then **Settings, Deploy keys, Add deploy key**. Paste the public key, give it a title such as `server`, and leave **Allow write access unchecked**. The key can then only read this one repository.

![The Deploy keys page](deploymentSteps/image-15.png)

*Screenshot: the repository's Deploy keys page before the key was added.*

## Step 14: Configure SSH to reach GitHub

**Where:** Server

First attempt, which failed with a connection timeout because the network blocks outbound SSH on port 22:

```
Host github-agentops
  HostName github.com
  User git
  IdentityFile ~/.ssh/agentops_deploy
  IdentitiesOnly yes
```

![First SSH config and the timed-out clone](deploymentSteps/image-14.png)

*Screenshot: the first config and the clone that cannot connect.*

The fix is to use GitHub's SSH-over-HTTPS endpoint on port 443. Edit `~/.ssh/config`:

```
Host github-agentops
  HostName ssh.github.com
  Port 443
  User git
  IdentityFile ~/.ssh/agentops_deploy
  IdentitiesOnly yes
```

![The working SSH config](deploymentSteps/image-17.png)

*Screenshot: the corrected config in `nano`.*

Keep the file private: `chmod 600 ~/.ssh/config`.

## Step 15: Test and clone

**Where:** Server

```bash
ssh -T git@github-agentops
git clone git@github-agentops:Merve-1/AgentOps.git ~/agentops-repo
```

Success looks like: `Hi Merve-1/AgentOps! You've successfully authenticated, but GitHub does not provide shell access.` This message is normal.

![Authenticated with GitHub, then cloning](deploymentSteps/image-18.png)

*Screenshot: the successful `ssh -T` and the start of the clone.*

## Step 16: Compare and switch over

**Where:** Server

Compare the running copy with the clone, ignoring line-ending differences. Only the expected files should differ.

```bash
diff -rq --strip-trailing-cr ~/agentops ~/agentops-repo \
  -x .git -x node_modules -x '.env*' -x __pycache__ -x .venv -x deploymentSteps -x .vscode
```

When it matches, swap the folders and keep the old one as a backup:

```bash
cd ~
mv agentops agentops-old
mv agentops-repo agentops
cp agentops-old/agent_app/deploy/.env agentops/agent_app/deploy/.env
chmod 600 agentops/agent_app/deploy/.env
cd ~/agentops/agent_app/deploy && ./scripts/deploy.sh build
```

The script ends with `Healthy.` when the app answers. To go back: `docker compose down`, rename the folders back, then `docker compose up -d --build` in the old folder.

## Step 17: The update routine from now on

Edit and test on the laptop, commit, and push. Then on the server:

```bash
cd ~/agentops && git pull --ff-only && ./agent_app/deploy/scripts/deploy.sh build
```

Avoid editing files directly on the server. `git status` in `~/agentops` shows any manual change.

---

# The stack definition

`agent_app/deploy/docker-compose.yml` (no secrets inside; values come from `.env`):

```yaml
name: agentops

services:
  backend:
    build: ../backend
    env_file: .env
    restart: unless-stopped
    read_only: true
    tmpfs: [/tmp]
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    mem_limit: 512m
    expose: ["8000"]

  frontend:
    build: ../frontend
    restart: unless-stopped
    depends_on:
      backend:
        condition: service_healthy
    environment:
      AGENTOPS_SERVICE_TOKEN: ${AGENTOPS_SERVICE_TOKEN}
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    ports:
      - "8080:8080"
```

# Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `permission denied` on `docker ps` | Your user is not in the `docker` group yet | `sudo usermod -aG docker $USER`, then `newgrp docker` or log in again |
| `ssh: connect to host github.com port 22: Connection timed out` | The network blocks outbound port 22 | Use `HostName ssh.github.com` and `Port 443` in `~/.ssh/config` |
| `Permission denied (publickey)` from GitHub | The public key is not added to the repository's Deploy keys, or only part of the line was pasted | Add the full `.pub` line under Settings, Deploy keys |
| `sudo ssh ...` says it cannot resolve `github-agentops` | `sudo` runs as root, which has its own SSH config | Run the command without `sudo` |
| `tar: ... Cannot open: No such file or directory` | Wrong folder, or the archive was already removed | Run the check from the folder that holds the archive, before deleting it |
| Warning: "Compose is configured to build using Bake, but buildx isn't installed" | The optional `buildx` plugin is missing | Harmless. The build still works |
| `build: ../agent_app/backend` fails with "path not found" | The compose file moved into `agent_app/deploy` | Use `../backend` and `../frontend` |
| `401` from the API | The two token variables differ, or `.env` was changed without restarting | Make `SERVICE_TOKENS` and `AGENTOPS_SERVICE_TOKEN` equal, then `docker compose up -d` |
| Page loads but chat does nothing over plain HTTP | Browser features that need HTTPS | The frontend has a fallback for the session id. Make sure the latest `App.tsx` is deployed |

# Screenshot index

If an image shows the wrong step, the numbering assumption was off. Swap the file names here and in the steps above.

| Step | Image file |
|---|---|
| 1 Package the project | `image-2.png` |
| 2 Copy to server | `image.png` |
| 3 Check the archive | `image-7.png` |
| 4 Install Docker | `image-1.png` |
| 5 Docker group, and Step 9 path fix | `image-8.png` |
| 7 Create `.env` | `image-3.png` |
| 8 Build, run, test the backend | `image-4.png`, `image-5.png`, `image-6.png` |
| 9 Compose up, containers healthy | `image-9.png`, `image-10.png` |
| 10 Verify with curl and browser | `image-12.png`, `image-11.png` |
| 11 Stop the stack | `image-13.png` |
| 12 Create the deploy key | `image-16.png` |
| 13 Deploy keys page | `image-15.png` |
| 14 SSH config, before and after | `image-14.png`, `image-17.png` |
| 15 Test and clone | `image-18.png` |