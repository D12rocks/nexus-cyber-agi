with open("frontend/src/index.css", "r") as f:
    css = f.read()

new_css = """
.log-entry { 
  margin-bottom: 6px; 
  padding: 4px 8px;
  border-radius: 4px;
  background: rgba(255,255,255,0.01);
  border-left: 2px solid transparent;
  white-space: pre-wrap;
  word-wrap: break-word;
}
"""

css = css.replace("""
.log-entry { 
  margin-bottom: 6px; 
  padding: 4px 8px;
  border-radius: 4px;
  background: rgba(255,255,255,0.01);
  border-left: 2px solid transparent;
}
""", new_css)

with open("frontend/src/index.css", "w") as f:
    f.write(css)

print("CSS updated for pre-wrap.")
