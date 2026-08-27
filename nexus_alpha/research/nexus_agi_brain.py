import os
import json
import time
import ast
import re
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

JOURNAL_FILE = os.path.join(os.path.dirname(__file__), "../../nexus_trade_journal.json")
CONFIG_FILE = os.path.join(os.path.dirname(__file__), "nexus_config.py")

def run_agi_brain():
    print("🧠 INITIALIZING NEXUS AGI BRAIN...")
    
    if not os.path.exists(JOURNAL_FILE):
        print("❌ No trade journal found. Cannot reflect.")
        return

    try:
        with open(JOURNAL_FILE, "r") as f:
            journal = json.load(f)
    except Exception as e:
        print(f"❌ Error reading journal: {e}")
        return

    # Robust extraction of closed trades
    closed_trades = []
    
    # Format 1: List of objects with event_type (New flat format)
    # Format 2: List of daily dicts with "entries" (Old nested format)
    
    for item in journal:
        # Check flat format
        if isinstance(item, dict) and item.get("event_type") == "TRADE_CLOSED":
            closed_trades.append(item.get("data", {}))
        # Check nested format
        elif isinstance(item, dict) and "entries" in item:
            for entry in item["entries"]:
                ev = entry.get("ev", "")
                if ev in ("SELL", "EXIT", "CLOSE") or "pnl" in entry.get("det", {}):
                    trade_data = entry.get("det", {})
                    trade_data["symbol"] = entry.get("sym")
                    closed_trades.append(trade_data)
    
    if len(closed_trades) < 2:
        print(f"⚠️ Not enough closed trades ({len(closed_trades)}) to form insights.")
        return
        
    def get_pnl(t):
        try: return float(t.get("pnl", 0))
        except: return 0.0

    wins = [c for c in closed_trades if get_pnl(c) > 0]
    losses = [c for c in closed_trades if get_pnl(c) <= 0]
    
    win_rate = len(wins) / len(closed_trades) if closed_trades else 0
    
    print(f"📊 Analyzing {len(closed_trades)} recent trades. Win rate: {win_rate*100:.1f}%")
    
    # Send performance metrics to OpenAI for analysis
    analysis_prompt = f"""You are the Nexus AGI Brain. You rewrite your own system configuration based on trade history.
Here is your recent trade history summary:
Total Trades: {len(closed_trades)}
Wins: {len(wins)}
Losses: {len(losses)}
Win Rate: {win_rate*100:.1f}%

Recent Losses:
{json.dumps(losses[-5:], indent=2)}

Your task:
Identify a single configuration variable in 'nexus_config.py' that should be tweaked to improve performance, or invent a new one.
Output ONLY a JSON with two keys:
"variable_name": The EXACT name of the Python variable (e.g. MIN_COMPOSITE_SCORE)
"new_value": The new value (e.g. 0.45 or True)
"reasoning": Why you are making this change.
Do NOT use markdown. Output raw JSON."""

    try:
        client = OpenAI(api_key=OPENAI_API_KEY)
        resp = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": analysis_prompt}],
            response_format={ "type": "json_object" }
        )
        
        suggestion = json.loads(resp.choices[0].message.content)
        var_name = suggestion.get("variable_name")
        new_value = suggestion.get("new_value")
        reasoning = suggestion.get("reasoning")
        
        print(f"\n💡 AGI INSIGHT: {reasoning}")
        print(f"⚙️ PROPOSED EDIT: {var_name} = {new_value}")
        
        # Apply the edit to nexus_config.py
        with open(CONFIG_FILE, "r") as f:
            config_content = f.read()
            
        # Regex to replace existing variable or append
        pattern = rf"^({var_name}\s*=\s*)(.*)$"
        if re.search(pattern, config_content, re.MULTILINE):
            new_content = re.sub(pattern, rf"\1{new_value}", config_content, flags=re.MULTILINE)
            print(f"✅ Modified existing variable {var_name}")
        else:
            new_content = config_content + f"\n# AGI INJECTED VARIABLE\n{var_name} = {new_value}\n"
            print(f"✅ Injected NEW variable {var_name}")
            
        with open(CONFIG_FILE, "w") as f:
            f.write(new_content)
            
        print("💾 Config updated successfully.")
        
    except Exception as e:
        print(f"❌ AGI Brain Error: {e}")

if __name__ == "__main__":
    run_agi_brain()
