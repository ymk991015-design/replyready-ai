# ReplyReady AI Deploy Notes

This folder is a deployable Flask wrapper for the ReplyReady AI MVP.

## Local run

```powershell
cd "C:\Users\WwwILL\Documents\Cowork OS\AiReady\replyready_app"
python -m pip install -r requirements.txt
python app.py
```

Open:

```text
http://localhost:5050/app
```

## Render settings

Create a new Render Web Service from this folder.

Build command:

```text
pip install -r requirements.txt
```

Start command:

```text
gunicorn app:app
```

Environment variables:

```text
APP_BASE_URL=https://YOUR-RENDER-SERVICE.onrender.com
FLASK_SECRET=<generate a long random value>
SHOPIFY_CLIENT_ID=<from Shopify app>
SHOPIFY_CLIENT_SECRET=<from Shopify app>
SHOPIFY_SCOPES=
DEEPSEEK_API_KEY=<optional, enables real AI replies>
DEEPSEEK_MODEL=deepseek-chat
```

Keep `SHOPIFY_SCOPES` empty for the first low-permission version.
If `DEEPSEEK_API_KEY` is missing, the app still works with built-in template fallback replies.

## Shopify app URLs

App URL:

```text
https://YOUR-RENDER-SERVICE.onrender.com/app
```

Allowed redirection URL:

```text
https://YOUR-RENDER-SERVICE.onrender.com/auth/callback
```

Privacy policy:

```text
https://YOUR-RENDER-SERVICE.onrender.com/privacy
```

Terms of service:

```text
https://YOUR-RENDER-SERVICE.onrender.com/terms
```

## First-review strategy

- Select only the embedded app capability.
- Do not request order, customer, checkout, payment, POS, or theme scopes.
- Explain that the first version is a copy-paste customer reply assistant.
- Explain that AI only uses text merchants manually paste into the app.
- If Shopify asks why no data access is requested, say the app does not need Shopify data in the first version.
- The app includes Shopify App Bridge and checks session tokens when embedded.

## GitHub upload

Recommended: create a new GitHub repository for this app instead of using the AiReady repository that is already under review.

This folder is already initialized as a Git repository and has an initial commit. After creating an empty GitHub repository, push from this folder:

```powershell
cd "C:\Users\WwwILL\Documents\Cowork OS\AiReady\replyready_app"
git remote add origin https://github.com/YOUR_USERNAME/replyready-ai.git
git push -u origin main
```

Then connect this new repository to Render.

If Git says `remote origin already exists`, use:

```powershell
git remote set-url origin https://github.com/YOUR_USERNAME/replyready-ai.git
git push -u origin main
```

## Render deploy flow

1. Create a new Render Web Service.
2. Connect the new `replyready-ai` GitHub repository.
3. Use the repository root as the root directory.
4. Confirm the build command is `pip install -r requirements.txt`.
5. Confirm the start command is `gunicorn app:app`.
6. Add the environment variables listed above.
7. Deploy, then copy the final Render URL back into `APP_BASE_URL`.

## Important limitation

The OAuth wrapper currently stores install state in the browser session only. This is enough for a first low-permission UI prototype, but before public app review you may want persistent shop install storage if Shopify requires repeated install state checks.
