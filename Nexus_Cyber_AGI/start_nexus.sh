#!/bin/bash
echo "🚀 Booting Nexus AGI Brain with Anti-Sleep (Caffeinate)..."
echo "This will prevent your Mac from sleeping while the script is running."
echo "---------------------------------------------------"
# -i prevents idle sleep
# -s prevents system sleep when plugged in
caffeinate -i -s python3 core/nexus_agi_brain.py
