# Google Sheets setup

The bot reads and writes your sheet through a **service account**, a robot Google identity that
only sees sheets you explicitly share with it.

## 1. Create a project and enable the API

1. Open <https://console.cloud.google.com/> and create a new project, for example `daneshvar`.
   Use a dedicated project, not one that holds other things.
2. Go to **APIs & Services > Library**, search **Google Sheets API**, and click **Enable**.

## 2. Create the service account

1. Go to **IAM & Admin > Service Accounts > Create service account**.
2. Name it `daneshvar`. Skip the optional role and user-access steps.
3. Open the new account, go to **Keys > Add key > Create new key > JSON**.
4. A JSON file downloads. Save it as `service_account.json` next to the bot (never commit it).
5. Note its email address (`client_email` in the file).

## 3. Get the template as a native Google Sheet

1. Upload `template/Daneshvar.xlsx` to Google Drive.
2. Right click it and open with **Google Sheets**.
3. Choose **File > Save as Google Sheets**. This creates a native copy. Use that copy.

## 4. Share with the service account

Click **Share**, paste the service account email, give **Editor** access, and uncheck "Notify".

## 5. Verify

```bash
python -m bot.doctor "<your sheet url>"
```

## Many users, one service account

In public mode every user shares their own sheet with the same service account email. The bot shows
that email in the `/connect` instructions. See [PRIVACY.md](PRIVACY.md) and [SECURITY.md](../SECURITY.md).

## Quotas

The Sheets API allows about 60 reads per minute per user and 300 per minute per project. The bot
reads each tab once and caches it for `CACHE_TTL_SECONDS` (default 30). If many users hit limits,
raise the TTL.
