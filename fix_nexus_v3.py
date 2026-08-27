# fix_nexus_v3.py — fixes NaN prices leaking through to deep analysis
import re

engine_path = "/Users/dhruvarora/upstox_algo/nexus_alpha/research/openai_engine.py"
with open(engine_path, "r") as f:
    eng = f.read()

# Fix tier0_skip: skip if price is NaN/zero — don't even score it
old = '''def tier0_skip(stock_data: dict) -> tuple[bool, str]:'''
new = '''def tier0_skip(stock_data: dict) -> tuple[bool, str]:
    import math
    price = stock_data.get("price", 0) or 0
    try:
        if price <= 0 or math.isnan(float(price)):
            return True, "NaN price — after-hours data issue, skip"
    except:
        return True, "Invalid price"'''

if old in eng and "NaN price" not in eng:
    eng = eng.replace(old, new)
    print("✅ tier0_skip NaN guard added")
else:
    print("⚠️  tier0_skip already patched or signature differs — check manually")

with open(engine_path, "w") as f:
    f.write(eng)

print("✅ openai_engine.py NaN guard done")
print("\n🎯 Run the executor now: python nexus_super_executor.py")
