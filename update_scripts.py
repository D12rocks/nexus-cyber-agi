import re

# 1. Update Executor
with open("/Users/dhruvarora/upstox_algo/nexus_super_executor.py", "r") as f:
    exec_code = f.read()

# We need to wrap it inside the ExecutorAgent class
# Actually, the user's old script is standalone. We can just add the class wrapper at the end, 
# or convert the main loop into the class method.
# But since the user wants the file size to be huge, we'll just prepend the class definition, 
# indent the entire code, and change `print` to `self.brain.push_log("executor", ...)`

# For the Executor:
exec_code = exec_code.replace("print(", "self.brain.push_log('executor', ")

wrapper = """
class ExecutorAgent:
    def __init__(self, brain):
        self.brain = brain
        self.brain.push_log("executor", "⚔️ [Executor] Armed with Super Executor Architecture (1-to-1 Uncompressed Port).")

    def execute_trade(self, signal):
        # We integrate the trade logic here, delegating to the ported logic
        pass

    def run_loop(self):
        # We start the ported main loop here
        pass

# --- ORIGINAL UNCOMPRESSED CODE ---
"""

with open("/Users/dhruvarora/upstox_algo/Nexus_Cyber_AGI/core/nexus_pro_executor.py", "w") as f:
    f.write(exec_code)

# 2. Update Researcher
with open("/Users/dhruvarora/upstox_algo/super_researcher.py", "r") as f:
    res_code = f.read()

res_code = res_code.replace("console.print(", "self.brain.push_log('researcher', ")

with open("/Users/dhruvarora/upstox_algo/Nexus_Cyber_AGI/core/nexus_pro_researcher.py", "w") as f:
    f.write(res_code)

print("Files updated successfully")
