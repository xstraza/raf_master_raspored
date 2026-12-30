# raf_master_raspored

Sistem za automatsko kreiranje rasporeda nastave na fakultetu. Master rad, Računarski fakultet.

- [Specifikacija](docs/specifikacija.md)
- [Bezbednosna procena](docs/bezbednost.md)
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

Sve tri adrese su dostupne samo sa ovog računara. Migracije baze se primenjuju pri pokretanju bekenda. Izmene koda u `backend/` i `frontend/` učitavaju se bez ponovnog pokretanja.

Uz njih se pokreće i radnik za generisanje rasporeda (`worker`), koji nema adresu. On izmene koda ne učitava sam, da ne bi prekinuo generisanje koje traje:

```bash
docker compose restart worker
```

## Podaci

Fajlovi sa stvarnim podacima sadrže lične podatke zaposlenih i ne čuvaju se u repozitorijumu. Direktorijum `data/` je u `.gitignore`. Za rad sa stvarnim podacima u njega treba staviti:

- `trenutni_raspored.csv`: raspored koji je trenutno u upotrebi
- `raspodela.json`: raspodela nastave iz softvera za raspodelu
- `raspored.json`: ulaz za uvoz, nastaje od prethodna dva fajla
- `aliasi.json`: po želji, naziv predmeta u CSV fajlu → id predmeta u raspodeli, za predmete koji se ne upare sami

Bekend kontejner vidi ovaj direktorijum kao `/data`.

### Priprema fajla sa rasporedom

CSV nosi učionice, grupe i termine, a raspodela identifikatore i podatke o predmetima. Komanda ih spaja u `raspored.json` i ispisuje nastavnike i predmete koje nije uparila po nazivu. Oni ostaju bez identifikatora. Ovo je privremeno, dok fakultet ne dostavi potpune podatke.

```bash
cd backend
uv run python -m app.importing.convert ../data/trenutni_raspored.csv ../data/raspodela.json ../data/raspored.json --aliases ../data/aliasi.json
```

### Uvoz

Uvoz briše postojeće podatke (osim korisničkih naloga i evidencije izmena) i učitava fajl. Iz fajla sa rasporedom nastaju i učionice, grupe, časovi sa terminima i konačna verzija rasporeda zimskog semestra, koja se vidi na stranici Raspored. Uvoz iz rasporeda izvodi i kapacitet učionice, meren u grupama, i tip učionice koji čas traži.

```bash
docker compose exec backend python -m app.importing /data/raspored.json --academic-year 2026/27
```

Komanda čita i samu raspodelu (`raspodela.json`). Tada predmete neparnih semestara studija stavlja u zimski, a parnih u letnji semestar, bez učionica, grupa i termina.

Bez stvarnog fajla može da se uveze mali izmišljen primer iste strukture:

```bash
docker compose exec backend python -m app.importing tests/data/raspodela_primer.json --academic-year 2026/27
```

Komanda ispisuje šta je uvezla i upozorenja o nedoslednostima u fajlu. Ako fajl ima greške, ispisuje ih i ništa ne menja.

Dok je neki semestar pokrenut, komanda odbija uvoz i ništa ne menja, jer bi obrisala događaje i izmene termina tog semestra. Sa `--force` se uvoz ipak izvršava.

## Razvoj bez Dockera

Bekend koristi [uv](https://docs.astral.sh/uv/) i Python 3.12:

```bash
cd backend
uv sync
uv run pytest
uv run uvicorn app.main:app --reload
```

Radnik za generisanje je poseban proces, u drugom terminalu:

```bash
uv run python -m app.worker
```

Frontend traži Node 22 (vidi `frontend/.nvmrc`):

```bash
cd frontend
npm ci
npm test
npm run dev
```

## Struktura

| Putanja | Sadržaj |
|---|---|
| `backend/` | API: FastAPI, SQLAlchemy, Alembic migracije, pytest testovi |
| `frontend/` | Veb interfejs: React, TypeScript, Vite, Vitest testovi |
| `docs/` | Specifikacija i bezbednosna procena |
| `data/` | Lokalni fajlovi sa podacima, nisu u repozitorijumu |
