"""Run on your own computer to create a new GMAIL_REFRESH_TOKEN (OAuth client type: Desktop app).
    python backend/get_gmail_token.py
Sign in with the sender Gmail account. Never commit the printed token."""
from getpass import getpass

from google_auth_oauthlib.flow import InstalledAppFlow

flow = InstalledAppFlow.from_client_config(
    {"installed": {
        "client_id": input("GMAIL_CLIENT_ID: ").strip(),
        "client_secret": getpass("GMAIL_CLIENT_SECRET (hidden): ").strip(),
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
    }},
    scopes=["https://www.googleapis.com/auth/gmail.send"],
)
credentials = flow.run_local_server(port=0, access_type="offline", prompt="consent")
print("\nGMAIL_REFRESH_TOKEN=" + credentials.refresh_token)
