"""One-time login for the Telegram account the sync uses.

Run on your own computer:
    pip install telethon
    python login.py
It asks for the api_id and api_hash from https://my.telegram.org,
then the phone number and the code Telegram sends. It prints a session
string: paste it into the TG_SESSION secret on GitHub and keep it private,
since it gives access to that Telegram account.
"""
from telethon.sessions import StringSession
from telethon.sync import TelegramClient

api_id = int(input("api_id: "))
api_hash = input("api_hash: ").strip()
with TelegramClient(StringSession(), api_id, api_hash) as client:
    print("\nTG_SESSION =\n")
    print(client.session.save())
