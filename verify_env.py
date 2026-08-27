#!/usr/bin/env python3
import sys
import os
from pathlib import Path

# ── Colors ──
G = "\033[92m"; R = "\033[91m"; Y = "\033[93m"; NC = "\033[0m"

def check_pkg(name):
    try:
        __import__(name)
        print(f"{G}✅ {name:<15} found{NC}")
        return True
    except ImportError:
        print(f"{R}❌ {name:<15} MISSING{NC}")
        return False

def check_file(path):
    if os.path.exists(path):
        print(f"{G}✅ {path:<20} exists{NC}")
        return True
    else:
        print(f"{R}❌ {path:<20} MISSING{NC}")
        return False

def main():
    print(f"\n--- NEXUS ALPHA ENVIRONMENT DIAGNOSTICS ---\n")
    
    # 1. Check Python
    print(f"Python version: {sys.version.split()[0]}")
    if not hasattr(sys, 'real_prefix') and not (sys.base_prefix != sys.prefix):
        print(f"{Y}⚠️  NOT running in a virtual environment!{NC}")
    else:
        print(f"{G}✅ Running in virtual environment: {sys.prefix}{NC}")

    # 2. Check Packages
    print(f"\nScanning dependencies...")
    pkgs = ["yfinance", "rich", "pandas", "numpy", "requests", "dotenv", "feedparser", "flask"]
    results = [check_pkg(p) for p in pkgs]
    
    # 3. Check Files
    print(f"\nScanning critical files...")
    files = [".env", "access_token.txt", "nutana_alpha_report.json", "nexus_alpha/research/openai_engine.py"]
    results += [check_file(f) for f in files]

    # 4. Check Environment Variables
    print(f"\nScanning environment variables...")
    from dotenv import load_dotenv
    load_dotenv()
    vars = ["OPENAI_API_KEY", "GEMINI_API_KEY", "OPENALGO_API_KEY", "API_KEY", "API_SECRET"]
    for v in vars:
        val = os.getenv(v)
        if val:
            print(f"{G}✅ {v:<20} set{NC}")
        else:
            print(f"{R}❌ {v:<20} NOT SET{NC}")

    if all(results):
        print(f"\n{G}🏆 ENVIRONMENT READY{NC}\n")
    else:
        print(f"\n{R}❌ ENVIRONMENT HAS ISSUES. Install missing packages or set keys.{NC}\n")

if __name__ == "__main__":
    main()
