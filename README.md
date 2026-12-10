# Grimsim

A Warhammer 40,000 army builder, combat calculator and game tracker.

**Rules edition:** Grimsim is intended for **Warhammer 40,000 11th edition, as of the
10/14/2026 update**. Its rules (combat resolution, stratagem timings, secondary
missions, etc.) follow that edition and may not match earlier or later ones.

## Features

- **Lists:** build army lists from datasheets, detachments and units, each owned by a
  user.
- **Calculator:** resolve one unit attacking another, with weapon, datasheet, faction
  and stratagem rules applied.
- **Games:** track two-player games through battle rounds, turns and phases, with CP,
  stratagems, primary and secondary missions, and VP. Several games can run at once.

## Running

Copy `.env.example` to `.env` and set a password, then:

```
docker compose up --build -d
```

The app is served at http://localhost:8080. Data is kept in the `pgdata` Docker
volume, so rebuilding keeps it. `docker compose down -v` deletes the volume and
everything in it.

On startup the backend creates any missing tables and seeds reference data
(factions, datasheets, abilities, core stratagems, ...). Seeding only adds what's
missing, so it's safe to run against an existing database.

Game data (units, detachments, datasheets, stratagems, mission cards) is
seeded from JSON files in `backend/app/data/`, which aren't committed - see
[backend/app/data/README.md](backend/app/data/README.md) for the format.

Units' points aren't in those files and aren't seeded. They're imported into
the database from the Munitorum Field Manual website. Run this on a new
database, and again whenever GW updates points:

```
docker compose exec backend python -m app.services.import.unit_points --dry-run   # report only
docker compose exec backend python -m app.services.import.unit_points
```

Units already in lists are re-priced. Datasheets it can't match keep their
points and are listed. `--only <faction-slug> ...` imports some factions;
`--save <file>` / `--from-file <file>` save what was fetched and import it
elsewhere (see the top of `backend/app/services/import/unit_points.py`).

## Development

Backend tests use an in-memory SQLite database:

```
cd backend
pip install -r requirements-dev.txt
pytest
```

Frontend (Vite + React), with `/api` proxied to a backend on port 8000:

```
cd frontend
npm install
npm run dev
```
