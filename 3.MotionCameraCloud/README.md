# Project 03 — Motion Camera Cloud

## Overview

Project 02 turned a Raspberry Pi Zero 2 W into a motion-detecting camera that saves photos and videos on its SD card.

Project 03 connects that camera to my own **IoT cloud**: a secure web app where I sign in and choose **Photos**, **Videos** or **Live**.

The Pi detects motion, uploads every event to a backend server, and streams live video on demand. Everything runs in Docker on my laptop.

## Objective

* Send IoT device data (photos and videos) to a server automatically
* Build a REST API, a database and a web frontend
* Live stream from the Pi to the browser
* Secure the whole system: user login, roles, HTTPS for the device, secure coding practices
* Run the cloud side in containers with Docker Compose

## Hardware

* Raspberry Pi Zero 2 W
* Raspberry Pi Camera Module (OV5647, 5 MP)
* Pi Zero camera cable
* Laptop (runs the cloud on the same Wi-Fi network)

## Architecture

```text
 Raspberry Pi Zero 2 W                        Laptop (Docker Compose)
┌──────────────────────┐   HTTPS (443)    ┌───────────┐     ┌──────────────┐    ┌────────────┐
│ motion_v1_live.py    │ ───────────────▶ │   Caddy   │ ──▶ │   FastAPI    │ ─▶ │ PostgreSQL │
│  motion detection    │  /api/device/*   │ local TLS │     │   backend    │    └────────────┘
│  H.264 + JPEG        │  device API key  └───────────┘     │  + ffmpeg    │ ─▶ media volume
│  live frames (push)  │                                    └──────▲───────┘
│ uploader.py          │                                           │ /api
│ storage.py           │                  ┌────────────────────────┴──┐
└──────────────────────┘                  │ React app (Vite)          │ ◀── Browser
                                          │ Login · Photos · Videos · │     (sign in)
                                          │ Live · Users (admin)      │
                                          └───────────────────────────┘
```

## Software

| Part | Technology |
| ---- | ---------- |
| Pi | Python 3, picamera2, NumPy, requests |
| Backend | Python 3.12, FastAPI, SQLAlchemy (async), Alembic, Argon2, PyJWT, slowapi |
| Database | PostgreSQL 16 |
| Video | ffmpeg (H.264 → MP4 on the server, no re-encoding) |
| Frontend | React, TypeScript, Vite, Tailwind CSS, TanStack Query |
| Gateway | Caddy (HTTPS with its own local certificate authority) |
| Containers | Docker, Docker Compose |

## Folder Structure

```text
3.MotionCameraCloud/
├── pi/                  Code that runs on the Raspberry Pi
│   ├── motion_v1_live.py   Motion detection, recording, live push
│   ├── uploader.py         Uploads finished photos/videos to the server
│   ├── live_push.py        Sends live frames when someone is watching
│   ├── storage.py          Deletes old recordings when the SD card fills up
│   └── uploader.env.example
├── backend/             FastAPI API, database models and migrations
├── frontend/            React web app
├── caddy/Caddyfile      HTTPS gateway for the Pi
├── docker-compose.yml
└── .env.example
```

## How It Works

1. **Motion detection on the Pi.** The camera compares each small frame with the previous one. When enough pixels change, it saves a photo and records an H.264 clip, including **3 seconds from before** the motion started.
2. **Upload.** `uploader.py` waits for each file to finish, then sends it over HTTPS with the device's API key. If the laptop is off, files wait on the SD card and are sent later.
3. **Processing.** The backend checks the file, stores it, and converts H.264 to MP4 with ffmpeg (copy only, no quality loss), so browsers can play it.
4. **Web app.** After signing in, I choose:
   * **Photos**: grid of motion snapshots
   * **Videos**: motion clips with the matching photo as a poster
   * **Live**: live view from the camera
5. **Live view on demand.** The Pi asks the server "is anyone watching?". Only when a signed-in user opens the Live page does it start sending frames, and it stops about a second after they leave.
6. **Storage cleanup.** The Pi keeps recordings for 7 days, at most 20 GB, and always leaves 3 GB free.

## Security

