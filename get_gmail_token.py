import json
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/gmail.send"]

# Đọc JSON bằng UTF-8
with open("credentials.json", "r", encoding="utf-8-sig") as f:
    client_config = json.load(f)

flow = InstalledAppFlow.from_client_config(
    client_config,
    scopes=SCOPES
)

credentials = flow.run_local_server(
    port=0,
    access_type="offline",
    prompt="consent"
)

if not credentials.refresh_token:
    raise RuntimeError(
        "Google khong tra ve Refresh Token. "
        "Hay kiem tra OAuth consent va cap quyen lai."
    )

print("\nGMAIL_REFRESH_TOKEN:")
print(credentials.refresh_token)
