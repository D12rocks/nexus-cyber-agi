import sys
sys.path.append('core')
import json

with open("data/nexus_pro_state.json", "r") as f:
    data = json.load(f)
    print("trades_today:", data.get("trades_today"))
    print("brokerage_est:", data.get("brokerage_est"))