* No public sign-up: an **admin** creates accounts and gives roles (**admin** or **viewer**)
* Passwords hashed with **Argon2**; account locks for 15 minutes after 5 wrong passwords
* Login rate limiting
* Short-lived session cookies (`HttpOnly`, `Secure`, `SameSite`) with refresh-token rotation and reuse detection
* CSRF protection on every change
* Sessions are revoked on logout, password change or when a user is disabled
* The Pi uses its own API key (stored only as a hash on the server) and HTTPS that trusts only this server's own certificate authority
* Only the device API is reachable from the network; the web app, API and database stay on the laptop
* Uploads are checked for size and file type; file names are chosen by the server
* Security headers (CSP, no framing, no sniffing)
* API docs are only for signed-in admins and are turned off in production
* Containers run as non-root with read-only file systems and no extra Linux capabilities
* Audit log of logins, user changes, deletes and live viewing

## Setup

### 1. Cloud (laptop)

```bash
cp .env.example .env        # then fill in random passwords and your laptop's Wi-Fi IP
docker compose up -d --build
docker compose exec backend python -m app.cli create-user --username admin --role admin
```

Open **http://localhost:5173** and sign in.

Register the Pi and get its API key (shown only once):

```bash
docker compose exec backend python -m app.cli create-device --name pi-zero
```

Export Caddy's certificate so the Pi can trust the server:

```bash
docker compose exec caddy cat /data/caddy/pki/authorities/local/root.crt > caddy/motioncam-ca.crt
```

On Windows, allow port 443 on a **Private** network only:

```powershell
New-NetFirewallRule -DisplayName "MotionCam HTTPS (LAN)" -Direction Inbound -Protocol TCP -LocalPort 443 -Profile Private -RemoteAddress LocalSubnet -Action Allow
```

### 2. Raspberry Pi

```bash
sudo apt install -y python3-picamera2 python3-numpy python3-requests
mkdir -p ~/cam
# copy pi/*.py and caddy/motioncam-ca.crt to ~/cam
cp uploader.env.example ~/cam/uploader.env   # fill in SERVER_URL and DEVICE_KEY
chmod 600 ~/cam/uploader.env

python3 ~/cam/motion_v1_live.py   # terminal 1
python3 ~/cam/uploader.py         # terminal 2
```

## Testing

* Sign-in, logout, lockout, password change and session refresh tested end to end
* Viewers get 403 on admin actions; signed-out users get 401 everywhere
* Uploads: duplicates skipped, wrong file types and oversized files rejected, retry when the server is down
* Videos converted to MP4 and played in the browser
* Live view: about 10 fps in the browser; the Pi stops sending when nobody is watching
* Tested with the real Pi: motion events uploaded and visible in the app

### Result

**Move in front of the camera → photo + video appear in the web app → watch live from the browser.**

## Troubleshooting

| Problem | Solution |
| ------- | -------- |
| `rpicam-hello` symbol lookup error | libcamera and rpicam versions didn't match: `sudo apt full-upgrade` |
| Pi couldn't reach the laptop | Wi-Fi was set to **Public** on Windows; changed to **Private** and added a firewall rule for port 443 only |
| Caddy couldn't start with a read-only file system | Added `skip_install_trust` (the certificate is exported to the Pi by hand instead) |
| Live stream kept running ~28 s after closing the page | The Pi now checks every second while streaming, so it stops almost immediately |
| API docs were publicly visible | Docs now require an admin login, with a Sign out button |
| Raw H.264 files don't play in browsers | The server converts them to MP4 with ffmpeg (`-c copy`, no re-encoding) |

## What I Learned

* How an IoT device talks securely to a cloud: device API keys, HTTPS and a private certificate authority
* Designing a REST API with FastAPI and a database with PostgreSQL
* Secure login: password hashing, cookies, CSRF, refresh-token rotation, rate limiting
* Role-based access control (admin vs viewer)
* Live video over HTTP (MJPEG) and pushing data from a device behind a home router
* Running a multi-container system with Docker Compose
* Building a React + TypeScript frontend
* Why H.264 is better on the Pi and MP4 is better in the browser

## Project Status

**Completed ✅** — Version 1 (motion detection in code)

## Next

* Version 2: use the RCWL-0516 motion sensor (after soldering the header pins)
* Start the Pi scripts automatically on boot (systemd)
* Production deployment
