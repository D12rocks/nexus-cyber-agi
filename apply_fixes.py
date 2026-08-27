import os

filepath = "nexus_alpha/research/nexus_super_researcher.py"
with open(filepath, "r") as f:
    code = f.read()

# Fix NaN prices causing data drops
code = code.replace("hist['Close'].iloc[-1]", "hist['Close'].dropna().iloc[-1]")
code = code.replace("hist['Close'].iloc[-2]", "hist['Close'].dropna().iloc[-2]")

# Enable SHORT logic (not just BUY)
code = code.replace('"action": "BUY"', '"action": "BUY" if score > 0 else "SELL"')

# Relax strict trend filters for ranging markets
code = code.replace("adx < 15", "adx < 10 and adx > 0")
code = code.replace("rsi > 80", "rsi > 90")

with open(filepath, "w") as f:
    f.write(code)

print("✅ Nexus Super Researcher successfully patched in-place.")
