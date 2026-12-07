# UUCC eFootball Championship

Flask-based registration and tournament administration website.

## Tournament rules
- 24 players, NPR 100 entry fee.
- First 24 valid registrations are automatically confirmed; admin can remove a player before fixtures are generated.
- Admin uploads the payment QR; it appears on the public registration page.
- 8 groups of 3 players. Each group plays a round robin (3 matches).
- The top-ranked player in each group advances to the quarter-finals.
- 4 quarter-final winners advance to 2 semi-finals; the 2 semi-final winners play the final.
- Group standings use points (win 3, draw 1), goal difference, then goals scored. If still tied, name order is used as the final automatic tie-break.
- Champion receives NPR 1,800. No second prize.

## Deploy to Vercel
Set SECRET_KEY, DATABASE_URL (Neon PostgreSQL), ADMIN_USERNAME, ADMIN_PASSWORD, and CLOUDINARY_URL in Vercel. Cloudinary URL format: cloudinary://API_KEY:API_SECRET@CLOUD_NAME. Use a valid Cloudinary credential; never commit secrets to GitHub. Vercel routes through api/index.py.

Persistent services are required: Neon for database and Cloudinary for uploaded payment QR/proofs.

## Run locally
Install requirements with py -m pip install -r requirements.txt, then run py app.py. Open http://127.0.0.1:5000.

## Admin workflow
1. Sign in at /admin/login.
2. Upload or replace the payment QR.
3. Monitor the first 24 registrations; remove any invalid player if necessary.
4. When all 24 slots are filled, generate the 8 groups.
5. Enter each group match score. When all 24 group matches are complete, quarter-finals appear automatically.
6. Enter quarter-final and semi-final scores to generate the next round automatically; enter the final score to declare the champion.

Payment proofs are supporting evidence only; verify payments outside the website. Do not collect payment PINs, OTPs, passwords, or card details.
