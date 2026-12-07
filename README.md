# UUCC eFootball Championship

Flask-based registration and tournament administration starter for the UUCC eFootball Mobile event.

## Event settings
- 24 confirmed players
- NPR 100 entry fee
- NPR 1,800 winner-takes-all prize
- Direct knockout
- No second prize
- Tournament proceeds only when all 24 slots are confirmed; otherwise cancel and refund.

## Run locally
```bash
py -m pip install -r requirements.txt
py app.py
```
Open http://127.0.0.1:5000

## Configure before deployment
Set `SECRET_KEY`, `DATABASE_URL`, `ADMIN_USERNAME`, and `ADMIN_PASSWORD`.
Never deploy with the default admin credentials. Use PostgreSQL (for example Neon) in production.
Set `DATABASE_URL` to your Neon connection string. `Procfile` is ready for a Gunicorn-compatible host.

## Important operational notes
- Registration uploads are payment evidence only; payments are manually verified by the admin.
- Do not collect or store eSewa/Khalti passwords, OTPs, PINs, or card details.
- The app accepts registrations as pending until an admin approves them.
- The first-round 24-player draw is eight preliminary matches plus eight byes. This is the mathematically correct 24-player single-elimination structure.
- This starter generates preliminary fixtures and records scores. The admin must create later-round fixtures manually; automatic bracket progression is not yet implemented.
- Cancellation/refunds must be handled by the organizer. Do not advertise a tournament as confirmed until 24 paid slots are approved.
