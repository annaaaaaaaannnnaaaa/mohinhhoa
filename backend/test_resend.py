
import resend
import os

resend.api_key = os.environ["RESEND_API_KEY"]

r = resend.Emails.send({
    "from": "onboarding@resend.dev",
    "to": "annalee191106@gmail.com",
    "subject": "Encore - Test Email",
    "html": "<p>Resend is working!</p>"
})

print(r)
