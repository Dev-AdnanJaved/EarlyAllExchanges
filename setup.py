#!/usr/bin/env python3
"""
PUMP DETECTOR — First-Time Setup Script
Run this ONCE to set up everything.

Usage: python setup.py
"""

import os
import sys
import json
import shutil
import subprocess


def print_banner():
    print()
    print("=" * 60)
    print("  PUMP DETECTOR — FREE EDITION")
    print("  First-Time Setup")
    print("=" * 60)
    print()


def check_python_version():
    print("[1/6] Checking Python version...")
    v = sys.version_info
    if v.major < 3 or (v.major == 3 and v.minor < 9):
        print(f"  ✗ Python {v.major}.{v.minor} detected. Need 3.9+")
        print("  Download from: https://python.org/downloads")
        sys.exit(1)
    print(f"  ✓ Python {v.major}.{v.minor}.{v.micro}")


def install_dependencies():
    print("\n[2/6] Installing dependencies...")
    try:
        subprocess.check_call([
            sys.executable, "-m", "pip", "install", "-r", "requirements.txt", "-q"
        ])
        print("  ✓ All packages installed")
    except subprocess.CalledProcessError:
        print("  ✗ Failed to install packages")
        print("  Try manually: pip install -r requirements.txt")
        sys.exit(1)


def create_directories():
    print("\n[3/6] Creating directories...")
    dirs = ["data", "logs"]
    for d in dirs:
        os.makedirs(d, exist_ok=True)
        print(f"  ✓ {d}/")


def setup_config():
    print("\n[4/6] Setting up configuration...")
    if os.path.exists("config.json"):
        print("  ✓ config.json already exists")
        return

    if os.path.exists("config.example.json"):
        shutil.copy("config.example.json", "config.json")
        print("  ✓ config.json created from example")
        print("  ⚠ You MUST edit config.json with your API keys!")
    else:
        print("  ✗ config.example.json not found")
        print("  Create config.json manually")


def verify_imports():
    print("\n[5/6] Verifying imports...")
    modules = [
        ("ccxt", "ccxt"),
        ("pandas", "pandas"),
        ("numpy", "numpy"),
        ("requests", "requests"),
        ("schedule", "schedule"),
    ]
    all_ok = True
    for name, mod in modules:
        try:
            __import__(mod)
            print(f"  ✓ {name}")
        except ImportError:
            print(f"  ✗ {name} — run: pip install {name}")
            all_ok = False
    return all_ok


def test_config():
    print("\n[6/6] Checking configuration...")
    if not os.path.exists("config.json"):
        print("  ⚠ config.json not found — create it before running")
        return

    try:
        with open("config.json") as f:
            config = json.load(f)

        exchanges = config.get("exchanges", {})
        configured = 0
        for name, creds in exchanges.items():
            if creds.get("api_key") and creds["api_key"] != "":
                configured += 1
                print(f"  ✓ {name}: API key configured")
            else:
                print(f"  ○ {name}: Not configured (optional)")

        if configured == 0:
            print("\n  ⚠ No exchange API keys configured!")
            print("  The system NEEDS at least 1 exchange API key to work.")
            print("  Edit config.json and add your keys.")
            print("  Keys are FREE — create read-only keys on each exchange.")
        else:
            print(f"\n  ✓ {configured} exchange(s) configured")

        tg = config.get("telegram", {})
        if tg.get("bot_token") and tg["bot_token"] != "":
            print("  ✓ Telegram bot configured")
        else:
            print("  ○ Telegram not configured (alerts will print to console only)")

    except json.JSONDecodeError:
        print("  ✗ config.json has invalid JSON — check syntax")
    except Exception as e:
        print(f"  ✗ Error reading config: {e}")


def print_next_steps():
    print()
    print("=" * 60)
    print("  SETUP COMPLETE")
    print("=" * 60)
    print()
    print("  Next steps:")
    print()
    print("  1. Edit config.json — add your exchange API keys")
    print("     (Create FREE read-only keys on each exchange)")
    print()
    print("  2. Optional: Add Telegram bot token for mobile alerts")
    print("     (Search @BotFather on Telegram)")
    print()
    print("  3. Run the system:")
    print("     python run.py")
    print()
    print("  4. Or run a single scan:")
    print("     python run.py --once")
    print()
    print("=" * 60)


def main():
    print_banner()
    check_python_version()
    install_dependencies()
    create_directories()
    setup_config()
    verify_imports()
    test_config()
    print_next_steps()


if __name__ == "__main__":
    main()