# GB power market

A small read-only API for the GB electricity market and Octopus Agile, the household tariff whose price changes every half hour.

It answers four questions:

- What did the system price, the generation mix, and demand do on a given settlement day?
- For a home on Agile, when is the cheapest stretch to run a load for N hours?
- When is the lowest-carbon stretch, and what would Agile charge for it?
- Which way is power flowing through Britain's interconnectors right now?

Visitors can also ask for one email a day when Agile prices drop to a price they choose.

The dashboard is a React app in `frontend`. It reads this API.

## What is collected

| Series | Source | Unit | Why this one |
| --- | --- | --- | --- |
| Agile unit rates | Octopus `standard-unit-rates`, no API key | pence/kWh | The price a household actually pays |
| System buy and sell price | Elexon `DISEBSP` | £/MWh | The official imbalance price, inside the BMRS open licence |
| Generation by fuel | Elexon `FUELHH` | MW | Half-hourly wind, gas, nuclear, and the interconnectors |
| Demand | Elexon `INDO` and `ITSDO` | MW | National demand and transmission-system demand |
| Carbon intensity forecast | Carbon Intensity API, regional `fw48h`, no API key | gCO2/kWh | 48 hours ahead for each Agile region; CC BY 4.0 |

Market Index prices (the day-ahead exchange price) are deliberately not collected. Elexon publishes them, but the open licence does not cover that series; the exchanges do. System price is the Elexon series, and the API also returns it converted to pence/kWh (£/MWh ÷ 10) so it can be read next to Agile.

FUELHH has no solar figure. Embedded solar is not in that metered mix.

Each Agile region maps to one Carbon Intensity region (the DNO licence areas), in `app/regions.py`. The live API returns a region's `data` as an object, while its docs show a one-item list; the parser accepts both. The site credits the forecasts as `carbonintensity.org.uk, CC BY 4.0`.

Elexon responses are reproduced with the attribution `Contains BMRS data © Elexon Limited copyright and database right`.

## Run it

Docker Desktop needs to be running.

```powershell
cd g:\CVProjects\gb-power-market
docker compose up --build
```

The API is then at <http://localhost:8000/docs>. `docker compose up` also starts a scheduler that collects every 30 minutes, for every region, and it collects once as soon as it starts. A one-off run is still:

```powershell
docker compose --profile collect run --rm collect
docker compose --profile collect run --rm collect --region M
```

The dashboard, with the API already running:

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api` to the API on port 8000.

Or, against the published Postgres port, from a local virtualenv:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
$env:DATABASE_URL = "postgresql+psycopg://gbpower:gbpower@localhost:5432/gbpower"
python -m app.migrate
python -m app.collect --source all
```

Useful calls once data is stored:

- `GET /prices/agile?region=C&on=2026-12-03`
- `GET /market/prices?date=2026-12-02`
- `GET /market/generation-mix?date=2026-12-02`
- `GET /market/demand?date=2026-12-02`
- `GET /agile/cheapest-window?hours=2&region=C&kwh=3&from=2026-12-04T00:00:00Z`

`region` is the GSP letter (A–P, no I or O). `C` is London. `kwh` is the energy the job uses over the whole window: a 2 kW dishwasher for 1.5 hours is `hours=1.5&kwh=3`. A naive `from` is read as London local time.

There is no HTTP route that triggers a download. A visitor cannot make the server call Elexon or Octopus. The scheduler process does that on its timer.

## Tests

```powershell
cd backend
pytest
ruff check .
ruff format --check .
```

Collector tests replay JSON saved from the live APIs on 3 December 2026 (`backend/tests/fixtures`). They do not call the network. `pytest` also runs one Postgres test when `DATABASE_URL` starts with `postgresql`. Without that variable the test is skipped. GitHub Actions runs the backend checks and a separate job that type-checks and builds the dashboard.

## Design choices worth being able to explain

**Re-runs do not duplicate.** Each table's primary key is the natural key, and that key includes the time column (`valid_from` or `start_time`, plus `fuel_type` for generation). The collector uses `INSERT ... ON CONFLICT DO UPDATE`. A second run over the same day updates the price and `fetched_at`. It does not add rows. Writes are chunked so a full day of FUELHH stays under SQLite's bound-parameter limit.

