ENCORE AUTH OTP UPDATE - MAILJET HTTPS API

Replace these 3 files in the matching locations in your project:
- backend/app.py
- frontend/encore-vscode-quiz/js/pages/auth.js
- frontend/encore-vscode-quiz/js/router.js

This version sends OTP email through Mailjet's HTTPS API (port 443), not Gmail SMTP.
It is suitable for Render Free, which blocks outbound SMTP ports 25, 465 and 587.

SET UP MAILJET BEFORE TESTING
1. Create/sign in to a Mailjet account: https://www.mailjet.com/
2. In Mailjet, open Account Settings / API Key Management and copy the API Key and Secret Key.
3. Open Senders & Domains and add the Gmail address you want Encore to send from.
4. Open that Gmail inbox and click Mailjet's sender-verification link. The sender must be active/verified.
5. In Render > the enCore service > Environment, add:
   MAILJET_API_KEY       = your Mailjet API Key
   MAILJET_SECRET_KEY    = your Mailjet Secret Key
   MAILJET_FROM_EMAIL    = the exact sender address verified in Mailjet
   MAILJET_FROM_NAME     = Encore
6. Save and deploy/restart the service.

IMPORTANT ABOUT USING A GMAIL SENDER
Mailjet allows individual sender-address verification, but free-provider sender domains
such as Gmail cannot be domain-authenticated. Delivery can be less reliable and messages
may land in Spam or be rejected by recipient providers. For a real public launch, use an
email address on a domain you own and configure SPF/DKIM. For a class demo, test first with
your own inbox and check Spam as well as Inbox.

FEATURES
- Customer registration: request email OTP, verify OTP, create USER_ACCOUNT + CUSTOMER.
- Forgot password: request email OTP and reset PasswordHash.
- OTP expiry (5 minutes), resend cooldown (60 seconds), hourly send cap (5), attempt cap (5).
- No additional Python package is required; uses Python standard-library HTTPS support.
- AUTH_OTP must already exist in TiDB.

Do not put API keys in source code or GitHub. Keep them only in Render Environment.
