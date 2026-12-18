# Parinaya Jewels — South Indian Wedding Jewellery

A beginner-friendly college web project (**Parinaya Jewels**) built with **Python Flask**, **HTML/CSS/JavaScript**, **AWS DynamoDB**, **AWS EC2**, and **GitHub**.

The storefront showcases traditional South Indian bridal jewellery across six categories (**Necklaces, Earrings, Bangles, Rings, Maang Tikka, and Waist Belts**) and includes a toggleable **Local JSON Demo Mode** so you can develop and test completely offline before connecting AWS DynamoDB.

---

## Features

- Traditional South Indian kumkum-maroon, 22k gold, and ivory bridal homepage
- All 6 jewellery categories: **Necklaces**, **Earrings**, **Bangles**, **Rings**, **Maang Tikka**, and **Waist Belts**
- Product cards showing SVG/image artwork, name, category, description, and Indian rupee formatting (`₹1,85,000`)
- Combined keyword + category filtering, price sorting, and live JavaScript search suggestions (`/api/search`)
- Password-protected Admin Dashboard (`/admin`) to **Add**, **Edit**, and **Delete** products (with Werkzeug password hashing and CSRF protection)
- Toggleable data backend via `STORAGE_MODE`:
  - `json` — reads/writes `data/jewellery.json` locally (no AWS credentials needed)
  - `dynamodb` — reads/writes your existing AWS DynamoDB table via `boto3` and EC2 IAM Role
- Production deployment configuration (`wsgi.py`, Gunicorn, `systemd`, Nginx)

---

## Project Folder Structure

```text
JewelleryProject/
├── app.py                     # Flask app factory & local development server
├── wsgi.py                    # Production entry point for Gunicorn on EC2
├── config.py                  # Loads settings & STORAGE_MODE from environment variables
├── seed_dynamodb.py           # Seeds sample items into your existing DynamoDB table
├── requirements.txt           # Python packages (Flask, python-dotenv, boto3, gunicorn)
├── .env.example               # Template for environment variables (safe to commit)
├── .gitignore                 # Keeps .env, venv/, and __pycache__/ out of GitHub
├── README.md                  # Setup, GitHub, and EC2 deployment guide
├── data/
│   └── jewellery.json         # Sample 12-item dataset for Local JSON Demo Mode
├── services/
│   ├── __init__.py
│   └── store.py               # Unified CRUD layer (Local JSON <-> AWS DynamoDB)
├── routes/
│   ├── __init__.py
│   ├── main.py                # Public storefront, search, API suggestions, /health
│   └── admin.py               # Protected Admin login, dashboard, add/edit/delete
├── templates/
│   ├── base.html              # Shared header, search bar, navbar, flash messages, footer
│   ├── index.html             # Bridal hero banner, 6 categories, featured items
│   ├── category.html          # Single-category page with search & price sort
│   ├── search.html            # Combined keyword + category filter page
│   ├── 404.html               # Friendly Not Found page
│   ├── partials/
│   │   └── product_grid.html  # Reusable jewellery cards grid
│   └── admin/
│       ├── login.html         # Admin password login form
│       ├── dashboard.html     # Product management table
│       └── product_form.html  # Shared Add/Edit jewellery form
├── static/
│   ├── css/style.css          # Maroon, gold & ivory styling
│   ├── js/main.js             # Live search dropdown, delete confirmation, SVG presets
│   └── images/                # Traditional SVG illustrations for all 6 categories
├── deploy/
│   ├── gunicorn.conf.py       # Gunicorn worker & bind settings
│   ├── jewellery.service      # systemd background service template for EC2
│   └── nginx.conf             # Nginx reverse proxy template for EC2
└── tests/
    ├── test_admin_crud.py     # Local JSON Admin CRUD & security tests
    └── test_dynamodb_store.py # Mocked DynamoDB unit tests (no live AWS calls)
```

---

## 1. Run Locally in Demo Mode (No AWS Needed)

### Step 1: Create a virtual environment and install dependencies

On **Windows (PowerShell)**:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Step 2: Create your local `.env` file

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

