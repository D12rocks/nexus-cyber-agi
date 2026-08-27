import requests
from flask import Flask, request
from config import API_KEY, API_SECRET, REDIRECT_URI, TOKEN_FILE

app = Flask(__name__)


@app.route("/")
def callback():
    code = request.args.get("code")

    if not code:
        return "No authorization code received."

    print("\n✅ Authorization Code Received:\n", code)

    token_url = "https://api.upstox.com/v2/login/authorization/token"

    payload = {
        "code": code,
        "client_id": API_KEY,
        "client_secret": API_SECRET,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code"
    }

    headers = {
        "accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded"
    }

    response = requests.post(token_url, headers=headers, data=payload)
    token_data = response.json()

    if "access_token" in token_data:
        access_token = token_data["access_token"]

        with open(TOKEN_FILE, "w") as f:
            f.write(access_token)

        print("\n🎉 Access Token Saved to access_token.txt")
        return "Access token generated successfully. You can close this tab."

    else:
        print("\n❌ Token Error:\n", token_data)
        return "Token generation failed. Check terminal."


if __name__ == "__main__":
    login_url = (
        "https://api.upstox.com/v2/login/authorization/dialog"
        f"?response_type=code&client_id={API_KEY}&redirect_uri={REDIRECT_URI}"
    )

    print("\n🚀 STEP 1: Copy this URL and open in your browser:\n")
    print(login_url)
    print("\nAfter login, token will auto-save.\n")

    app.run(port=8000)
    #python3 auth_server.py
    #kill lsof -9