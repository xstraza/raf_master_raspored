# Bezbednosna procena: registar rizika i plan

Procena sistema prema [OWASP Top 10:2025](https://top10.owasp.org/2025/). 

- [Specifikacija](specifikacija.md)
- [Zadaci faze bezbednosti](https://github.com/xstraza/raf_master_raspored/milestone/3)

## 1. Obim i pretpostavke

Rizik se procenjuje prema okruženju u kom će sistem raditi, a ne prema tome kako se danas koristi.

| Pitanje | Odluka |
|---|---|
| Ciljno okruženje | Jedan server u oblaku, dostupan sa interneta, iza HTTPS-a. |
| Današnja upotreba | Samo na računaru autora, kroz Docker Compose. |
| Prijava | Samo fakultetskim Google nalogom. U sistemu nema lozinki. |
| Uloge | Administrator i čitalac. Bez prijave se ne vidi ništa. |
| Obim ove nedelje | Ovaj dokument, zadaci na tabli, automatske provere (#3) i zatvaranje razvojnog okruženja prema mreži (#57). |
| Redosled ostalog | Uz razvoj funkcija. Prijava i uloge (#10) dolaze poslednje. |

Iz poslednjeg reda sledi pravilo: sistem se ne postavlja u okruženje dostupno sa interneta pre nego što su prijava i role mergovane.

## 2. Inventar

### Komponente

| Komponenta | Tehnologija | Stanje |
|---|---|---|
| Veb interfejs | React, TypeScript, Vite | Postoji. Služi ga razvojni server. |
| API | FastAPI, SQLAlchemy, pydantic | Postoji. 24 zahteva nad podacima pod `/api`, uz `/api/health` i `/docs`. |
| Baza | PostgreSQL 17 | Postoji. Migracije kroz Alembic. |
| Uvoz | Komanda `python -m app.importing` | Postoji. Pokreće se na serveru, ne kroz API. |
| Evaluator, generator | Python, bez pristupa mreži | Postoji. Generator prima i vraća obične podatke i nema pristup bazi. |
| Radnik za generisanje | Komanda `python -m app.worker` | Postoji. Poseban proces, čita zahteve iz baze i upisuje novu verziju. Nema mrežni ulaz. |
| Izvoz | | Planirano u specifikaciji (#20). Nije napravljeno. |
| Prijava | Google, OpenID Connect | Planirano (#10). Jedina spoljna usluga. |
| Automatske provere | GitHub Actions | Planirano ove nedelje (#3). |

Skladište fajlova ne postoji. Aplikacija ne prima fajlove kroz interfejs, ne šalje imejlove, ne prima spoljne pozive i ne dohvata adrese koje zada korisnik.

### Uloge

| Uloga | Kako se prepoznaje | Šta sme |
|---|---|---|
| Bez prijave | Nema sesije | Stranica za prijavu i `/api/health`. |
| Čitalac | Bilo koji Google nalog sa domena fakulteta. Nastaje pri prvoj prijavi. | Čita konačni raspored tekućeg semestra, kroz poseban zahtev (#28). |
| Administrator | Imejl koji je uneo postojeći administrator. Prvog pravi komanda na serveru. | Sve što aplikacija radi: matični podaci, raspored, uloge. |
| Operater | Pristup serveru i bazi | Uvoz, migracije, rezervne kopije. Nije uloga u aplikaciji. |

Ovo je ciljno stanje. Danas uloge ne postoje i svako ko dosegne API ima prava administratora.

### Podaci

| Podatak | Vrsta | Gde je |
|---|---|---|
| Ime, prezime, zvanje i imejl nastavnika | Lični | Tabela `teachers`, fajlovi u `data/` |
| Raspored: ko, kada i u kojoj učionici drži čas | Lični (kretanje zaposlenih), posle objave javan na fakultetu | Tabele `placements`, `class_sessions` |
| Radne verzije rasporeda | Interni | Tabela `schedule_versions` |
| Predmeti, programi, učionice, grupe | Interni, bez ličnih podataka | Tabele matičnih podataka |
| Nalozi: imejl, ime, uloga | Lični | Tabela `users` |
| Sesije | Autentikacioni | Planirano (#10) |
| Evidencija izmena | Interni | Tabela `change_logs` |
| Adresa baze, tajna Google klijenta | Tajne | Promenljive okruženja |

Finansijskih podataka nema. Posle odluke o prijavi nema ni lozinki.

### Ulazne tačke

| Ulaz | Ko ga danas doseže | Provera ulaza |
|---|---|---|
| Čitanje: `GET /api/teachers`, `courses`, `rooms`, `study-programs`, `semesters`, `semesters/{id}/allocations`, `schedule`, `student-groups` | Svako | Tipovi parametara, pretraga kroz ORM |
| Izmena matičnih podataka: `POST`, `PATCH`, `DELETE` nad nastavnicima, predmetima, programima, učionicama, grupama | Svako | pydantic šeme: tip, dužina, opseg, obrazac |
| Pomeranje časa: `PATCH /api/placements/{id}` | Svako | Šema, pravila termina, zaključavanje verzije |
| Generisanje: `POST /api/semesters/{id}/generation-runs`, `POST /api/generation-runs/{id}/cancel` | Svako | Šema sa opsezima, najviše 20 pokretanja u redu, vremensko ograničenje do 10 minuta |
| `/api/health` | Svako | Nema ulaza |
| `/docs`, `/redoc`, `/openapi.json` | Svako | Nema ulaza |
| Uvoz iz komandne linije | Operater | Provera celog fajla pre upisa, sve ili ništa |
| PostgreSQL, port 5432 | Svako na istoj mreži, lozinka `raspored` | |
| Zahtev za merge na GitHub-u | Autor. Repozitorijum je javan. | Od #3: automatske provere |

### Zavisnosti

- Bekend: šest direktnih zavisnosti u `backend/pyproject.toml`, bez donje ili gornje granice verzije. Tačne verzije i heševi su u `backend/uv.lock`, a image se gradi sa `uv sync --frozen`.
- Frontend: tri zavisnosti u radu i sedam razvojnih u `frontend/package.json`. Tačne verzije su u `package-lock.json`, a image se gradi sa `npm ci`.
- Docker images: `postgres:17`, `python:3.12-slim`, `node:22-slim`, `ghcr.io/astral-sh/uv:0.5`. Oznake su pokretne, nisu vezane za heš.

## 3. Arhitektura i granice poverenja

Ciljno stanje. Isprekidani okviri su granice poverenja, a brojevi su prelazi preko njih.

```mermaid
flowchart LR
    subgraph internet[Internet: nepouzdano]
        gost([Bez prijave])
        citalac([Čitalac])
        admin([Administrator])
        ui[Veb interfejs<br/>u pregledaču]
        google[[Google<br/>OpenID Connect]]
    end

    subgraph server[Server u oblaku]
        proxy[HTTPS posrednik]
        api[API<br/>FastAPI]
        uvoz[Uvoz<br/>komandna linija]
        subgraph podaci[Podaci]
            db[(PostgreSQL)]
        end
    end

    subgraph razvoj[Razvoj i isporuka]
        autor([Autor])
        gh[GitHub<br/>repozitorijum i provere]
        paketi[[PyPI, npm,<br/>Docker Hub]]
    end

    operater([Operater])

    gost --> ui
    citalac --> ui
    admin --> ui
    ui -- "1" --> proxy --> api
    api -- "2" --> google
    api -- "3" --> db
    operater -- "4" --> uvoz --> db
    autor --> gh
    paketi -- "5" --> gh
    gh -- "6" --> server

    style internet stroke-dasharray: 5 5
    style server stroke-dasharray: 5 5
    style podaci stroke-dasharray: 5 5
    style razvoj stroke-dasharray: 5 5
```

| Prelaz | Šta prelazi granicu | Čime se štiti |
|---|---|---|
| 1 | Svaki zahtev iz pregledača | HTTPS, sesija, provera uloge na serveru, provera ulaza. Interfejs nije zaštita: sve što on sakrije mora da odbije i API. |
| 2 | Token o identitetu | Provera potpisa, izdavaoca i domena na serveru. Uloga se nikad ne čita iz tokena. |
| 3 | Upiti | Parametrizovani upiti kroz ORM. Baza nije dostupna van servera. |
| 4 | Fajl za uvoz | Pristup serveru. Fajl se ceo proverava pre upisa. |
| 5 | Libraries i Images | Zaključane verzije sa heševima, provera poznatih ranjivosti. |
| 6 | Kod koji stiže na server | Zaštićena grana `main`, obavezne provere. |

Danas prelazi 1, 5 i 6 nemaju zaštitu osim provere ulaza, a prelaz 2 ne postoji.

## 4. Metod procene

Uticaj i verovatnoća dobijaju ocenu nizak, srednji ili visok, svaka sa obrazloženjem. Prioritet sledi iz tabele.

| Uticaj \ Verovatnoća | Niska | Srednja | Visoka |
|---|---|---|---|
| **Visok** | Srednji | Visok | Visok |
| **Srednji** | Nizak | Srednji | Visok |
| **Nizak** | Nizak | Nizak | Srednji |

- **Uticaj**: šta je ugroženo. Poverljivost ličnih podataka zaposlenih, integritet rasporeda po kom radi ceo fakultet, dostupnost sistema u nedeljama kada se raspored pravi.
- **Verovatnoća**: koliko je lako iskoristiti. Da li je napadna površina dostupna sa interneta, koja prava traži, koliko je napad složen i šta ga već sprečava.

Ocene važe za ciljno okruženje. Kolona „Danas ublažava” kaže zašto rizik trenutno nije ostvariv ili je manji.

## 5. Registar rizika

| Oznaka | OWASP | Relevantnost | Mesto u aplikaciji | Scenario | Predlog kontrole | Prioritet | Zadatak |
|---|---|---|---|---|---|---|---|
| R1 | A01 | Da | Svi zahtevi pod `/api` | Bilo ko čita imejlove nastavnika, menja ili briše matične podatke i pomera časove, bez prijave. | Prijava i provera uloge na serveru, podrazumevano zabranjeno za ceo API. | Visok | #10 |
| R2 | A01 | Da | Budući prikaz za čitaoce | Čitalac promenom adrese ili identifikatora dobije radnu verziju ili spisak nastavnika sa imejlovima. | Poseban zahtev samo za čitanje, sa najmanjim skupom polja. Ostalo traži administratora. | Srednji | #28 |
| R3 | A02 | Da | `docker-compose.yml` | Portovi 5432, 8000 i 5173 objavljeni su na svim interfejsima. Na zajedničkoj mreži drugi uređaj doseže otvoren API i bazu sa lozinkom `raspored`. | Vezati portove za `127.0.0.1`. | Visok | #57 |
| R4 | A02 | Da | `docker-compose.yml`, `backend/Dockerfile`, `backend/app/config.py` | Razvojno podešavanje dospe u produkciju: `--reload`, razvojni server frontenda, podrazumevana lozinka baze upisana u kod, otvoren `/docs`. | Poseban produkcioni profil. Tajne samo iz okruženja, bez podrazumevanih vrednosti. | Visok | #58 |
| R5 | A03 | Da | `backend/uv.lock`, `frontend/package-lock.json` | Biblioteka sa poznatom ranjivošću ostane u upotrebi jer je niko ne proverava. | `pip-audit` i `npm audit` na svakom zahtevu za merge, Dependabot za bezbednosne ispravke, SBOM. | Srednji | #3 |
| R6 | A03, A08 | Da | Grana `main`, GitHub Actions | Izmena stigne u `main` bez ijedne provere. Grana nije zaštićena. | Zaštita grane, obavezne provere, token samo za čitanje, akcije vezane za heš. | Srednji | #3 |
| R7 | A03 | Da | `Dockerfile` fajlovi, `docker-compose.yml` | Pokretna oznaka slike povuče izmenjenu ili ranjivu sliku. | Vezati slike za tačnu verziju i heš u produkcionom profilu. | Nizak | #58 |
| R8 | A04 | Delimično | Saobraćaj između pregledača i servera | Sesijski kolačić i lični podaci idu preko HTTP-a i mogu da se pročitaju na mreži. | Samo HTTPS, HSTS, kolačić sa `Secure`. | Srednji | #58, #10 |
| R9 | A04 | Delimično | Rezervne kopije baze, fajlovi u `data/` | Kopija baze ili fajl sa stvarnim podacima dospe u pogrešne ruke. | Šifrovane kopije sa ograničenim pristupom. `data/` ostaje van repozitorijuma. | Srednji | #58 |
| R10 | A04, A02 | Da | Istorija repozitorijuma | Tajna je nekad upisana u javni repozitorijum i ostala u istoriji. | `gitleaks` nad celom istorijom na svakom zahtevu za merge. | Srednji | #3 |
| R11 | A05 | Da, kontrola postoji | Pretraga u `GET /api/teachers`, `courses`; svi unosi teksta | SQL ili skripta u pretrazi ili nazivu promeni upit ili se izvrši u pregledaču. | Već postoji: ORM, `escape_like`, pydantic šeme, React. Dodati testove kao dokaz. | Nizak | #60 |
| R12 | A06 | Da | Prijava i prikaz za čitaoce | Automatizovani zahtevi iscrpe server ili bazu. Ograničenja učestalosti nema. | Ograničenje broja zahteva na zahtevima dostupnim širokom krugu. | Srednji | #59 |
| R13 | A06 | Da | Pravljenje naloga i uloga | Prvi nalog koji se prijavi postane administrator, ili uloga stigne iz pregledača ili od Google-a. | Odluke u dizajnu: prvog administratora pravi komanda, uloge su samo u našoj bazi, nema zaobilaženja prijave. | Visok | #10 |
| R14 | A07 | Da | Ceo sistem | Autentikacija ne postoji, pa identitet korisnika nije poznat. | Google OpenID Connect preko proverene biblioteke, provera domena, sesija na serveru, novi identifikator pri prijavi, odjava briše sesiju. | Visok | #10 |
| R15 | A08 | Delimično | Uvoz iz komandne linije | Izmenjen fajl za uvoz zameni ceo sadržaj baze. | Već postoji: uvoz traži pristup serveru i proverava ceo fajl pre upisa. Kada uvoz dođe u interfejs (#13), traži administratora i potvrdu. | Nizak | #13 |
| R16 | A09 | Da | `PATCH /api/placements/{id}`, svi ostali zahtevi | Izmena se ne može pripisati osobi. Ručna pomeranja se beleže bez korisnika, a izmene matičnih podataka nikako. Prijave i odbijeni pristupi se ne beleže. | Evidencija izmena sa korisnikom, plus bezbednosni događaji, bez tajni u zapisima. | Srednji | #21 |
| R17 | A10 | Delimično | Svi zahtevi koji primaju telo | Prevelik zahtev zauzme memoriju servera. Veličina nije ograničena. | Ograničenje veličine zahteva na posredniku i u aplikaciji. | Srednji | #59 |
| R18 | A10 | Delimično | Unos sa jedinstvenim poljem, na primer `POST /api/teachers` | Dva istovremena zahteva prođu proveru jedinstvenosti, pa baza odbije drugi i korisnik dobije 500. | Središnja obrada grešaka: sukob u bazi postaje 409, ostalo opšta poruka. | Nizak | #59 |
| R19 | A06 | Da | `POST /api/semesters/{id}/generation-runs` | Mnogo zahteva za generisanje zauzme radnika i procesor na duže vreme, pa generisanje nije dostupno onome kome treba. | Jedno pokretanje u jednom trenutku, najviše 20 u redu, vremensko ograničenje do 10 minuta, prekid. | Nizak | #17 |

### Obrazloženje ocena

| Oznaka | Uticaj | Verovatnoća | Danas ublažava |
|---|---|---|---|
| R1 | Visok: lični podaci su čitljivi, a raspored celog fakulteta može da se izmeni ili obriše. | Visoka: dovoljan je jedan HTTP zahtev, bez ikakvih prava. | Sistem radi samo na računaru autora. Vidi R3. |
| R2 | Srednji: otkrivaju se imejlovi i radne verzije, ali ništa ne može da se izmeni. | Srednja: napadaču treba nalog sa domena, kakav ima svaki student. | Prikaz za čitaoce ne postoji. |
| R3 | Visok: isto što i R1, plus neposredan pristup bazi. | Srednja: napadač mora da bude na istoj mreži, ali posle toga ništa ne traži. | Ništa. Rešava se ove nedelje. |
| R4 | Visok: ponovno učitavanje koda i poznata lozinka baze vode do preuzimanja servera. | Srednja: desi se samo ako se razvojni fajl upotrebi za postavljanje, a drugog fajla sada nema. | Produkcija ne postoji. |
| R5 | Srednji do visok, zavisi od ranjivosti. Računa se srednji jer je broj zavisnosti mali. | Srednja: ranjivosti u raširenim bibliotekama objavljuju se redovno. | Verzije su zaključane, sa heševima. |
| R6 | Visok: neproveren kod dolazi na server. | Niska: u repozitorijum piše samo autor. | Jedan saradnik. |
| R7 | Srednji: izmenjena slika radi sa pravima aplikacije. | Niska: slike su zvanične. | |
| R8 | Visok: preuzeta sesija administratora. | Niska do srednja: traži napadača na putu saobraćaja. | Saobraćaj ne napušta računar. |
| R9 | Srednji: lični podaci zaposlenih, bez lozinki i finansijskih podataka. | Srednja: kopije se lako zaborave na nezaštićenom mestu. | `data/` je u `.gitignore`. Kopije se ne prave. |
| R10 | Srednji: zavisi od tajne. Do sada u sistemu postoji samo razvojna lozinka baze. | Srednja: repozitorijum je javan. | Stvarnih tajni još nema. Istorija još nije pretražena alatom. |
| R11 | Visok kada bi bio moguć. | Niska: nijedan upit se ne sastavlja od unosa, a React ne tumači tekst kao HTML. | Kontrole postoje. Nedostaje dokaz testom. |
| R12 | Srednji: sistem je nedostupan, podaci nisu ugroženi. | Srednja: zahtev je dostupan svakom nalogu sa domena. | Sistem nije na mreži. |
| R13 | Visok: potpuno preuzimanje sistema. | Srednja bez kontrole: trka za prvi nalog je poznat propust. | Nalozi ne postoje. |
| R14 | Visok: bez identiteta nema ni kontrole pristupa ni evidencije. | Visoka. | Kao R1. |
| R15 | Visok: gubitak svih podataka semestra. | Niska: traži pristup serveru. | Provera fajla, upis u jednoj transakciji. |
| R16 | Srednji: incident se ne može istražiti ni izmena poništiti sa sigurnošću. | Srednja: čim više ljudi radi u sistemu. | Jedan korisnik. |
| R17 | Srednji: nedostupnost. | Srednja posle prijave: zahtev sa telom sme da pošalje samo administrator. | Sistem nije na mreži. |
| R18 | Nizak: odgovor je opšta poruka bez detalja, a transakcija se poništava. | Niska: traži dva istovremena unosa istog podatka. | FastAPI ne ispisuje detalje greške korisniku. |
| R19 | Nizak: generisanje kasni, a ostatak sistema radi, jer je radnik poseban proces. | Srednja posle prijave: zahtev sme da pošalje samo administrator. | Sistem nije na mreži. |

### Relevantnost po kategoriji

| OWASP | Relevantna | Obrazloženje |
|---|---|---|
| A01 Broken Access Control | Da | Kontrola pristupa ne postoji (R1). Vlasništvo nad zapisom nije primenljivo: podaci pripadaju fakultetu, a ne pojedinačnom korisniku, pa se pristup deli po ulozi. Zaštita od SSRF nije primenljiva jer aplikacija ne dohvata adrese koje zada korisnik. |
| A02 Security Misconfiguration | Da | Postoji samo razvojno podešavanje (R3, R4). Podrazumevanih naloga u aplikaciji nema. Fajl `.env` je u `.gitignore`. |
| A03 Software Supply Chain Failures | Da | Verzije su zaključane, ali ih niko ne proverava, a grana i tok isporuke nisu zaštićeni (R5, R6, R7). |
| A04 Cryptographic Failures | Delimično | Relevantni su prenos (R8), kopije (R9) i tajne (R10). Čuvanje lozinki nije relevantno jer lozinki nema. Sopstvene kriptografije nema. |
| A05 Injection | Da | Aplikacija ima bazu i prikazuje korisnički unos, pa kategorija važi. Ranjivost nije nađena (R11). Jedini upit sastavljen kao tekst, `TRUNCATE` u `loader.py`, uzima imena tabela iz modela, a ne iz ulaza. Komande operativnog sistema se ne pozivaju. |
| A06 Insecure Design | Da | Učestalost je ograničena na prikazu rasporeda, a na prijavi još nije jer prijave nema (R12). Dizajn uloga tek nastaje (R13). Cena, plaćanje i koraci koji mogu da se preskoče ne postoje. Pravila smeštaja (zauzet termin, radni dan) već se proveravaju na serveru. |
| A07 Authentication Failures | Da | Autentikacije nema (R14). Posle odluke o prijavi nisu relevantni pogađanje lozinke, slabe lozinke i token za obnovu lozinke, jer ih proverava Google. |
| A08 Software or Data Integrity Failures | Delimično | Nema spoljnih poziva ka aplikaciji, automatskog ažuriranja ni deserijalizacije objekata: ulaz je JSON proveren šemom. Ostaju fajl za uvoz (R15) i tok isporuke (R6). |
| A09 Security Logging & Alerting Failures | Da | Beleže se sve izmene podataka i rasporeda, ali bez korisnika dok nema prijave. Prijave i odbijeni pristupi se ne beleže (R16). Upozorenja nisu planirana: vidi odeljak 8. |
| A10 Mishandling of Exceptional Conditions | Delimično | Greške ne otkrivaju detalje, uvoz je sve ili ništa, a pomeranje zaključava verziju. Veličina zahteva je ograničena u aplikaciji, a na posredniku tek u produkcionom profilu (R17). Sukob u bazi vraća 409 (R18). Spoljni poziv bez vremenskog ograničenja nastaje tek sa prijavom i rešava se u #10. |

## 6. Plan

Svaki korak je zadatak na tabli sa svojom granom i zahtevom za merge. Uz svaki korak ovaj dokument dobija opis kontrole, izmenjene fajlove i ishod testova.

| Redosled | Korak | Rizici | Zadatak | Kada | Testovi |
|---|---|---|---|---|---|
| 1 | Ovaj dokument i usklađena specifikacija | | #56 | Ove nedelje | Nema, korak je dokument. |
| 2 | Portovi vezani za `127.0.0.1` | R3 | #57 | Ove nedelje | Ručna provera, zapisana u [odeljku 7](#7-sprovedene-kontrole). |
| 3 | Automatske provere i zaštita grane | R5, R6, R10 | #3 | Ove nedelje | [`provere.yml`](../.github/workflows/provere.yml), dokaz u [odeljku 7](#7-sprovedene-kontrole). |
| 4 | Testovi otpornosti na ubacivanje | R11 | #60 | Bilo kada, ne zavisi ni od čega | [`test_injection.py`](../backend/tests/test_injection.py), [`escaping.test.tsx`](../frontend/src/escaping.test.tsx), dokaz u [odeljku 7](#7-sprovedene-kontrole). |
| 5 | Evidencija izmena i bezbednosni događaji | R16 | #21 | Uz funkcije koje menjaju podatke. Korisnik u zapisu posle #10. | [`test_change_log.py`](../backend/tests/test_change_log.py), [`changeLog.test.ts`](../frontend/src/changeLog.test.ts), dokaz u [odeljku 7](#7-sprovedene-kontrole). Prijava, odbijen pristup i promena uloge još nemaju test: nastaju sa #10. |
| 6 | Obrada grešaka i ograničenje zahteva | R12, R17, R18 | #59 | Pre postavljanja u oblak | [`test_error_handling.py`](../backend/tests/test_error_handling.py), dokaz u [odeljku 7](#7-sprovedene-kontrole). Ograničenje na prijavi još nema test: nastaje sa #10. |
| 7 | Produkcioni profil | R4, R7, R8, R9 | #58 | Kad bude izabrano okruženje u oblaku | Još nema. |
| 8 | Prijava Google nalogom i uloge | R1, R13, R14, R8 | #10 | Poslednje. Uslov za postavljanje u oblak. | Još nema. |
| 9 | Prikaz konačnog rasporeda za čitaoce | R2 | #28 | Posle #10 | Još nema. |

### Šta svaki korak dokazuje testom

| Korak | Test ili dokaz |
|---|---|
| #57 | Portovi u `docker compose ps` stoje uz `127.0.0.1`. Zahtev sa drugog uređaja na mreži ne prolazi. |
| #3 | Zahtev za merge sa namerno ranjivom verzijom biblioteke pada na proveri. Izveštaji provera i SBOM su sačuvani kao artefakti. Merge bez prolaza nije moguće. |
| #60 | SQL znakovi i `%`, `_` u pretrazi ne menjaju ishod. Skripta u imenu nastavnika prikazuje se kao tekst. Neispravan unos vraća 422 bez SQL greške. Vrednost koju baza ne može da primi (NUL u tekstu, broj van opsega) vraća 422 bez poruke baze. |
| #21 | Posle izmene postoji zapis sa korisnikom. Neuspela prijava i odbijen pristup su zabeleženi. Zapisi ne sadrže tokene. |
| #59 | Nedostupna baza, neispravan i prevelik zahtev vraćaju kontrolisan odgovor. Ponovljeni zahtevi preko granice dobijaju 429. |
| #58 | Zaglavlja odgovora, isključen `/docs`, pokretanje bez tajni ne uspeva, baza nije dostupna spolja. |
| #10 | Bez sesije 401. Čitalac na administratorskom zahtevu 403. Nalog van domena odbijen. Sesija ne važi posle odjave. Identifikator sesije se menja pri prijavi. |
| #28 | Odgovor za čitaoca ne sadrži imejlove ni radne verzije. Svaki drugi zahtev vraća 403. |

## 7. Sprovedene kontrole

| Rizik | Kontrola | Izmenjeno | Dokaz |
|---|---|---|---|
| R3 | Portovi baze, API-ja i interfejsa vezani su za `127.0.0.1`. | `docker-compose.yml` | `docker compose ps` prikazuje `127.0.0.1:5432`, `127.0.0.1:8000` i `127.0.0.1:5173`. Na `localhost` API vraća 200. Na adresi računara u lokalnoj mreži API ne odgovara, a port baze je zatvoren. Provereno 17. 12. 2026. (#57) |
| R5 | Na svakom zahtevu za merge `pip-audit` proverava zaključane zavisnosti bekenda, a `npm audit` zavisnosti frontenda. SBOM (CycloneDX) za oba dela čuva se kao artefakt. Dependabot otvara zahteve samo za bezbednosne ispravke. | `.github/workflows/provere.yml`, `.github/dependabot.yml` | Obe provere prolaze bez nalaza. `pip-audit` nad namerno starom verzijom (`jinja2==2.11.2`) prijavljuje ranjivosti i završava greškom. Provereno 17. 12. 2026. (#3) |
| R6 | Merge u `main` ide samo kroz zahtev za merge na kom je svih pet provera prošlo, a pravilo važi i za administratora. Prisilno slanje i brisanje grane su zabranjeni. Token toka rada ima samo pravo čitanja, a akcije i slika alata vezane su za heš. | Podešavanje grane na GitHub-u, `.github/workflows/provere.yml` | Podešavanje se vidi kroz `gh api repos/xstraza/raf_master_raspored/branches/main/protection`. Pet provera je obavezno od 17. 12. 2026. (#3) |
| R10 | `gitleaks` pretražuje celu istoriju svih grana na svakom zahtevu za merge. | `.github/workflows/provere.yml` | 30 pregledanih izmena, bez nalaza. Provereno 17. 12. 2026. (#3) |
| R11 | Upiti idu kroz ORM sa parametrima, `escape_like` čuva znakove pretrage, pydantic šeme odbijaju neispravan unos, a React prikazuje tekst iz baze kao tekst. Testovi su našli jedan propust: NUL u tekstu i broj van opsega stizali su do baze i vraćali 500. Sada takva greška baze vraća 422 sa opštom porukom, a poruka baze ostaje u zapisu servera. | `backend/app/api/errors.py`, `backend/app/main.py`, `backend/tests/test_injection.py`, `frontend/src/escaping.test.tsx` | 67 testova bekenda i 7 testova frontenda prolazi. SQL u pretrazi nastavnika i predmeta ne nalazi ništa i ne menja podatke. `%`, `_` i `\` nalaze samo nazive koji ih sadrže. HTML i skripta u nazivima čuvaju se i vraćaju neizmenjeni, a u prikazu ostaju tekst. Neispravan unos vraća 422 bez traga interne greške. Bez `escape_like` 13 testova pada. Provereno 24. 12. 2026. (#60) |
| R16, delimično | Svaka izmena podataka i rasporeda upisuje zapis u istoj transakciji: matični podaci, tipska nedelja, izmene po datumima, dostupnost i uvoz. Zapis nosi naziv izmenjenog podatka i semestar, pa ostaje čitljiv i posle brisanja podatka. Uvoz više ne briše evidenciju. Imejl nastavnika se ne upisuje, a vrednost pod ključem koji liči na lozinku, token ili kolačić zamenjuje se oznakom. Evidencija se pregleda na stranici „Evidencija izmena” i samo se čita. Korisnik se upisuje iz sesije čim prijava postoji. Otvoreno do #10: korisnik u zapisu, prijave, odbijen pristup i promena uloge. | `backend/app/audit.py`, `backend/app/api/change_logs.py`, `backend/app/api/*.py`, `backend/app/importing/`, migracija `0010`, `frontend/src/pages/ChangeLogPage.tsx`, `frontend/src/changeLog.ts` | 32 testa bekenda i 11 testova frontenda prolazi. Odbijena izmena i izmena koja ništa ne menja ne ostavljaju zapis. Zapis nosi korisnika kad ga sesija ima. Tajne ne stižu u zapis. Raniji zapisi ostaju posle uvoza. Evidencija nema zahtev za izmenu ni brisanje. Stranica pregledana u pregledaču. Provereno 24. 12. 2026. (#21) |
| R12, delimično | Broj zahteva jednog klijenta za prikaz rasporeda je ograničen: 120 u minutu, preko toga 429 sa `Retry-After`. Ograničenje je zavisnost koja se dodaje na bilo koji zahtev, pa ga prijava (#10) i prikaz za čitaoce (#28) samo uključuju. Brojač je u memoriji jednog procesa, a klijent je adresa sa koje zahtev stiže. Otvoreno: ograničenje na prijavi (#10) i prava adresa klijenta iza posrednika (#58). | `backend/app/limits.py`, `backend/app/api/semesters.py`, `backend/app/config.py` | Četvrti zahtev preko granice od tri dobija 429, a ostali zahtevi prolaze. Granica se broji po klijentu i po nameni i skida se kad prozor istekne. Na pokrenutom serveru 120 zahteva prolazi, a sledećih 5 dobija 429. Provereno 24. 12. 2026. (#59) |
| R17, delimično | Telo zahteva veće od 1 MiB odbija se sa 413. Najavljena veličina se proverava pre čitanja, a telo bez najave se broji dok stiže i prekida na granici. Otvoreno: ista granica na posredniku (#58). | `backend/app/limits.py`, `backend/app/main.py`, `backend/app/config.py` | Zahtev od 2 MB dobija 413 i ništa ne upisuje, a zahtev tačno na granici prolazi. Telo bez najave se prekida posle prvog dela preko granice. Na pokrenutom serveru 413 vraćaju i najavljeno i telo poslato u delovima. Provereno 24. 12. 2026. (#59) |
| R18 | Greške se obrađuju na jednom mestu. Sukob jedinstvenosti koji prođe proveru vraća 409, nedostupna baza 503 sa `Retry-After`, a svaka druga neočekivana greška 500 sa opštom porukom. Detalji idu u zapis servera, ne u odgovor. | `backend/app/api/errors.py`, `backend/app/main.py` | Dupli unos nastavnika i učionice sa isključenom proverom vraća 409 i ne upisuje ništa. Nedostupna baza vraća 503 na pet različitih zahteva. Neočekivana greška vraća 500 bez svoje poruke, a poruka je u zapisu servera. Neispravan zahtev vraća 422. Provereno 24. 12. 2026. (#59) |
| R19 | Radnik izvršava jedno pokretanje u jednom trenutku, a drugi radnik se ne pokreće dok prvi drži bravu u bazi. U redu čeka najviše 20 pokretanja, a sledeći zahtev dobija 409. Vremensko ograničenje je od 10 sekundi do 10 minuta. Pokretanje može da se prekine, a prekinuto ne ostavlja verziju. Greška u generatoru vraća opštu poruku, a detalji idu u zapis servera. | `backend/app/api/generation.py`, `backend/app/worker.py`, `backend/app/config.py`, `docker-compose.yml` | Zahtev preko granice reda dobija 409, a vreme van opsega 422. Greška generatora ne stiže u odgovor. Na pokrenutom radniku: drugi radnik se gasi sa porukom, prekid zaustavlja generator u roku od sekunde, a posle nasilnog gašenja radnika pokretanje je pri sledećem startu označeno kao neuspelo. Provereno 30. 12. 2026. (#17) |

### Izuzeci u proveri zavisnosti

Ranjivost koja ne može odmah da se ispravi dodaje se toku rada kao izuzetak i upisuje ovde, sa razlogom i datumom. Izuzetaka trenutno nema.

| Ranjivost | Biblioteka | Razlog | Datum | Ponovo proveriti |
|---|---|---|---|---|

## 8. Preostali rizici i prihvaćena ograničenja

| Ograničenje | Zašto se prihvata | Šta ga nadoknađuje |
|---|---|---|
| R1 i R14 ostaju otvoreni do kraja projekta. | Do tada sistem koristi samo autor, na svom računaru. | Pravilo iz odeljka 1 i korak #57. |
| Zahtev za spajanje ne traži pregled druge osobe. | Projekat ima jednog saradnika, a GitHub ne dozvoljava odobravanje sopstvenog zahteva. | Obavezne automatske provere, koje važe i za administratora. |
| Članstvo u Google grupi se ne proverava, samo domen naloga. | Provera grupe traži administratorski pristup Google Workspace-u. | Čitalac vidi samo konačni raspored, koji fakultet ionako objavljuje. Administratore unosi postojeći administrator. |
| Prijava zavisi od dostupnosti Google-a. | Nalog sa lozinkom kao rezerva bio bi nova napadna površina. | Operater i dalje ima pristup serveru i bazi. |
| Upozorenja na sumnjive događaje neće postojati. | Sistem koristi nekoliko ljudi, nekoliko nedelja godišnje. | Bezbednosni događaji se beleže (#21) i mogu da se pregledaju. |
| Višefaktorska autentikacija se ne uvodi u aplikaciji. | Sprovodi je Google na nalogu fakulteta. | |
| Podaci u bazi nisu šifrovani po kolonama. | Nema lozinki ni finansijskih podataka. | Šifrovan disk i kopije u produkcionom profilu (#58). |

## 9. Izvori

- [OWASP Top 10:2025](https://top10.owasp.org/2025/)
- [OWASP Cheat Sheet Series](https://cheatsheetseries.owasp.org/)
- [OWASP ASVS](https://asvs.owasp.org/)
- [OWASP Web Security Testing Guide](https://owasp.org/www-project-web-security-testing-guide/)
