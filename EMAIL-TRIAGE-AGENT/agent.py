import os
import pickle
import base64
import datetime
import time
import requests

from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

OPENROUTER_API_KEY = "sk-or-v1-921b34719003bca2f9d4599eeeea8b9dfef1b79673a3b460623dbcxxxxxxxxx"  

SCOPES = [
    'https://www.googleapis.com/auth/gmail.modify',
    'https://www.googleapis.com/auth/calendar'
]

def get_google_services():
    creds = None

    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as token:
            creds = pickle.load(token)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                'credentials.json', SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open('token.pickle', 'wb') as token:
            pickle.dump(creds, token)

    gmail = build('gmail', 'v1', credentials=creds)
    calendar = build('calendar', 'v3', credentials=creds)

    return gmail, calendar

def get_emails(gmail, max_results=3):
    results = gmail.users().messages().list(
        userId='me',
        maxResults=max_results,
        labelIds=['INBOX']
    ).execute()

    messages = results.get('messages', [])
    emails = []

    for msg in messages:
        txt = gmail.users().messages().get(
            userId='me',
            id=msg['id'],
            format='full'
        ).execute()

        payload = txt['payload']
        headers = payload.get('headers', [])

        subject = next(
            (h['value'] for h in headers if h['name'] == 'Subject'),
            'No Subject'
        )
        sender = next(
            (h['value'] for h in headers if h['name'] == 'From'),
            'Unknown'
        )

        body = ""

        if 'parts' in payload:
            for part in payload['parts']:
                if part['mimeType'] == 'text/plain':
                    data = part['body'].get('data')
                    if data:
                        body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                        break
        else:
            data = payload.get('body', {}).get('data')
            if data:
                body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')

        emails.append({
            'id': msg['id'],
            'subject': subject,
            'sender': sender,
            'body': body[:500]
        })

    return emails

def analyze_email(email):
    prompt = f"""You are an email triage assistant. Analyze this email and respond in exactly this format:

PRIORITY: [HIGH/MEDIUM/LOW]
REASON: [one sentence why]
DRAFT_REPLY: [a professional 2-3 sentence reply]

Email Details:
From: {email['sender']}
Subject: {email['subject']}
Body: {email['body']}"""

    try:
        response = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": "openai/gpt-4o-mini",  
                "messages": [{"role": "user", "content": prompt}]
            }
        )

        data = response.json()

        if "choices" in data:
            return data['choices'][0]['message']['content']
        else:
            print("❌ API ERROR:", data)
            return "ERROR: API failed"

    except Exception as e:
        print("❌ EXCEPTION:", e)
        return "ERROR: Failed to analyze email"


# ================================
# CALENDAR BLOCK
# ================================
def block_calendar_time(calendar, subject):
    now = datetime.datetime.utcnow()

    start = (now + datetime.timedelta(hours=1)).isoformat() + 'Z'
    end = (now + datetime.timedelta(hours=1, minutes=30)).isoformat() + 'Z'

    event = {
        'summary': f'Handle Email: {subject[:40]}',
        'description': 'Blocked by Email Triage Agent',
        'start': {'dateTime': start, 'timeZone': 'Asia/Kolkata'},
        'end': {'dateTime': end, 'timeZone': 'Asia/Kolkata'},
    }

    calendar.events().insert(calendarId='primary', body=event).execute()
    print(f"📅 Calendar block created for: {subject[:40]}")


# ================================
# MAIN
# ================================
def main():
    print(" Email Triage Agent Starting...\n")

    if not OPENROUTER_API_KEY:
        print(" ERROR: Add your OpenRouter API key first.")
        return

    gmail, calendar = get_google_services()
    print(" Connected to Gmail & Calendar\n")

    emails = get_emails(gmail, max_results=3)

    print(f"📬 Found {len(emails)} emails\n")
    print("=" * 60)

    for i, email in enumerate(emails, 1):
        print(f"\n📧 Email {i}: {email['subject']}")
        print(f"From: {email['sender']}")

        analysis = analyze_email(email)

        print(f"\n AI Analysis:\n{analysis}")

        if "PRIORITY: HIGH" in analysis:
            block_calendar_time(calendar, email['subject'])

        print("\n" + "=" * 60)
        time.sleep(2)

    print("\n Triage complete!")


from flask import Flask

app = Flask(__name__)

@app.route("/")
def home():
    return "Email Agent Running "

@app.route("/run")
def run_agent():
    main()
    return "Triage Completed "

if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