Generate a `SECRET_KEY` and a hashed admin password (`ADMIN_PASSWORD_HASH`):

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('ChooseAStrongPassword'))"
```

Open `.env`, keep `STORAGE_MODE=json`, and paste the two generated strings into `SECRET_KEY=` and `ADMIN_PASSWORD_HASH=`.

### Step 3: Run tests and start the website

```powershell
python -m unittest discover -s tests -v
python app.py
```

Visit **http://127.0.0.1:5000** for the storefront and **http://127.0.0.1:5000/admin** for the Admin Dashboard.

---

## 2. Push Your Code Safely to Your Existing GitHub Repository

Before pushing, always double-check that `.env` and `venv/` are **ignored** by Git so no secrets ever reach GitHub.

```powershell
git init
git status
```

Verify that `.env` and `venv/` do **not** appear under "Untracked files" (they are blocked by `.gitignore`). Then commit and push to your existing GitHub repository:

```powershell
git add .
git commit -m "Build Parinaya Jewels South Indian Wedding Jewellery app"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-existing-repo>.git
git push -u origin main
```

> **Tip:** If your GitHub repository already has a `README.md` or initial commit, pull with rebase first:
> `git pull origin main --rebase` before running `git push -u origin main`.

---

## 3. Deploy to Your Existing AWS EC2 Instance

### Before You Start: Check AWS Console Settings

1. **EC2 IAM Role (for DynamoDB access without access keys):**
   - Open the **AWS EC2 Console**, select your existing EC2 instance, and verify an **IAM Role** is attached (**Actions -> Security -> Modify IAM role**).
   - That IAM Role needs permission to access your existing DynamoDB table (`DescribeTable`, `Scan`, `Query`, `GetItem`, `PutItem`, `DeleteItem`) in your chosen region.
   - **Never** put `AWS_ACCESS_KEY_ID` or `AWS_SECRET_ACCESS_KEY` inside `.env` or code on EC2.

2. **EC2 Security Group (Firewall):**
   - Allow Inbound **SSH (port 22)** from **My IP**.
   - Allow Inbound **HTTP (port 80)** from **Anywhere (`0.0.0.0/0`)** so visitors can open the website.

---

### Step A: Connect to Your EC2 Instance and Install System Packages

SSH into your existing EC2 instance from your terminal:

```bash
ssh -i /path/to/your-key.pem ubuntu@YOUR_EC2_PUBLIC_IP
```

*(If your instance uses Amazon Linux instead of Ubuntu, replace `ubuntu` with `ec2-user` throughout these commands.)*

On **Ubuntu**:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip nginx
```

On **Amazon Linux 2023**:

```bash
sudo dnf update -y
sudo dnf install -y git python3 python3-pip nginx
```

---

### Step B: Clone Your GitHub Repo and Install Python Packages

```bash
cd ~
git clone https://github.com/<your-username>/<your-existing-repo>.git JewelleryProject
cd JewelleryProject

python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

---

### Step C: Configure `.env` for Production & DynamoDB

Create `.env` directly on the EC2 server (it stays on EC2 and is never committed to GitHub):

```bash
cp .env.example .env
```

Generate a fresh production `SECRET_KEY` and `ADMIN_PASSWORD_HASH`:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
python3 -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('YourProductionAdminPassword'))"
```

Edit `.env` (`nano .env`) and set:

```ini
STORAGE_MODE=dynamodb
AWS_REGION=ap-south-1
DYNAMODB_TABLE=YourExistingDynamoDBTableName
SECRET_KEY=<paste-generated-secret-key>
ADMIN_PASSWORD_HASH=<paste-generated-password-hash>
```

Lock down `.env` file permissions so only your user can read it:

```bash
chmod 600 .env
```

---

### Step D: Seed Your Existing DynamoDB Table (Optional First-Time Data)

Preview first without writing anything to AWS:

```bash
python3 seed_dynamodb.py --dry-run
```

When everything looks right, insert the 12 sample jewellery items into your existing table:

```bash
python3 seed_dynamodb.py
```

---

### Step E: Test Gunicorn Directly

Verify that Gunicorn boots cleanly with `wsgi.py`:

```bash
gunicorn -c deploy/gunicorn.conf.py wsgi:app
```

In a second SSH session on EC2 (or after backgrounding), check:

```bash
curl http://127.0.0.1:8000/health
```

You should see `{"status":"ok","storage_mode":"dynamodb"}`. Press `Ctrl+C` to stop the manual Gunicorn test before setting up `systemd`.

---

### Step F: Enable the `systemd` Service

