# Specifikacija: Sistem za automatsko kreiranje rasporeda nastave

Status: inicijalna verzija, dopunjava se tokom razvoja.

Ovaj dokument je formalni opis projekta. Opisuje šta sistem radi, od kojih delova se sastoji, kako izgleda model podataka i šta se očekuje od generatora rasporeda. Odluke koje još nisu donete nalaze se u odeljku [Otvorena pitanja](#9-otvorena-pitanja).

## 1. Cilj i obim

Sistem je veb aplikacija kojom zaposleni na fakultetu prave nedeljni raspored nastave za jedan semestar. Svakom času se dodeljuje termin i učionica tako da nijedno tvrdo ograničenje nije prekršeno, a meka ograničenja su ispunjena koliko je moguće. Korisnik raspored može ručno da doradi i da ga izveze.

Šta sistem ne pokriva:

- Raspored je jedna tipska nedelja koja se ponavlja ceo semestar. Nema kalendara po datumima.
- Nema nastave svake druge nedelje.
- Kolokvijumske nedelje i praznici su van sistema. U kolokvijumskoj nedelji nema nastave, a propušten dan se nadoknađuje subotom po rasporedu tog dana.
- Raspored ispita nije deo sistema.

## 2. Rečnik

Isti pojam se svuda zove isto: u ovom dokumentu, na dijagramima, u zadacima na tabli i u kodu. Dokumentacija i interfejs su na srpskom, kod je na engleskom.

| Pojam | U kodu | Značenje |
|---|---|---|
| Korisnik | `User` | Osoba sa nalogom. Administrator pravi raspored, čitalac vidi konačni raspored. |
| Nastavnik | `Teacher` | Nastavnik ili saradnik koji drži nastavu. Podatak u sistemu, nema nalog. |
| Studijski program | `StudyProgram` | Na primer RN, RI, SI, S, MD. |
| Predmet | `Course` | Predmet sa nedeljnim fondom predavanja i vežbi. |
| Učionica | `Room` | Prostorija sa kapacitetom, tipom i opremom. |
| Semestar | `Semester` | Školska godina i zimski ili letnji deo, na primer „2026/27 zimski”. |
| Grupa studenata | `StudentGroup` | Grupa koja zajedno sluša nastavu, na primer 312. Ponovci na predmetu su takođe grupa. |
| Raspodela | `Allocation` | Odluka fakulteta: nastavnik drži određeni tip nastave iz predmeta u zadatom broju termina. |
| Tip nastave | `ClassType` | Predavanja ili vežbe. |
| Čas | `ClassSession` | Jedan nedeljni čas. Jedinica koju generator raspoređuje. |
| Slot | `slot` | Jedan školski čas u mreži termina: počinje u XX:15 i traje do punog sata. |
| Ograničenje | `Constraint` | Pravilo koje raspored treba da poštuje, tvrdo ili meko. |
| Verzija rasporeda | `ScheduleVersion` | Jedan kompletan predlog rasporeda za semestar. |
| Smeštaj | `Placement` | Dodela časa u verziji rasporeda: dan, početni slot i učionica. |
| Pokretanje generisanja | `GenerationRun` | Jedan zahtev generatoru i njegov ishod. |
| Evaluator | `evaluator` | Deo sistema koji za dati raspored računa prekršena ograničenja i ocenu. |
| Generator | `generator` | Deo sistema koji časovima dodeljuje termine i učionice. |

## 3. Korisnici

- Postoje dve uloge. Administratori prave raspored i svi imaju ista prava. Više ih je da posao ne bi zavisio od jedne osobe. Čitaoci vide samo konačni raspored tekućeg semestra.
- Prijava je fakultetskim Google nalogom. U sistemu nema lozinki. Sesija je u kolačiću koji skripte na stranici ne mogu da pročitaju.
- Nema registracije. Prvog administratora pravi komanda pri instalaciji, a ostale unosi postojeći administrator po imejlu. Svaki drugi nalog sa domena fakulteta pri prvoj prijavi postaje čitalac.
- Bez prijave se ne vidi ništa. Nastavnici i studenti se prijavljuju kao čitaoci ili raspored dobijaju kao izvezen fajl.
- Prijava i uloge se uvode poslednje. Do tada sistem radi samo na lokalnom računaru. Obrazloženje i redosled su u [bezbednosnoj proceni](bezbednost.md).
- Sistem beleži ko je i kada napravio izmenu, najmanje za verzije rasporeda, ručna pomeranja i uvoze.

## 4. Funkcionalni zahtevi

Oznaka „prvi korak” stoji uz ono što ulazi u prvu isporuku.

### 4.1 Uvoz podataka

- Sistem učitava fajl sa raspodelom nastave u fiksnoj JSON strukturi. *Prvi korak, iz komandne linije.*
- Stvarni fajlovi sadrže lične podatke zaposlenih i ne čuvaju se u repozitorijumu. Stoje lokalno u `data/`, koji Git zanemaruje. Testovi koriste mali izmišljen primer iste strukture.
- Iz fajla nastaju nastavnici, studijski programi, predmeti i raspodela, a iz raspodele časovi. *Prvi korak.*
- Fajl sadrži predmete svih osam semestara. Uvoz pravi zimski semestar (neparni semestri studija) i letnji semestar (parni) jedne školske godine. *Prvi korak.*
- Nedoslednosti u fajlu prijavljuju se kao upozorenja i ne prekidaju uvoz. Primer: broj dodeljenih termina vežbi razlikuje se od broja navedenog na predmetu. *Prvi korak.*
- Svaki novi uvoz briše postojeće podatke i puni bazu iznova. Ponašanje pri ponovnom uvozu u bazu koja se koristi je otvoreno pitanje.
- Vrednost „ponovci” u polju studijskog programa nije studijski program. Ponovci su studenti koji predmet nisu položili i slušaju ga ponovo naredne godine. Uvoz za takav predmet ne pravi studijski program, a ponovci se u sistemu vode kao grupa studenata.
- Imena nastavnika su u fajlu velikim slovima. Uvoz ih upisuje sa velikim početnim slovom.
- Fajl sa greškama se ne uvozi i postojeći podaci ostaju netaknuti. Greške su: nepoznat tip nastave ili zvanje, različiti podaci za istog nastavnika ili predmet, raspodela bez termina, čas koji ne bi trajao 1 do 4 slota.
- Identifikatori iz izvornog sistema čuvaju se kao `external_id`, jer više različitih predmeta ima isti naziv.
- Uvoz se sastoji od čitača formata i zajedničkog dela za proveru i upis. Novi format znači novi čitač.
- Kasnije: uvoz kroz interfejs, i opšti CSV uvoz u kom korisnik bira koja kolona odgovara kom podatku.

### 4.2 Matični podaci

- Pregled nastavnika, predmeta, studijskih programa, učionica i grupa studenata. *Prvi korak: nastavnici i predmeti, samo čitanje.*
- Unos, izmena i brisanje svih ovih podataka kroz interfejs, jer se stvari menjaju i u toku semestra.

### 4.3 Raspodela i časovi

- Pregled raspodele i časova po semestru. *Prvi korak, samo čitanje.*
- Izmena pojedinačnog časa: nastavnik, grupe koje ga slušaju, trajanje, potreban tip učionice ili oprema.

### 4.4 Ograničenja

- Sistem ima katalog tipova ograničenja. Svaki tip je definisan u kodu i ima svoju funkciju kazne.
- Korisnik unosi, menja i briše primerke ograničenja: bira tip, popunjava parametre, zadaje težinu i označava da li je ograničenje tvrdo ili meko.
- Ograničenja važe za jedan semestar.
- Nov tip ograničenja dodaje se u kodu, bez izmene šeme baze.

Početni katalog:

| Tip | Podrazumevano |
|---|---|
| Nastavnik ne drži dva časa u istom slotu | tvrdo |
| Grupa studenata nema dva časa u istom slotu | tvrdo |
| U učionici je najviše jedan čas u slotu | tvrdo |
| Kapacitet učionice nije manji od broja studenata | tvrdo |
| Učionica je traženog tipa i ima traženu opremu | tvrdo |
| Nastavnik nije dostupan u zadatim slotovima | tvrdo ili meko |
| Što manje pauza između časova za grupu ili nastavnika | meko |
| Željeni termini nastavnika | meko |
| Ravnomerno opterećenje po danima | meko |
| Predavanje iz predmeta pre vežbi u toku nedelje | meko |

### 4.5 Generisanje rasporeda

- Korisnik pokreće generisanje za semestar. Generisanje radi u pozadini, a korisnik vidi stanje: na čekanju, u toku, završeno, neuspelo.
- Generisanje ima vremensko ograničenje i može da se prekine.
- Ishod je uvek nova verzija rasporeda. Postojeće verzije se ne menjaju.
- Zaključani smeštaji ostaju na svom mestu, a generator raspoređuje ostale časove oko njih.

### 4.6 Verzije rasporeda i ručna dorada

- Semestar može da ima više verzija rasporeda. Jedna može da bude označena kao konačna.
- Raspored se pregleda po grupi, nastavniku i učionici.
- Zbirni prikaz (prikaz „Sve”) pokazuje ceo raspored u tri nivoa:
  - nedelja: za svaki dan i sat broj zauzetih učionica od ukupnog broja, sa upozorenjem kad je zgrada puna ili skoro puna i trakom boja onih koji tada imaju nastavu;
  - dan: učionice su redovi, a sati kolone, grupisane po zgradi;
  - sat: spisak svih časova u tom satu i spisak slobodnih učionica.
- U zbirnom prikazu raspored se filtrira po studijskom programu i godini. Časovi koji ne odgovaraju filteru su prigušeni, ali se ne kriju, jer i dalje zauzimaju učionicu.
- U prikazu dana čas se prevlačenjem pomera u drugi sat i drugu učionicu odjednom, a zadržavanjem nad karticom dana u drugi dan. Zauzet nastavnik, grupa ili učionica se odbija. Učionica drugog tipa je samo upozorenje.
- U svim prikazima boja časa kaže čiji je: nijansa je studijski program, a svetlina godina. Čas više programa ili godina je prugast. Ponovci se pri tome ne računaju, osim kad na času nema drugih grupa; tada boju određuju program i semestar predmeta. Predavanja imaju debelu levu ivicu.
- Korisnik može ručno da pomeri čas u drugi termin ili učionicu. Pomeranje se nikad ne blokira.
- Čas se pomera prevlačenjem u prikazu po grupi i po nastavniku. Termin u kom je nastavnik ili neka grupa časa već zauzeta se odbija. Ako je u novom terminu zauzeta samo učionica, korisnik bira jednu od slobodnih učionica. Pomeranje se odmah čuva i može da se poništi. *Prvi korak, dok ne postoji evaluator.*
- Svako ručno pomeranje se upisuje u evidenciju izmena sa starim i novim terminom i učionicom.
- Posle svakog pomeranja sistem odmah prikazuje prekršena tvrda ograničenja kao greške na času i u spisku za celu verziju, a meka kao promenu ukupne ocene.
- Dok korisnik drži čas, mreža pokazuje koji termini su slobodni, a koji bi napravili konflikt.
- Korisnik može da zaključa smeštaj.
- Verzija sa prekršenim tvrdim ograničenjem ne može da se označi kao konačna.

### 4.7 Izvoz

- Izvoz verzije rasporeda u PDF i Excel, po grupi, nastavniku i učionici.
- Izvoz verzije sa prekršenim tvrdim ograničenjima nosi vidljivo upozorenje.

## 5. Model vremena

- Radni dani su ponedeljak do petak. Subota je podešavanje semestra.
- Slot traje 60 minuta, od čega je 45 minuta nastave: počinje u XX:15 i završava se na pun sat.
- Prvi slot počinje u 9:15, a poslednji u 20:15. To je 12 slotova dnevno.
- Čas traje 1 do 4 uzastopna slota.
- Smeštaj je dan, početni slot i učionica. Trajanje je osobina časa.
- Dva časa su u konfliktu ako dele bar jedan slot i bar jedan resurs: nastavnika, grupu ili učionicu.

## 6. Arhitektura

```mermaid
flowchart LR
    korisnik([Korisnik]) --> ui[Veb interfejs<br/>React, TypeScript]
    ui --> api[API<br/>FastAPI]
    api --> uvoz[Uvoz<br/>čitači formata + provera i upis]
    api --> eval[Evaluator ograničenja]
    api --> izvoz[Izvoz<br/>PDF, Excel]
    api --> db[(PostgreSQL)]
    uvoz --> db
    radnik[Radnik za generisanje] --> db
    radnik --> gen[[Generator<br/>crna kutija]]
    radnik --> eval
```

| Komponenta | Odgovornost |
|---|---|
| Veb interfejs | Pregled i izmena podataka, mreža rasporeda, ručno pomeranje, pokretanje generisanja. |
| API | Prijava, pristup podacima, pravila nad verzijama rasporeda. |
| Uvoz | Čitač formata pretvara fajl u zajednički međuoblik. Zajednički deo ga proverava i upisuje. |
| Evaluator | Za dati raspored vraća spisak prekršenih ograničenja i ocenu. Koriste ga ručna dorada i ocenjivanje ishoda generisanja. |
| Generator | Dodeljuje termine i učionice. Opisan je samo ugovorom u odeljku 8. |
| Radnik za generisanje | Poseban proces koji preuzima zahteve iz tabele u bazi, zove generator i upisuje novu verziju. |
| Izvoz | Pravi PDF i Excel iz verzije rasporeda. |

Evaluator je odvojen od generatora. Tako ista mera ocenjuje ručne izmene i ishod bilo kog generatora, i evaluator može da se napravi i testira pre nego što generator postoji.

### Tehnologije

| Deo | Izbor |
|---|---|
| Bekend | Python 3, FastAPI, SQLAlchemy, Alembic, pydantic |
| Frontend | React, TypeScript, Vite |
| Baza | PostgreSQL |
| Testovi | pytest |
| Pokretanje | Docker Compose |
| Provere | GitHub Actions na svakom zahtevu za spajanje |

## 7. Model podataka

Podaci su u tri nivoa:

1. **Matični podaci** traju kroz semestre: korisnici, nastavnici, studijski programi, predmeti, učionice.
2. **Semestar** nosi ono što se menja svakog polugodišta: grupe studenata, raspodelu, časove i ograničenja.
3. **Verzija rasporeda** pripada semestru i sadrži smeštaje.

```mermaid
erDiagram
    StudyProgram }o--o{ Course : "sadrži"
    Semester ||--o{ StudentGroup : "ima"
    StudyProgram ||--o{ StudentGroup : "ima"
    Semester ||--o{ Allocation : "ima"
    Teacher ||--o{ Allocation : "drži"
    Course ||--o{ Allocation : "za"
    Allocation ||--|{ ClassSession : "se razlaže na"
    Teacher ||--o{ ClassSession : "drži"
    ClassSession }o--o{ StudentGroup : "sluša"
    Semester ||--o{ Constraint : "ima"
    Semester ||--o{ ScheduleVersion : "ima"
    Semester ||--o{ GenerationRun : "ima"
    GenerationRun |o--o| ScheduleVersion : "pravi"
    ScheduleVersion ||--o{ Placement : "sadrži"
    ClassSession ||--o{ Placement : "smešten"
    Room ||--o{ Placement : "u"
    User ||--o{ ScheduleVersion : "napravio"
    User ||--o{ GenerationRun : "pokrenuo"
    User ||--o{ ChangeLog : "izmenio"

    User {
        int id PK
        string email
        string password_hash
        string full_name
    }
    Teacher {
        int id PK
        int external_id
        string first_name
        string last_name
        string email
        string title
    }
    StudyProgram {
        int id PK
        string code
        string name "opciono"
    }
    Course {
        int id PK
        int external_id
        string name
        int study_semester
        int lecture_hours
        int exercise_hours
        int practicum_hours
        bool mandatory
        int lecture_sessions
        int exercise_sessions
    }
    Room {
        int id PK
        string name
        int capacity
        string room_type
        json equipment
    }
    Semester {
        int id PK
        string academic_year
        string term
        json days
        time first_slot_start
        int slots_per_day
        int slot_minutes
    }
    StudentGroup {
        int id PK
        int semester_id FK
        int study_program_id FK "prazno za ponovce"
        string name
        int study_year
        int size
    }
    Allocation {
        int id PK
        int external_id
        int semester_id FK
        int teacher_id FK
        int course_id FK
        string class_type
        int session_count
    }
    ClassSession {
        int id PK
        int allocation_id FK
        int teacher_id FK
        int ordinal
        int duration_slots
        string required_room_type
        json required_equipment
    }
    Constraint {
        int id PK
        int semester_id FK
        string type
        json parameters
        int weight
        bool is_hard
    }
    ScheduleVersion {
        int id PK
        int semester_id FK
        string name
        string status
        string origin
        int created_by FK
        datetime created_at
    }
    Placement {
        int id PK
        int schedule_version_id FK
        int class_session_id FK
        int room_id FK
        int day
        int start_slot
        bool locked
    }
    GenerationRun {
        int id PK
        int semester_id FK
        int requested_by FK
        string status
        json settings
        string error_message
        datetime created_at
        datetime started_at
        datetime finished_at
        int schedule_version_id FK
    }
    ChangeLog {
        int id PK
        int user_id FK
        datetime at
        string entity
        int entity_id
        string action
        json details
    }
```

Napomene uz model:

- **Nazivi u kodu.** Klasa za čas se zove `ClassSession`, da se ne bi mešala sa sesijom baze u SQLAlchemy biblioteci. Tabele imaju nazive u množini (`teachers`, `class_sessions`, `schedule_versions`), a veze više prema više imaju svoje tabele (`course_study_programs`, `class_session_student_groups`).
- **Nabrojive vrednosti** se u bazi čuvaju kao tekst na engleskom: zvanje (`teacher`, `assistant`), deo godine (`winter`, `summer`), tip nastave (`lecture`, `exercise`), stanje verzije (`draft`, `final`), poreklo verzije (`generated`, `manual`, `copy`), stanje generisanja (`queued`, `running`, `done`, `failed`, `cancelled`).
- **Pravila koja čuva sama baza:** semestar je jedinstven po školskoj godini i delu godine, čas traje 1 do 4 slota, čas ima najviše jedan smeštaj u jednoj verziji, semestar ima najviše jednu konačnu verziju. Brisanje semestra briše njegove grupe, raspodelu, časove, ograničenja i verzije, a matične podatke ne dira.

- **Raspodela i čas su odvojeni.** Raspodela se čuva onako kako je uvezena. Svaka raspodela se razlaže na onoliko časova koliko ima termina. Čas ima svog nastavnika, koji se nasleđuje iz raspodele, pa pojedinačan čas može da preuzme druga osoba.
- **Trajanje časa** dolazi iz nedeljnog fonda predmeta: fond predavanja za predavanja, fond vežbi za vežbe. Pretpostavka je da je fond izražen po jednom terminu.
- **Predmet i studijski program** su u vezi više prema više, jer u privremenom fajlu jedan predmet može da pripada više programa (na primer „RN RI SI”).
- **Grupe i zahtevi za učionicu** na času ostaju prazni dok ne stignu potpuni podaci.
- **Parametri ograničenja** su JSON čiji oblik zavisi od tipa ograničenja. Proverava ih kod tog tipa.
- **Stanje verzije** je nacrt ili konačna. **Poreklo** je generisana, ručna ili kopija.

## 8. Ugovor generatora

Algoritam nije deo ove verzije specifikacije. Generator je crna kutija iza jednog interfejsa, i ugovor će se menjati.

```python
def solve(problem: Problem, settings: SolveSettings) -> Solution: ...
```

Generator prima i vraća obične podatke. Nema pristup bazi ni veb sloju.

**Ulaz (`Problem`):**

- mreža termina: dani, broj slotova dnevno
- učionice: kapacitet, tip, oprema
- časovi: nastavnik, grupe sa brojem studenata, trajanje u slotovima, zahtevi za učionicu
- primerci ograničenja: tip, parametri, težina, tvrdo ili meko
- zaključani smeštaji, koje generator ne sme da menja

**Podešavanja (`SolveSettings`):** vremensko ograničenje i parametri koje konkretan generator razume.

**Izlaz (`Solution`):**

- smeštaj za svaki raspoređen čas: dan, početni slot, učionica
- spisak časova koje nije uspeo da rasporedi
- stanje: potpun, delimičan ili nerešiv

Ocenu rasporeda ne računa generator nego evaluator, da bi se različiti generatori poredili istom merom.

Redosled izvođenja:

1. Lažni generator koji svaki čas stavlja u prvi slobodan termin i ne gleda meka ograničenja. Služi da se ostatak sistema napravi i testira.
2. Generator nad postojećom bibliotekom.
3. Ako vreme dozvoli, sopstveni generator, na primer genetski algoritam, i poređenje sa prethodnim.

## 9. Otvorena pitanja

| Pitanje | Trenutno stanje |
|---|---|
| Ko određuje koje grupe slušaju koji čas | Pretpostavka: to je ulazni podatak. Čeka potpune podatke. |
| Odakle stižu učionice, grupe i broj studenata | Nema ih u privremenom fajlu. Traže se od fakulteta. |
| Ponašanje pri ponovnom uvozu | Za sada se baza briše. Odlučuje se kad sistem bude korišćen drugi semestar zaredom. |
| Neslaganje broja termina u privremenom fajlu | Za 23 predmeta zbir dodeljenih termina se razlikuje od broja na predmetu. Uvoz prijavljuje upozorenje. |
| Da li je fond časova po terminu ili ukupan | Pretpostavka: po terminu. |
| Koja biblioteka za prvi pravi generator | Nije izabrana. |
| Opšti CSV uvoz sa mapiranjem kolona | Ideja za kasnije. |

## 10. Organizacija rada

- Metodologija je Kanban, na tabli GitHub Projects uz ovaj repozitorijum. Najviše dva zadatka su istovremeno u radu.
- Prekretnice prate faze projekta: specifikacija, implementacija, bezbednost, testiranje, analiza arhitekture, uputstva.
- Zadatak je uspravan isečak sa vidljivim rezultatom i kriterijumima prihvatanja.
- Oznake na zadacima kazuju kom ispitnom predmetu i kojoj komponenti zadatak pripada.
- Svaki zadatak ima svoju granu i zahtev za spajanje. Spajanje traži da provere prođu.
