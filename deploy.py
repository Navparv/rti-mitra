#!/usr/bin/env python3
"""
RTI Mitra — Master Deploy Script

Detects which folders (backend / frontend) have changed since the last
Git commit and deploys only the changed services to Fly.io.

Usage:
    python deploy.py                  # auto-detect changes & deploy
    python deploy.py --backend        # deploy backend only
    python deploy.py --frontend       # deploy frontend only
    python deploy.py --force          # deploy both regardless of changes
    python deploy.py --dry-run        # show what would be deployed without deploying
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# ── Colors ──
class C:
    CYAN    = "\033[96m"
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    RED     = "\033[91m"
    BLUE    = "\033[94m"
    GRAY    = "\033[90m"
    BOLD    = "\033[1m"
    RESET   = "\033[0m"

def step(msg):  print(f"\n{C.CYAN}▶ {msg}{C.RESET}")
def ok(msg):    print(f"  {C.GREEN}✅ {msg}{C.RESET}")
def skip(msg):  print(f"  {C.GRAY}⏭️  {msg}{C.RESET}")
def warn(msg):  print(f"  {C.YELLOW}⚠️  {msg}{C.RESET}")
def err(msg):   print(f"  {C.RED}❌ {msg}{C.RESET}")

def run(cmd, cwd=None, capture=False, check=False):
    """Run a shell command and return CompletedProcess."""
    result = subprocess.run(
        cmd, shell=True, cwd=cwd,
        capture_output=capture, text=True
    )
    if check and result.returncode != 0:
        raise subprocess.CalledProcessError(result.returncode, cmd)
    return result

def cmd_exists(name):
    return shutil.which(name) is not None


def main():
    parser = argparse.ArgumentParser(description="RTI Mitra — Deploy to Fly.io")
    parser.add_argument("--backend",  action="store_true", help="Deploy backend only")
    parser.add_argument("--frontend", action="store_true", help="Deploy frontend only")
    parser.add_argument("--force",    action="store_true", help="Deploy both regardless of changes")
    parser.add_argument("--dry-run",  action="store_true", help="Preview only, don't actually deploy")
    args = parser.parse_args()

    # ── Banner ──
    print()
    print(f"{C.BLUE}╔══════════════════════════════════════╗{C.RESET}")
    print(f"{C.BLUE}║     RTI Mitra — Deploy to Fly.io     ║{C.RESET}")
    print(f"{C.BLUE}╚══════════════════════════════════════╝{C.RESET}")

    # ── Pre-flight checks ──
    fly_cli = None
    if cmd_exists("fly"):
        fly_cli = "fly"
    elif cmd_exists("flyctl"):
        fly_cli = "flyctl"
    else:
        err("flyctl (Fly CLI) not found. Install from https://fly.io/docs/flyctl/install/")
        sys.exit(1)

    if not cmd_exists("git"):
        err("git not found. Please install Git.")
        sys.exit(1)

    repo_root = Path(__file__).resolve().parent
    if not (repo_root / ".git").exists():
        err(f"No .git found in {repo_root}. Run this script from the repo root.")
        sys.exit(1)

    # ── Detect changes ──
    step("Detecting changes...")

    deploy_backend = False
    deploy_frontend = False

    if args.force:
        warn("Force mode — deploying both services")
        deploy_backend = True
        deploy_frontend = True
    elif args.backend or args.frontend:
        deploy_backend = args.backend
        deploy_frontend = args.frontend
    else:
        # Auto-detect changes
        head_check = run("git rev-parse HEAD", cwd=repo_root, capture=True)
        if head_check.returncode != 0:
            warn("No commits found — deploying both services")
            deploy_backend = True
            deploy_frontend = True
        else:
            changed = set()
            for cmd_str in [
                "git diff --name-only HEAD",
                "git diff --name-only --cached",
                "git ls-files --others --exclude-standard",
                "git diff --name-only HEAD~1 HEAD",
            ]:
                result = run(cmd_str, cwd=repo_root, capture=True)
                if result.returncode == 0 and result.stdout.strip():
                    changed.update(result.stdout.strip().splitlines())

            if not changed:
                skip("No changes detected since last commit.")
                print(f"\n  {C.GRAY}Use --force to deploy anyway, or --backend / --frontend to target a service.{C.RESET}\n")
                sys.exit(0)

            for f in changed:
                if f.startswith("backend/") or f.startswith("backend\\"):
                    deploy_backend = True
                if f.startswith("frontend/") or f.startswith("frontend\\"):
                    deploy_frontend = True

            # Root-level file changes → deploy both
            root_changes = [f for f in changed if not re.match(r"^(backend|frontend)[/\\]", f)]
            if root_changes and not deploy_backend and not deploy_frontend:
                warn("Root-level files changed — deploying both services")
                deploy_backend = True
                deploy_frontend = True

    # ── Summary ──
    be_status = f"{C.GREEN}DEPLOY{C.RESET}" if deploy_backend  else f"{C.GRAY}skip{C.RESET}"
    fe_status = f"{C.GREEN}DEPLOY{C.RESET}" if deploy_frontend else f"{C.GRAY}skip{C.RESET}"
    print()
    print(f"  Backend  (rti-mitra-api) : {be_status}")
    print(f"  Frontend (rti-mitra)     : {fe_status}")

    if not deploy_backend and not deploy_frontend:
        skip("Nothing to deploy.")
        sys.exit(0)

    if args.dry_run:
        warn("Dry-run mode — skipping actual deployment.")
        sys.exit(0)

    # ── Deploy Backend ──
    failed = []

    if deploy_backend:
        step("Deploying Backend → rti-mitra-api (Fly.io)...")
        backend_dir = repo_root / "backend"

        # ── Sync secrets from app/.env → Fly.io ──
        env_file = backend_dir / "app" / ".env"
        if env_file.exists():
            step("Syncing secrets from app/.env → Fly.io...")
            secrets_dict = {}
            for line in env_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.+)$", line)
                if not m:
                    continue
                key, val = m.group(1), m.group(2)
                if val.startswith("your-"):
                    continue
                secrets_dict[key] = val

            # Override production-specific values
            secrets_dict["APP_ENV"] = "production"
            secrets_dict["FRONTEND_URL"] = "https://rti.navparv.com"
            secrets_dict["CORS_ORIGINS"] = "https://rti.navparv.com"

            if secrets_dict:
                # Convert dict to list of KEY=VAL strings
                secrets_list = [f"{k}={v}" for k, v in secrets_dict.items()]
                
                print(f"    {C.GRAY}Setting {len(secrets_list)} secrets...{C.RESET}")
                
                try:
                    # 2. Use a LIST instead of a formatted string
                    # This avoids all shell escaping/quoting issues
                    cmd = [str(fly_cli), "secrets", "set"] + secrets_list + ["--app", "rti-mitra-api"]
                    
                    result = subprocess.run(
                        cmd,
                        cwd=backend_dir,
                        capture_output=True, # Changed from capture=True to be standard
                        text=True,
                        check=True # This will raise an error automatically if it fails
                    )
                    print(f"    {C.GREEN}Secrets updated successfully.{C.RESET}")

                except subprocess.CalledProcessError as e:
                    print(f"    {C.RED}Failed to set secrets!{C.RESET}")
                    print(f"    {C.YELLOW}Error: {e.stderr}{C.RESET}")
                    # Optional: exit if secrets fail
                    # sys.exit(1)
        else:
            warn("No app/.env found — skipping secrets sync")

        # Deploy
        try:
            result = run(f"{fly_cli} deploy --ha=false", cwd=backend_dir)
            if result.returncode == 0:
                ok("Backend deployed successfully!")
            else:
                err(f"Backend deployment failed (exit code {result.returncode})")
                failed.append("backend")
        except Exception as e:
            err(f"Backend deployment error: {e}")
            failed.append("backend")

    # ── Deploy Frontend ──
    if deploy_frontend:
        step("Deploying Frontend → rti-mitra (Fly.io)...")
        frontend_dir = repo_root / "frontend"
        try:
            result = run(f"{fly_cli} deploy --ha=false", cwd=frontend_dir)
            if result.returncode == 0:
                ok("Frontend deployed successfully!")
            else:
                err(f"Frontend deployment failed (exit code {result.returncode})")
                failed.append("frontend")
        except Exception as e:
            err(f"Frontend deployment error: {e}")
            failed.append("frontend")

    # ── Final Summary ──
    print()
    print(f"{C.BLUE}══════════════════════════════════════{C.RESET}")
    if not failed:
        print(f"  {C.GREEN}All deployments succeeded! 🚀{C.RESET}")
        if deploy_backend:
            print(f"    {C.CYAN}API : https://rti-mitra-api.fly.dev{C.RESET}")
        if deploy_frontend:
            print(f"    {C.CYAN}Web : https://rti-mitra.fly.dev{C.RESET}")
    else:
        print(f"  {C.RED}Some deployments failed: {', '.join(failed)}{C.RESET}")
        print(f"{C.BLUE}══════════════════════════════════════{C.RESET}")
        print()
        sys.exit(1)
    print(f"{C.BLUE}══════════════════════════════════════{C.RESET}")
    print()


if __name__ == "__main__":
    main()