Copy [deploy/jewellery.service](deploy/jewellery.service) into systemd:

```bash
sudo cp /home/ubuntu/JewelleryProject/deploy/jewellery.service /etc/systemd/system/jewellery.service
```

> **Amazon Linux note:** If your username is `ec2-user` instead of `ubuntu`, edit `/etc/systemd/system/jewellery.service` and update `User=ec2-user`, `Group=nginx`, and the `/home/ec2-user/JewelleryProject` paths.

Start and enable the service so it starts automatically on reboot:

```bash
sudo systemctl daemon-reload
sudo systemctl enable jewellery
sudo systemctl start jewellery
sudo systemctl status jewellery
```

---

### Step G: Configure Nginx Reverse Proxy

Edit `/home/ubuntu/JewelleryProject/deploy/nginx.conf` so `server_name` includes your EC2 public IP or domain name, then enable it:

On **Ubuntu**:

```bash
sudo cp /home/ubuntu/JewelleryProject/deploy/nginx.conf /etc/nginx/sites-available/jewellery
sudo ln -sf /etc/nginx/sites-available/jewellery /etc/nginx/sites-enabled/jewellery
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx
```

On **Amazon Linux**:

```bash
sudo cp /home/ec2-user/JewelleryProject/deploy/nginx.conf /etc/nginx/conf.d/jewellery.conf
# Also update "/home/ubuntu/JewelleryProject/static/" inside that file to "/home/ec2-user/JewelleryProject/static/"
sudo nginx -t
sudo systemctl enable --now nginx
```

Now open `http://YOUR_EC2_PUBLIC_IP` in your browser!

---

## 4. Security Checklist

- **Keep secrets out of GitHub:** `.env` is listed in `.gitignore`. Never commit `.env`, `.pem` SSH keys, or AWS credentials.
- **Protect `.env` on EC2:** Run `chmod 600 .env` on the server.
- **Use IAM Roles, not keys:** Rely on the EC2 instance's IAM Role with least-privilege permissions limited to your DynamoDB table ARN.
- **Strong Admin Password:** Always generate `ADMIN_PASSWORD_HASH` using `werkzeug.security.generate_password_hash` and use a strong `SECRET_KEY`.
- **Add HTTPS (Recommended if you have a domain):** Point your domain's DNS `A` record to your EC2 IP, open port `443` in the Security Group, and install a free TLS certificate with Let's Encrypt (`sudo apt install certbot python3-certbot-nginx && sudo certbot --nginx -d yourdomain.com`).

---

## 5. Troubleshooting Guide

| Symptom | Likely Cause | How to Check / Fix |
|---|---|---|
| **502 Bad Gateway** from Nginx | Gunicorn (`jewellery.service`) is stopped or crashed | Run `sudo systemctl status jewellery` and `sudo journalctl -u jewellery -n 50 --no-pager`. |
| **Site times out in browser** | EC2 Security Group is blocking HTTP port 80, or Nginx isn't running | Check EC2 Inbound Rules for `HTTP (80)` and run `sudo systemctl status nginx`. |
| **Banner: `AWS credentials were not found`** | EC2 has no IAM Role attached, or local machine hasn't run `aws configure` | Attach your IAM Role to the EC2 instance, or set `STORAGE_MODE=json` for local demo mode. |
| **Banner: `DynamoDB table '...' was not found`** | Wrong `DYNAMODB_TABLE` or `AWS_REGION` in `.env` | Verify the exact table name and region in the AWS DynamoDB Console and update `.env`, then run `sudo systemctl restart jewellery`. |
| **Banner: `AWS denied access to DynamoDB table`** | IAM Role lacks DynamoDB permissions | Ensure the EC2 IAM Role allows `DescribeTable`, `Scan`, `Query`, `GetItem`, `PutItem`, `DeleteItem` on your table. |
| **CSS or SVG images return 403/404 via Nginx** | Nginx cannot traverse `/home/ubuntu` or `/home/ec2-user` permissions, or wrong `alias` path | Verify `/static/` path in `nginx.conf` matches your project folder and ensure `chmod o+x /home/ubuntu` (or `ec2-user`). |
| **Admin login says disabled** | `ADMIN_PASSWORD_HASH` is missing or blank in `.env` | Generate a hash with `generate_password_hash`, add it to `.env`, and restart the app. |
