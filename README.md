# UUCC eFootball Championship

Flask-based registration and tournament administration website for the UUCC eFootball Mobile event.

## Event settings
- 24 confirmed players
- NPR 100 entry fee
- NPR 1,800 winner-takes-all prize
- Direct knockout, no second prize
- Tournament proceeds only when all 24 slots are confirmed; otherwise cancel and refund.

## Deploy to Vercel
1. Import this GitHub repository into Vercel.
2. Set the framework preset to **Other** if Vercel does not detect Python automatically.
3. Add these Project Environment Variables for Production (and Preview if needed):
   - `SECRET_KEY`: long random secret string
   - `DATABASE_URL`: Neon PostgreSQL connection string (include SSL mode as required by Neon)
   - `ADMIN_USERNAME`: your private admin username
   - `ADMIN_PASSWORD`: strong unique admin password
   - `CLOUDINARY_URL`: Cloudinary URL in the form `cloudinary://API_KEY:API_SECRET@CLOUD_NAME`
4. Deploy. The Vercel entrypoint is `api/index.py`; routing is configured in `vercel.json`.
5. Test registration, admin login, payment screenshot upload, and bracket pages after deployment.

**Persistent services are required:** Vercel's serverless filesystem is temporary. Use Neon PostgreSQL for records and Cloudinary for payment proof images. The app intentionally refuses to start on Vercel if `SECRET_KEY` or `DATABASE_URL` is missing, and refuses payment screenshot uploads if Cloudinary is not configured.

## Run locally
```bash
py -m pip install -r requirements.txt
py app.py
```
Open http://127.0.0.1:5000. For local development only, SQLite and local uploads are used when the hosted services are not configured.

## Operational notes
- Payment screenshots are evidence only; the admin manually verifies payments.
- Never collect eSewa/Khalti passwords, OTPs, PINs, or card details.
- Registrations remain pending until approved by the admin.
- A 24-player single-elimination draw requires eight preliminary matches and eight byes into the Round of 16.
- This starter creates preliminary fixtures and records scores. Later-round fixtures must still be arranged manually; automatic bracket progression is not implemented.
- Cancellation/refunds are handled by the organizer. Do not confirm the event until 24 paid slots are approved.
