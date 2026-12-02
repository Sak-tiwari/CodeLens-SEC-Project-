# Deploying the dashboard on Vercel

The `Student 4/` app runs on Vercel as one Flask function. Three things differ from running it
on a laptop, and the code handles each one automatically when it detects Vercel:

| On a laptop | On Vercel | Code |
|---|---|---|
| SQLite file `codelens.db` | PostgreSQL (Neon, from the Vercel Marketplace), because a function's disk is temporary | `backend/database.py` uses Postgres whenever `DATABASE_URL` is set |
| GCC on the same machine | Each evaluation runs in its own **Vercel Sandbox** (a separate micro-VM, network cut off before the student's program runs, destroyed afterwards). The function has no compiler, and untrusted code must not run inside the web server | `backend/runner.py` |
| Sessions could live in memory | Several function instances may serve one user, so sessions are stored in the database (only a SHA-256 of each token) | `backend/auth.py` |

The built-in passwords are **refused on Vercel**, because this public repository's tests contain
them. Sign-in only works after you set your own (step 3).

## One-time setup

Run these from the `Student 4/` folder. You need a Vercel account (`vercel login`).

1. **Create and link the project**
   ```bash
   vercel link            # create a new project, e.g. "codelens"
   ```
2. **Add a database**: Vercel dashboard → the project → Storage → Create → **Neon** (free plan),
   or `vercel integration add neon`. This adds `DATABASE_URL` to the project's environment.
3. **Set your own passwords** (you will be prompted for each value; do not commit them):
   ```bash
   vercel env add CODELENS_TEACHER_PASSWORD production
   vercel env add CODELENS_STUDENT_PASSWORD production
   ```
4. **Deploy**
   ```bash
   vercel deploy --prod
   ```
   The first request on an empty database creates the tables and the demo data (it compiles the
   14 demo programs in sandboxes, so it takes a little while once).

## Optional: faster grading with a GCC snapshot

Without a snapshot, each sandbox checks for GCC and installs it if the image lacks it. To skip
that, create one sandbox with GCC installed, snapshot it, and give the snapshot id to the app:

```bash
sandbox create --name codelens-gcc
sandbox exec --sudo codelens-gcc -- bash -c "apt-get update && apt-get install -y gcc libc6-dev"
sandbox snapshot codelens-gcc --expiration 0        # prints snap_...
vercel env add CODELENS_SANDBOX_SNAPSHOT production  # paste the snap_... id
```

## Environment variables

| Variable | Purpose |
|---|---|
| `DATABASE_URL` (or `POSTGRES_URL`) | PostgreSQL connection string; set by the Neon integration |
| `CODELENS_TEACHER_PASSWORD`, `CODELENS_STUDENT_PASSWORD` | Required on Vercel |
| `CODELENS_SANDBOX_SNAPSHOT` | Optional snapshot with GCC preinstalled |
| `CODELENS_EXECUTOR` | `sandbox` or `local`; defaults to `sandbox` on Vercel, `local` elsewhere |

Sandbox authentication needs no variable: on Vercel the SDK uses the project's OIDC token.

## Limits to know

- Each graded submission starts a sandbox (a few seconds) and uses Sandbox time from the
  team's plan. The "Transformations" demo grades 6 variants, "Reset demo data" grades 14.
- The SSCD evaluation is computed once per function instance (about 9 s the first time).
- Wrong-password throttling is counted per function instance.