**Settlement days are London days, not 48 UTC hours.** `app/settlement.py` is the place this lives. A normal day has 48 half-hours. The clocks-forward day has 46 and the clocks-back day has 50, so period numbers up to 50 are valid and 51 is rejected. Period 1 in summer starts at 23:00 UTC the evening before. The collectors store the `startTime` the API sent. They do not rebuild it as `(period - 1) * 30 minutes` from UTC midnight, which is the bug that mis-files the whole summer day.

**The cheapest window is a contiguous run.** Slots have to be exactly 30 minutes apart. A missing period is a gap, and the gap cannot sit inside the answer. Equal averages keep the earlier start. Prices before `from` are ignored, so the answer is a time you can still use. The search looks 48 hours ahead, which is as far as Agile is published.

**Agile product codes change.** The default `AGILE_PRODUCT_CODE` is `auto`: a collection asks `/products/` once for the open import product and reuses that code for every region. It ignores Agile Outgoing and retired codes. On 4 December 2026 that product is still `AGILE-24-10-01`. The regional tariff is `E-1R-{product}-{GSP}`.

**Timescale is optional.** Compose runs TimescaleDB. The migrate step tries to turn the four tables into hypertables. Each step is logged if it fails, and one failure does not undo the others. The same schema works on plain Postgres. CI uses plain Postgres.

**Schema changes go through Alembic, and only the migrate service applies them.** `app/alembic` is the history. `api` and `schedule` wait until that one-off container exits successfully, so two processes cannot create the tables at once. A database created before Alembic, which already has the tables, is stamped at revision `0001` (the schema it was created with). A later revision still runs. Stamping `head` would have marked that database as finished and skipped the new revision. SQLite tests still use `create_all`.

**The rate limit is per visitor.** Uvicorn is started with `--proxy-headers`. `FORWARDED_ALLOW_IPS` is the list of proxies allowed to say who the visitor is. Behind a load balancer with a stable address, set it to that address. Left at `127.0.0.1`, every user would share the proxy's one allowance. On a host whose proxy address changes, such as Render, Fly, or Cloud Run, the usual value is `*`, and that is safe only when nothing can reach the container except through that proxy.

**Collection runs beside the API.** The `schedule` service collects every 30 minutes (`COLLECT_INTERVAL_SECONDS`), for every region, on the same machine as the API. The database does not have to accept connections from the internet. `.github/workflows/collect.yml` is a manual backup you start by hand; it is not on a timer, because a second timer would collect twice and would store the database password in GitHub. The latest half-hour is published just after it ends, so each run asks for yesterday and today. IRIS, the push feed, can upsert into the same tables later.

**Greenest window is the cheapest-window search on a different number.** Same contiguous-run rule, same tie-break, on forecast gCO2/kWh. The answer also says what Agile charges in that window when those prices are published.

**Price alerts are privacy-first and safe against email scanners.** Sign-up is double opt-in. Only the email, region, threshold and timestamps are stored. The confirmation token is stored as a SHA-256 hash. Unsubscribe links carry an HMAC signature (`ALERT_SECRET`), so nobody can cancel someone else's alert, and unsubscribing deletes the row. Links in emails open a page with a button rather than acting directly, because mail scanners pre-open links. Every alert has `List-Unsubscribe` and one-click `List-Unsubscribe-Post` headers. Sign-up answers the same whether or not the address exists, has a per-visitor hourly limit, and a 10-minute resend cooldown. Unconfirmed sign-ups are deleted after 48 hours. Alerts run after each Agile collection and send at most one email per subscriber per London day. Locally, `EMAIL_BACKEND=console` prints the emails in the `schedule` logs.

**The interconnector map is simplified on purpose.** A coastline of about 70 real points, projected with the east-west scale corrected for latitude, and each cable drawn from its real landing point. FUELHH's sign convention is kept: positive is import into GB.

## Running in Azure

The dashboard is at <https://gbpowerprice.dev>, served by GitHub Pages and deployed by `.github/workflows/pages.yml` on every push that touches `frontend/`. The old storage website now only redirects there.

The API, the half-hour collector and the alert email service (Azure Communication Services with an Azure-managed sending domain, data kept in the UK) are in the resource group `gb-power-rg`. Terraform for that lives in `infra/`. GitHub Actions does not deploy it, because this tenant cannot register an application. Apply from a machine signed in with `az login`.

The written daily market brief is not in this version.

The database password in `docker-compose.yml` is for local use.
