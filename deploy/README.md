# Publishing renders to the website

`cpr.py publish <job>` puts a job's interactive 3D viewer on the web at `<baseUrl>/<id>` (8 random characters), for example
`https://avaloncabinets.com/renders/k7m3qx9a`.

Each viewer is one self-contained HTML file (three.js and the job are inside it). It is stored in
**Cloudflare Workers KV** and served by the small Worker in `worker.js`, which runs only on the route
`<domain>/renders/*`, so the rest of the website is untouched.

Pages are **unlisted, not private**: anyone with the link can open one, but nobody can list them or guess a
link, and search engines are told not to index them.

## Commands

| Command | What it does |
|---|---|
| `publish <job>` | Builds the viewer, uploads it and prints the link. The first publish makes a random 8-character link (letters and digits, no look-alikes such as 0/o or 1/l) and saves it in `job.json` (`"publish"`), so republishing after changes keeps the **same link**. |
| `publish <job> --new-link` | Makes a fresh link and takes the old one down (for example if a link was shared with the wrong person). |
| `unpublish <job>` | Takes the viewer down and forgets the link. |
| `published` | Lists published jobs with their links and dates. |

Changes can take up to a minute to show everywhere.

## One-time setup

### Cloudflare (done once per account)

1. The domain must use Cloudflare DNS, with the main record **proxied** (orange cloud), so the Worker route applies.
2. Create a Workers KV namespace, e.g. `avalon-renders`.
3. Create a Worker, e.g. `avalon-renders`, from `worker.js`, with a KV binding named **`RENDERS`** to that namespace.
4. Add the route `avaloncabinets.com/renders/*` to the Worker (zone `avaloncabinets.com`).

### This computer

1. Create `publish.config.json` in the project folder (it is git-ignored):

   ```json
   {
     "accountId": "<Cloudflare account id>",
     "namespaceId": "<KV namespace id>",
     "baseUrl": "https://avaloncabinets.com/renders/"
   }
   ```

2. Create a Cloudflare **API token** (dashboard > My Profile > API Tokens > Create Token > Custom token) with
   one permission, **Account > Workers KV Storage > Edit**, limited to your account. Then store it as a
   user environment variable named `CPR_CF_TOKEN`. In PowerShell:

   ```powershell
   [Environment]::SetEnvironmentVariable("CPR_CF_TOKEN", "<paste token>", "User")
   ```

   Open a new terminal afterwards. Never put the token in a file inside this project: the project is on GitHub.

## Checking a published page

```
curl -I https://avaloncabinets.com/renders/<id>
```

should answer `200` with `X-Robots-Tag: noindex, nofollow, noarchive`. A wrong or removed link answers `404`.
