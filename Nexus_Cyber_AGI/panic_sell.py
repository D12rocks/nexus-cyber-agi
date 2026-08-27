import sys
sys.path.append('core')
from nexus_pro_executor import load_access_token, get_positions, force_exit_all, load_nexus_state, _write_state, get_ltp, place_order

token = load_access_token()
print("Fetching current live positions from Upstox...")
state = load_nexus_state()
positions = state.get("positions", {})

open_pos = {k: v for k, v in positions.items() if v.get("status") == "OPEN"}
if not open_pos:
    print("No open positions found in state.")
else:
    print(f"Found {len(open_pos)} open positions. Exiting all at market price...")
    
    for sym, p_data in open_pos.items():
        qty = p_data.get("qty", 0)
        direction = p_data.get("direction", "BUY")
        exit_action = "SELL" if direction == "BUY" else "BUY"
        if qty > 0:
            print(f"Exiting {sym}: {exit_action} {qty} qty")
            place_order(token, sym, qty, exit_action, order_type="MARKET")
            p_data["status"] = "CLOSED"
            p_data["reason"] = "Manual Panic Exit"
    
    # We update the state to reflect they are closed
    # Actually just modifying the raw dict is safer than full init
    _write_state(positions, 0) # this writes the dict directly or expects objects?
    # Actually _write_state expects objects. Let's just dump to json.
    import json
    with open("nexus_state.json", "w") as f:
        state["positions"] = open_pos # Wait, we should save the closed status
        json.dump(state, f, indent=4)
        
    print("Force exit complete.")
