# raf_master_raspored

Sistem za automatsko kreiranje rasporeda nastave na fakultetu. Master rad, Računarski fakultet.

- [Specifikacija](docs/specifikacija.md)
- [Tabla sa zadacima](https://github.com/users/xstraza/projects/1)

## Pokretanje

Potreban je Docker sa Docker Compose dodatkom.

```bash
docker compose up --build
```

| Deo | Adresa |
|---|---|
| Veb interfejs | http://localhost:5173 |
| API | http://localhost:8000/api/health |
| Opis API-ja | http://localhost:8000/docs |
| PostgreSQL | `localhost:5432`, baza, korisnik i lozinka `raspored` |

Migracije baze se primenjuju pri pokretanju bekenda. Izmene koda u `backend/` i `frontend/` učitavaju se bez ponovnog pokretanja.

## Podaci

Fajlovi sa stvarnim podacima sadrže lične podatke zaposlenih i ne čuvaju se u repozitorijumu. Direktorijum `data/` je u `.gitignore`. Za rad sa stvarnim podacima u njega treba staviti:

- `raspodela.json`: raspodela nastave, ulaz za uvoz
- `RAF Raspored.csv`: postojeći gotov raspored, primer izlaza

Bekend kontejner vidi ovaj direktorijum kao `/data`.

## Razvoj bez Dockera

Bekend koristi [uv](https://docs.astral.sh/uv/) i Python 3.12:

```bash
cd backend
uv sync
uv run pytest
uv run uvicorn app.main:app --reload
```

Frontend traži Node 22 (vidi `frontend/.nvmrc`):

```bash
cd frontend
npm ci
npm run dev
```

## Struktura

| Putanja | Sadržaj |
|---|---|
| `backend/` | API: FastAPI, SQLAlchemy, Alembic migracije, pytest testovi |
| `frontend/` | Veb interfejs: React, TypeScript, Vite |
| `docs/` | Specifikacija |
| `data/` | Lokalni fajlovi sa podacima, nisu u repozitorijumu |
