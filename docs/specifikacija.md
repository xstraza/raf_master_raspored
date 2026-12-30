# Specifikacija: Sistem za automatsko kreiranje rasporeda nastave

Status: inicijalna verzija, dopunjava se tokom razvoja.

Ovaj dokument je formalni opis projekta. Opisuje šta sistem radi, od kojih delova se sastoji, kako izgleda model podataka i šta se očekuje od generatora rasporeda. Odluke koje još nisu donete nalaze se u odeljku [Otvorena pitanja](#9-otvorena-pitanja).

## 1. Cilj i obim

Sistem je veb aplikacija kojom zaposleni na fakultetu prave nedeljni raspored nastave za jedan semestar. Svakom času se dodeljuje termin i učionica tako da nijedno tvrdo ograničenje nije prekršeno, a meka ograničenja su ispunjena koliko je moguće. Korisnik raspored može ručno da doradi i da ga izveze.

Raspored koji se pravi je jedna tipska nedelja. Kad je prihvaćen, semestar se pokreće: dobija datume, i tipska nedelja se ponavlja od prvog do poslednjeg dana nastave. Od tada se u sistemu vodi i ono što od tipske nedelje odstupa: neradni dani, događaji u učionicama, otkazani i nadoknađeni časovi i trajna pomeranja.

Šta sistem ne pokriva:

- Nema nastave svake druge nedelje.
- Raspored kolokvijuma i raspored ispita nisu deo sistema. Kolokvijumska nedelja se unosi samo kao neradni period.
- Dan koji se nadoknađuje subotom po rasporedu drugog dana se ne vodi. Zamena dana je ostavljena za kasnije.
- Zauzeća učionica van nastavnih nedelja, na primer u ispitnom roku, se ne vode.
- Sistem ne obaveštava studente ni nastavnike o izmenama.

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
| Tipska nedelja | | Konačna verzija rasporeda, bez datuma. Ponavlja se svake nastavne nedelje. |
| Pokrenut semestar | | Semestar koji ima prvi i poslednji dan nastave i čija konačna verzija važi po datumima. |
| Nastavna nedelja | | Nedelja od ponedeljka do nedelje u kojoj je bar jedan dan nastave pokrenutog semestra. |
| Termin časa | | Jedno održavanje časa, na određeni datum. |
| Neradni period | `NonTeachingPeriod` | Opseg datuma u kom se tipska nedelja ne izvodi, na primer praznik ili kolokvijumska nedelja. |
| Događaj | `Event` | Jednokratno zauzeće učionice na određeni datum, na primer gostujuće predavanje. |
| Izmena termina | `OccurrenceChange` | Jedan termin časa je otkazan, sa opcionom nadoknadom na drugi datum. |
| Trajno pomeranje | `PlacementChange` | Čas je od nekog datuma u drugom terminu ili učionici. |
| Pokretanje generisanja | `GenerationRun` | Jedan zahtev generatoru i njegov ishod. |
| Evaluator | `evaluator` | Deo sistema koji za dati raspored računa prekršena ograničenja i ocenu. |
| Generator | `generator` | Deo sistema koji časovima dodeljuje termine i učionice. |

## 3. Korisnici

- Postoje dve uloge. Administratori prave raspored i svi imaju ista prava. Više ih je da posao ne bi zavisio od jedne osobe. Čitaoci vide samo konačni raspored tekućeg semestra, po nedeljama i datumima, sa događajima i izmenama termina.
- Prijava je fakultetskim Google nalogom. U sistemu nema lozinki. Sesija je u kolačiću koji skripte na stranici ne mogu da pročitaju.
- Nema registracije. Prvog administratora pravi komanda pri instalaciji, a ostale unosi postojeći administrator po imejlu. Svaki drugi nalog sa domena fakulteta pri prvoj prijavi postaje čitalac.
- Bez prijave se ne vidi ništa. Nastavnici i studenti se prijavljuju kao čitaoci ili raspored dobijaju kao izvezen fajl.
- Prijava i uloge se uvode poslednje. Do tada sistem radi samo na lokalnom računaru. Obrazloženje i redosled su u [bezbednosnoj proceni](bezbednost.md).
- Izmene u rasporedu po datumima unose samo administratori. Nastavnik koji otkazuje čas javlja se administratoru. Zahtev nastavnika koji administrator odobrava dolazi kasnije, ako bude potreban.
- Sistem beleži ko je i kada napravio izmenu: matične podatke, ručna pomeranja, sve izmene u rasporedu po datumima, dostupnost i uvoze. Zapis nosi naziv izmenjenog podatka i semestar. Evidencija se pregleda na stranici „Evidencija izmena”, samo se čita, i uvoz je ne briše. Imejl nastavnika i tajne se u nju ne upisuju. Korisnik se upisuje od uvođenja prijave.

## 4. Funkcionalni zahtevi

Oznaka „prvi korak” stoji uz ono što ulazi u prvu isporuku.

### 4.1 Uvoz podataka

- Sistem učitava fajl sa raspodelom nastave u fiksnoj JSON strukturi. *Prvi korak, iz komandne linije.*
- Stvarni fajlovi sadrže lične podatke zaposlenih i ne čuvaju se u repozitorijumu. Stoje lokalno u `data/`, koji Git zanemaruje. Testovi koriste mali izmišljen primer iste strukture.
- Iz fajla nastaju nastavnici, studijski programi, predmeti i raspodela, a iz raspodele časovi. *Prvi korak.*
- Fajl sadrži predmete svih osam semestara. Uvoz pravi zimski semestar (neparni semestri studija) i letnji semestar (parni) jedne školske godine. *Prvi korak.*
- Nedoslednosti u fajlu prijavljuju se kao upozorenja i ne prekidaju uvoz. Primer: broj dodeljenih termina vežbi razlikuje se od broja navedenog na predmetu. *Prvi korak.*
- Svaki novi uvoz briše postojeće podatke, osim korisničkih naloga i evidencije izmena, i puni bazu iznova. Posle uvoza raniji zapisi evidencije pokazuju na stare identifikatore, pa se čitaju po nazivu. Ponašanje pri ponovnom uvozu u bazu koja se koristi je otvoreno pitanje.
- Dok je neki semestar pokrenut, uvoz se odbija, jer bi obrisao događaje i izmene termina, koji ne postoje ni u jednom fajlu. Komanda to preskače samo uz `--force`.
- Vrednost „ponovci” u polju studijskog programa nije studijski program. Ponovci su studenti koji predmet nisu položili i slušaju ga ponovo naredne godine. Uvoz za takav predmet ne pravi studijski program, a ponovci se u sistemu vode kao grupa studenata.
- Imena nastavnika su u fajlu velikim slovima. Uvoz ih upisuje sa velikim početnim slovom.
- Fajl sa greškama se ne uvozi i postojeći podaci ostaju netaknuti. Greške su: nepoznat tip nastave ili zvanje, različiti podaci za istog nastavnika ili predmet, raspodela bez termina, čas koji ne bi trajao 1 do 4 slota.
- Identifikatori iz izvornog sistema čuvaju se kao `external_id`, jer više različitih predmeta ima isti naziv.
- Uvoz se sastoji od čitača formata i zajedničkog dela za proveru i upis. Novi format znači novi čitač.
- Uvoz postojećeg rasporeda izvodi ono čega u podacima nema, a generatoru treba:
  - kapacitet učionice, u grupama: najveći broj grupa koje je učionica imala na jednom času, najmanje 1 (odeljak 4.4);
  - potreban tip učionice za čas: tip učionice u kojoj je čas u postojećem rasporedu;
  - tip za učionice bez oznake tipa: Kolarac je amfiteatar, a Muzički studio i Nordeus imaju svaki svoj tip, pa njihovi časovi ostaju u njima.
- Semestar bez postojećeg rasporeda dobija potreban tip po tipu nastave: predavanja amfiteatar, vežbe računarsku učionicu. Sve izvedeno administrator može da izmeni.
- Kasnije: uvoz kroz interfejs, i opšti CSV uvoz u kom korisnik bira koja kolona odgovara kom podatku.

### 4.2 Matični podaci

- Pregled nastavnika, predmeta, studijskih programa, učionica i grupa studenata. *Prvi korak: nastavnici i predmeti, samo čitanje.*
- Unos, izmena i brisanje svih ovih podataka kroz interfejs, jer se stvari menjaju i u toku semestra.

### 4.3 Raspodela i časovi

- Pregled raspodele i časova po semestru. *Prvi korak, samo čitanje.*
- Izmena pojedinačnog časa: nastavnik, grupe koje ga slušaju, trajanje, potreban tip učionice ili oprema.

### 4.4 Ograničenja

- Pet osnovnih pravila je uvek tvrdo. Nisu u katalogu: korisnik ih ne unosi, ne isključuje i ne ublažava.
- Sve ostalo je u katalogu tipova ograničenja. Svaki tip je definisan u kodu i ima svoju funkciju kazne.
- Korisnik unosi, menja i briše primerke ograničenja iz kataloga: bira tip, popunjava parametre, zadaje težinu i, gde tip to dozvoljava, označava da li je ograničenje tvrdo ili meko.
- Ograničenja važe za jedan semestar.
- Nov tip ograničenja dodaje se u kodu, bez izmene šeme baze.

Osnovna pravila:

| Pravilo | Napomena |
|---|---|
| Nastavnik ne drži dva časa u istom slotu | |
| Grupa studenata nema dva časa u istom slotu | Važi i za grupe ponovaca. |
| U učionici je najviše jedan čas u slotu | Ne važi za učionicu tipa „online”. |
| Kapacitet učionice nije manji od zbira veličina grupa časa | Proverava se kad su poznati i kapacitet i veličine. Ne važi za učionicu tipa „online”. |
| Učionica je traženog tipa i ima traženu opremu | Čas traži najviše jedan tip. |

- Dok fakultet ne dostavi broj studenata, kapacitet se meri u grupama: svaka grupa ima veličinu 1, a kapacitet učionice je izveden iz postojećeg rasporeda (odeljak 4.1). Stvarni brojevi kasnije ulaze u ista polja.
- Čas u učionici tipa „online” zauzima nastavnika i grupe, ali ne i učionicu, pa ih u istom slotu može biti više.

Katalog:

| Tip | Tvrdo ili meko | Kazna | Računa se po |
|---|---|---|---|
| Vremenski prozor nastavnika, „ne može” | tvrdo | | |
| Vremenski prozor nastavnika, „radije ne” i van „želi” | meko | prioritet, 1 do 5 | slotu časa |
| Vremenski prozor učionice, „ne može” | tvrdo | | |
| Vremenski prozor grupe, „ne može” | tvrdo | | |
| Vremenski prozor grupe, „radije ne” | meko | prioritet, 1 do 5 | slotu časa |
| Pauze nastavnika | meko | 4 | slobodnom slotu između dva časa u danu |
| Pauze grupe | meko | 3 | slobodnom slotu između dva časa u danu |
| Nastavni dan | meko | 6 | danu u kom nastavnik ili grupa ima bar jedan čas |
| Dnevna granica: 8 slotova za grupu, 6 za nastavnika | meko | 2 | slotu preko granice |
| Vežbe pre predavanja iz istog predmeta u nedelji | meko | 1 | paru grupe i predmeta |
| Doba dana: rani slotovi pre zadatog rednog broja, kasni od zadatog | meko | 0 | slotu časa u ranom ili kasnom delu dana |

- Pravila o pauzama, nastavnim danima, dnevnoj granici i redosledu predavanja i vežbi imaju po jedan primerak u semestru i važe za sve nastavnike i grupe.
- Kazne u tabeli su početne težine. Menjaju se na stranici podešavanja semestra i doteruju prema rasporedima koje generator napravi.
- Kazne su linearne: pauza od tri slota košta tri puta više od pauze od jednog.
- Težina je od 0 do 100. Pravilo sa težinom 0 se broji i prikazuje uz ocenu, ali ne utiče na ocenu ni na generator.
- Doba dana u početnom obliku broji kao kasne slotove od desetog u danu (redni broj 9, od 18:15), a rane ne broji. Težina je 0 dok se ne odluči da li raspored treba da teži jutru ili večeri.
- Ravnomerno opterećenje po danima nije u katalogu. Postojeći raspored ide u suprotnom smeru, i fakultet to želi: nastava je zbijena u manje dana, pa većina grupa ima slobodan dan.
- Vreme za prelazak između zgrada se ne ograničava. U postojećem rasporedu je prelazak između dva uzastopna časa uobičajen, a svaki slot ima pauzu od 15 minuta.

Dostupnost nastavnika:

- Administrator posle uvoza, a pre generisanja, za svakog nastavnika unosi mrežu dostupnosti za semestar. Mreža ima iste dane i slotove kao mreža termina semestra.
- Svaka ćelija ima jedno od četiri stanja:

| Stanje | Značenje | Ograničenje |
|---|---|---|
| Slobodno | Nema ograničenja | nema |
| Ne može | Čas ovde nikad ne sme | tvrdo |
| Radije ne | Izbegavati ako može | meko, prioritet 1 do 5 |
| Želi | Časove staviti ovde | meko, prioritet 1 do 5 |

- Prioritet je jedan za sve ćelije „radije ne” jednog nastavnika i jedan za sve njegove ćelije „želi”. Veći prioritet je važniji.
- Ocena: svaki slot časa se ocenjuje prema ćeliji nastavnika u koju pada. Slot u ćeliji „ne može” je prekršeno tvrdo ograničenje. Slot u ćeliji „radije ne” nosi kaznu jednaku prioritetu. Kad nastavnik ima ćelije „želi”, slot u slobodnoj ćeliji nosi kaznu jednaku prioritetu za „želi”. Kazne se sabiraju u ocenu verzije, manja ocena je bolja, a tvrdi prekršaji se broje posebno. Gleda se nastavnik koji čas drži.
- U prikazu rasporeda po nastavniku mreža je osenčena prema dostupnosti, a čas u ćeliji „ne može” je označen kao greška. Dok se čas drži, senči se mreža njegovog nastavnika. Pomeranje u ćeliju „ne može” se ne odbija, nego se prikazuje upozorenje.
- Uz mrežu se čuva beleška, u koju administrator prenosi izvorni odgovor nastavnika, i oznaka „bez ograničenja”, koja razlikuje nastavnika bez želja od nastavnika koji još nije unet.
- Mreža se čuva kao tip ograničenja „vremenski prozor” (`time_window`): najviše tri primerka po nastavniku, po jedan za „ne može”, „radije ne” i „želi”, svaki sa spiskom ćelija. Isti tip važi i za učionice i grupe studenata.
- Dostupnost važi za jedan semestar, ali može da se preuzme iz drugog semestra sa istom mrežom termina. Preuzimanje za ceo semestar ne dira nastavnike koji su već uneti, a preuzimanje za jednog nastavnika zamenjuje njegov unos. Preuzet unos je „preuzet, nije potvrđen” dok ga administrator ne potvrdi ili ne izmeni.
- Dostupnost se koristi samo za tipsku nedelju. Raspored po datumima je ne gleda.

Vremenski prozori učionica i grupa:

- Učionica ima mrežu sa stanjima „slobodno” i „ne može”, na primer za salu koju fakultet ima samo određenim danima. „Ne može” je uvek tvrdo.
- Grupa studenata ima mrežu sa stanjima „slobodno”, „ne može” i „radije ne”, na primer za grupu koja nastavu može da prati samo uveče.
- Ništa se ne izvodi iz postojećeg rasporeda: termin u kom učionica nije korišćena ne znači da nije dostupna.

### 4.5 Generisanje rasporeda

- Korisnik pokreće generisanje za semestar. Generisanje radi u pozadini, a korisnik vidi stanje: na čekanju, u toku, završeno, neuspelo.
- Pokretanje može da ima polaznu verziju i ima jedan od dva režima:
  - „ispočetka”: zaključani smeštaji polazne verzije ostaju na svom mestu, a svi ostali časovi se raspoređuju iznova. Bez polazne verzije se raspoređuju svi časovi;
  - „doradi”: generator kreće od smeštaja polazne verzije. Zaključani ostaju na svom mestu, a ostali se pomeraju samo kad to popravlja raspored.
- Polazna verzija i režim se biraju pri pokretanju i čuvaju uz njega, zajedno sa nazivom verzije. Režim „doradi” traži polaznu verziju. Ako je polazna verzija obrisana pre nego što pokretanje dođe na red, pokretanje je neuspelo.
- Ishod je uvek nova verzija rasporeda. Postojeće verzije se ne menjaju. Zaključavanja se prenose u novu verziju.
- Pre pretrage se proverava da li svaki čas ima bar jedno moguće mesto. Čas bez mesta ili dva zaključana smeštaja u konfliktu odmah prekidaju pokretanje, sa porukom koja navodi čas i razlog.
- Ishod nikad nema prekršeno tvrdo ograničenje. Časovi koji nisu mogli da stanu ostaju neraspoređeni, a uz svaki stoji šta ga je sprečilo. Verzija se i tada čuva kao nacrt, a administrator neraspoređene časove smešta ručno ili menja ograničenja i pokreće ponovo.
- Vremensko ograničenje je podrazumevano 60 sekundi, a po pokretanju se zadaje do 10 minuta. Kad istekne, ishod je najbolji ispravan raspored koji je generator našao.
- Pokretanje može da se prekine. Prekinuto pokretanje ne pravi verziju.
- Svako pokretanje ima seme slučajnosti, koje se čuva uz podešavanja. Isti ulaz i isto seme daju isti raspored kad je pokretanje ograničeno brojem koraka, a ne vremenom.
- Dok pokretanje traje, korisnik vidi stanje i proteklo vreme prema ograničenju.
- Pokretanja čekaju u redu, i više njih za isti semestar. Radnik ih izvršava jedno po jedno, najstarije prvo. U redu čeka najviše 20 pokretanja.
- Zahtev se odbija kad semestar nema časova ili učionica. Generiše se i za pokrenut semestar: ishod je nacrt, a konačna verzija pokrenutog semestra se ne menja (odeljak 4.7).
- Zahtev se odbija i dok provera izvodljivosti dostupnosti ima grešku za nekog nastavnika. Poruka navodi nastavnike, a stranica „Generisanje” to prikazuje pre pokretanja, sa vezom ka dostupnosti. Upozorenja provere ne sprečavaju generisanje. Sukobe preko više nastavnika prijavljuje generator.
- Prekid odmah upisuje stanje „prekinuto”, a radnik zaustavlja generator u roku od sekunde. Verzija i stanje „završeno” upisuju se zajedno, pa prekid koji stigne ranije ne ostavlja verziju.
- Uz završeno pokretanje se čuva ishod: potpun ili delimičan, neraspoređeni časovi sa razlogom i ocena u trenutku upisa, zbirno i po pravilu. Uz polaznu verziju se čuvaju i broj smeštaja koji su ostali zaključani i ocena polazne verzije u istom trenutku, radi poređenja.
- Radnik čita podatke semestra kad preuzme pokretanje i ne zaključava ih dok generator radi. Pre upisa proverava da časovi i učionice iz ishoda i dalje postoje. Ako ne, ili ako ishod prema trenutnim podacima krši tvrdo ograničenje, pokretanje je neuspelo i verzija se ne upisuje.
- Greška u generatoru daje neuspelo pokretanje sa opštom porukom. Pokretanje koje je radnik ostavio u toku, jer je ugašen, označava se kao neuspelo i ne ponavlja se samo.
- Zahtev, prekid i verzija koju je pokretanje napravilo upisuju se u evidenciju izmena.
- Stranica „Generisanje” pokreće generisanje, uz izbor polazne verzije i režima, i prikazuje pokretanja semestra, najnovija prva: stanje, proteklo vreme prema ograničenju, seme, polaznu verziju sa režimom i ishod. Stranica „Raspored” vodi na generisanje od izabrane verzije. Završeno pokretanje vodi na svoju verziju i prikazuje kaznu po pravilu i neraspoređene časove sa razlogom. Dok neko pokretanje čeka ili traje, stranica se osvežava sama. Proteklo vreme se meri prema vremenu servera.

### 4.6 Verzije rasporeda i ručna dorada

- Semestar može da ima više verzija rasporeda. Jedna može da bude označena kao konačna.
- Verzija može da se preimenuje, kopira i obriše. Kopija je nov nacrt sa istim smeštajima i zaključavanjima. Briše se samo nacrt.
- Kad se nacrt označi kao konačan, dosadašnja konačna verzija se vraća u nacrt. Konačna verzija može i da se vrati u nacrt, pa semestar ostaje bez konačne verzije. Dok je semestar pokrenut, konačna verzija se ne menja.
- Na stranici „Raspored” se bira verzija koja se prikazuje. Bez izbora je to konačna verzija, a kad konačne nema, najnoviji nacrt. Izbor je u adresi, pa se prikaz određene verzije deli kao veza. Po datumima se prikazuje samo konačna verzija.
- Raspored se pregleda po grupi, nastavniku i učionici.
- Zbirni prikaz (prikaz „Sve”) pokazuje ceo raspored u tri nivoa:
  - nedelja: za svaki dan i sat broj zauzetih učionica od ukupnog broja, sa upozorenjem kad je zgrada puna ili skoro puna i trakom boja onih koji tada imaju nastavu;
  - dan: učionice su redovi, a sati kolone, grupisane po zgradi;
  - sat: spisak svih časova u tom satu i spisak slobodnih učionica.
- U zbirnom prikazu raspored se filtrira po studijskom programu i godini. Časovi koji ne odgovaraju filteru su prigušeni, ali se ne kriju, jer i dalje zauzimaju učionicu.
- U prikazu dana čas se prevlačenjem pomera u drugi sat i drugu učionicu odjednom, a zadržavanjem nad karticom dana u drugi dan. Zauzet nastavnik, grupa ili učionica se odbija. Učionica drugog tipa je samo upozorenje.
- Osa mreže je označena punim satima (09:00, 10:00), iako nastava počinje petnaest minuta kasnije. Vreme časa se prikazuje tačno, na primer 09:15–12:00.
- U svim prikazima boja časa kaže čiji je: nijansa je studijski program, a svetlina godina. Čas više programa ili godina je prugast. Ponovci se pri tome ne računaju, osim kad na času nema drugih grupa; tada boju određuju program i semestar predmeta. Predavanja imaju debelu levu ivicu.
- Korisnik može ručno da pomeri čas u drugi termin ili učionicu. Kad postoji evaluator, pomeranje u tipskoj nedelji se ne blokira, nego se prekršena ograničenja prikazuju. Do tada se zauzet termin odbija. U rasporedu po datumima preklapanje se uvek odbija (odeljak 4.8).
- Čas se pomera prevlačenjem u prikazu po grupi i po nastavniku. Termin u kom je nastavnik ili neka grupa časa već zauzeta se odbija. Ako je u novom terminu zauzeta samo učionica, korisnik bira jednu od slobodnih učionica. Pomeranje se odmah čuva i može da se poništi. *Prvi korak, dok ne postoji evaluator.*
- Svako ručno pomeranje se upisuje u evidenciju izmena sa starim i novim terminom i učionicom.
- Posle svakog pomeranja sistem odmah prikazuje prekršena tvrda ograničenja kao greške na času i u spisku za celu verziju, a meka kao promenu ukupne ocene.
- Uz verziju u tipskoj nedelji stoji njena ocena i broj tvrdih prekršaja, razloženi po pravilu: koliko puta je pravilo prekršeno, koliko jedinica broji i kolika je kazna. Tako se ručni i generisani raspored porede pravilo po pravilo.
- Dok korisnik drži čas, mreža pokazuje koji termini su slobodni, a koji bi napravili konflikt.
- Korisnik može da zaključa i otključa smeštaj, katancem u uglu časa u prikazu po grupi, nastavniku ili učionici. Zaključan čas ostaje na svom mestu: generator ga ne pomera, a ručno pomeranje se odbija dok se ne otključa. Zaključavanje se upisuje u evidenciju izmena.
- Verzija sa prekršenim tvrdim ograničenjem ili neraspoređenim časom ne može da se označi kao konačna.
- Neraspoređen čas je čas semestra koji u verziji nema smeštaj. Spisak takvih časova stoji uz verziju u tipskoj nedelji, sa razlogom koji je zabeležio generator. Kopija verzije i ručno napravljena verzija razlog nemaju.
- Neraspoređen čas se smešta prevlačenjem iz trake „Neraspoređeno” u mrežu, u prikazu po njegovoj grupi ili nastavniku. Učionica se bira među slobodnima u tom terminu, a učionice tipa koji čas traži su ponuđene prve. Važe ista pravila kao za pomeranje, a smeštanje se upisuje u evidenciju izmena.
- Sve ovo važi za tipsku nedelju, dok semestar nije pokrenut. Posle pokretanja se konačna verzija ne menja, a pomeranja idu kroz izmene termina i trajna pomeranja (odeljak 4.8).

### 4.7 Izvoz

- Izvoz verzije rasporeda u PDF i Excel, po grupi, nastavniku i učionici.
- Izvoz verzije sa prekršenim tvrdim ograničenjima nosi vidljivo upozorenje.
- Izvozi se tipska nedelja. Izvoz određene nedelje sa datumima nije predviđen.

### 4.8 Raspored po datumima

Tipska nedelja ostaje izvor istine. Smeštaji i ugovor generatora se ne menjaju. Sve što sledi je sloj preko konačne verzije.

**Pokretanje semestra**

- Administrator pokreće semestar koji ima konačnu verziju i unosi prvi i poslednji dan nastave.
- Pokretanje je korak u jednom smeru. Dok je semestar pokrenut, konačna verzija ne može da se vrati u nacrt, obriše ni zameni drugom, a njeni smeštaji se ne menjaju kao tipska nedelja. Generisanje i nacrti i dalje rade, ali nacrt ne može da postane konačna verzija.
- Pokretanje se poništava samo dok semestar nema neradne periode, događaje, izmene termina ni trajna pomeranja.

**Neradni periodi**

- Administrator unosi neradne periode semestra: prvi dan, poslednji dan i naziv. U tim danima nema redovnih časova.
- Period je u opsegu datuma semestra. Periodi istog semestra se ne preklapaju.

**Događaji**

- Događaj ima naziv, datum, početni slot, trajanje u slotovima i tačno jednu učionicu. Ono što traži dve učionice unosi se kao dva događaja.
- Događaj zauzima samo učionicu. Ne zauzima nastavnike ni grupe.
- Vreme je u mreži termina semestra. Trajanje nije ograničeno na 4 slota, ali događaj mora da stane u dan.
- Datum je u opsegu pokrenutog semestra. Neradni dani su dozvoljeni.
- Naziv događaja vide svi korisnici.
- Događaj se unosi i menja u rasporedu učionice i u zbirnom prikazu dana, u oblačiću uz sam događaj. Dok je oblačić otvoren, događaj se crta tamo gde ga polja stavljaju, a učionice zauzete u tom terminu ne mogu da se izaberu, i kad je datum u drugoj nedelji.
- Ništa se ne čuva pre potvrde. Odustajanje, Escape i klik van oblačića odbacuju izmene bez pitanja. Događaj bez naziva se ne čuva.
- „Novi događaj” postavlja nesačuvan događaj od jednog slota na prvi slobodan termin dana i učionice koji su otvoreni. U prikazima po grupi i nastavniku se događaj ne unosi, jer nema ni grupu ni nastavnika.
- U rasporedu učionice i u zbirnom prikazu dana se nov događaj i crta: pritisak na prazan slot i povlačenje, u oba smera. U zbirnom prikazu dana se crta u redu učionice. Nacrtano staje na ivici prvog časa, nadoknade ili događaja, a na zauzetom slotu crtanje ne počinje. Klik bez povlačenja je jedan slot. Puštanje otvara oblačić sa poljem za naziv.
- Postoji najviše jedan nesačuvan događaj. Crta se i na neradnim danima, a na danima van semestra i u tipskoj nedelji ne.
- Posle čuvanja raspored prelazi u nedelju, dan i učionicu događaja.
- Događaj se pomera prevlačenjem: u rasporedu učionice u drugi dan i sat iste učionice, a u zbirnom prikazu dana u drugi sat i učionicu, i u drugi dan zadržavanjem nad karticom dana. Trajanje ostaje isto. Zauzet termin ga ne prima.
- Trajanje se menja povlačenjem početka ili kraja događaja. Druga ivica ostaje, ivica staje na susednom zauzetom terminu i na kraju dana, a događaj traje bar jedan slot. Čuva se i poništava kao pomeranje.
- Pomeranje prevlačenjem se čuva pri puštanju, bez pitanja, i može da se poništi dok se ne napravi sledeća izmena događaja. Događaj čiji je oblačić otvoren se prevlačenjem pomera samo u poljima oblačića.

**Izmene termina**

- Administrator otkazuje jedan termin časa i može da upiše razlog. Čas se te nedelje ne održava, a učionica je slobodna.
- Otkazan termin se nadoknađuje na drugi datum, slot i učionicu. Trajanje, nastavnik i grupe su od časa. Nadoknada ne mora da se zakaže odmah.
- Izmena termina je jedan zapis po času i nastavnoj nedelji. Nadoknada je uvek vezana za termin koji zamenjuje, pa se ne deli na više delova i ne postoji bez otkazanog termina.
- Pomeranje termina unutar iste nedelje je otkazivanje i nadoknada u jednom koraku.
- Termin se može označiti kao „bez nadoknade”.

**Trajna pomeranja**

- Trajno pomeranje je pravilo: od nastavne nedelje u kojoj je termin prevučen čas je u zadatom danu, početnom slotu i učionici. Ranije nedelje ostaju kako su bile.
- Čas može da ima više pravila. U svakoj nedelji važi poslednje pravilo koje je počelo, a ako ga nema, smeštaj iz konačne verzije.
- Izmene termina koje čas već ima u kasnijim nedeljama ostaju.
- Kad korisnik prevuče termin, bira da li pomera samo taj termin ili taj i sve naredne.

**Preklapanje**

- Preklapanje se uvek odbija: za događaj, nadoknadu i trajno pomeranje. Ništa se ne čuva dok preklapanje postoji.
- Za učionicu se računaju redovni časovi koji se tog datuma održavaju, nadoknade i događaji. Za nastavnika i grupe se računaju redovni časovi i nadoknade.
- Redovan čas se računa na datum samo ako se tada zaista održava: dan nije neradan, a termin nije otkazan ni pomeren.
- Da bi događaj zauzeo mesto redovnog časa, taj termin se prvo otkazuje ili pomera.
- Trajno pomeranje se proverava za svaku preostalu nastavnu nedelju. Poruka navodi datume na kojima se preklapa.
- Datumi u prošlosti su dozvoljeni, jer se otkazivanje često unosi naknadno.

**Prikazi**

- Kad je semestar pokrenut, prikazi po grupi, nastavniku i učionici i zbirni prikaz pokazuju izabranu nedelju sa datumima: redovne časove koji se te nedelje održavaju, nadoknade, događaje i neradne dane. Otvaraju se na tekućoj nedelji.
- Tipska nedelja ostaje dostupna kao poseban izbor.
- Otkazani termini bez nadoknade stoje u traci „čeka nadoknadu”, iz koje se prevlače na novo mesto, i u drugoj nedelji.
- Stranica „Otkazani i nadoknađeni časovi” prikazuje sve izmene termina semestra sa stanjem: čeka nadoknadu, zakazana nadoknada, nadoknađen, bez nadoknade.
- Stranica „Događaji” prikazuje sve događaje semestra po datumu, sa filterom po opsegu datuma i po učionici. Otvara se na događajima od današnjeg dana. Red otvara dan događaja u zbirnom prikazu, sa oblačićem tog događaja. Događaj se odatle briše, a unosi se i menja u rasporedu.
- Ispod rasporeda učionice i zbirnog prikaza stoji broj događaja izabrane nedelje, kao veza ka toj stranici sa opsegom datuma te nedelje.

## 5. Model vremena

- Radni dani su ponedeljak do petak. Subota je podešavanje semestra.
- Slot traje 60 minuta, od čega je 45 minuta nastave: počinje u XX:15 i završava se na pun sat.
- Prvi slot počinje u 9:15, a poslednji u 20:15. To je 12 slotova dnevno.
- Čas traje 1 do 4 uzastopna slota.
- Smeštaj je dan, početni slot i učionica. Trajanje je osobina časa.
- Dva časa su u konfliktu ako dele bar jedan slot i bar jedan resurs: nastavnika, grupu ili učionicu.
- Nedelja počinje ponedeljkom. Prva nastavna nedelja pokrenutog semestra je ona u kojoj je prvi dan nastave, a poslednja ona u kojoj je poslednji.
- Dan smeštaja se u nastavnoj nedelji prevodi u datum: ponedeljak te nedelje plus redni broj dana. Čas se na taj datum održava ako je datum u opsegu semestra i nije u neradnom periodu.
- Događaj i nadoknada imaju datum, početni slot i učionicu, u istoj mreži termina kao smeštaj.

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
| Radnik za generisanje | Poseban proces koji preuzima zahteve iz tabele u bazi, zove generator i upisuje novu verziju. Radi samo jedan: drži bravu u bazi, pa se drugi ne pokreće. |
| Izvoz | Pravi PDF i Excel iz verzije rasporeda. |

Evaluator je odvojen od generatora. Tako ista mera ocenjuje ručne izmene i ishod bilo kog generatora, i evaluator može da se napravi i testira pre nego što generator postoji.

Svako pravilo je napisano jednom, kao čista funkcija nad delom rasporeda od kog zavisi. Evaluator je sabira preko svih delova, a generator čuva vrednosti po delu i ponovo računa samo delove koje pomeranje dotiče.

| Pravilo | Deo rasporeda |
|---|---|
| Pauze, nastavni dan, dnevna granica | jedan nastavnik ili jedna grupa u jednom danu |
| Vremenski prozor | jedan smeštaj |
| Vežbe pre predavanja | jedan par grupe i predmeta |
| Osnovna pravila | tabele zauzeća nastavnika, grupa i učionica |

Jezgro evaluatora radi nad običnim podacima, istim koje prima generator, a tanak sloj ih čita iz baze. Test nad slučajnim rasporedima proverava da se zbir koji generator vodi slaže sa ocenom evaluatora, i svaki ishod generisanja se pre upisa ocenjuje evaluatorom. Nov tip ograničenja mora da se izrazi nad jednim od ovih delova.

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
    Semester ||--o{ NonTeachingPeriod : "ima"
    Semester ||--o{ Event : "ima"
    Room ||--o{ Event : "u"
    ClassSession ||--o{ OccurrenceChange : "ima"
    Room ||--o{ OccurrenceChange : "nadoknada u"
    ClassSession ||--o{ PlacementChange : "ima"
    Room ||--o{ PlacementChange : "u"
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
        date start_date "prazno dok nije pokrenut"
        date end_date "prazno dok nije pokrenut"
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
        string subject
        string academic_year
        string term
        json details
    }
    NonTeachingPeriod {
        int id PK
        int semester_id FK
        date from_date
        date to_date
        string label
    }
    Event {
        int id PK
        int semester_id FK
        int room_id FK
        string title
        date date
        int start_slot
        int duration_slots
    }
    OccurrenceChange {
        int id PK
        int class_session_id FK
        date week_start "ponedeljak nastavne nedelje"
        date original_date
        int original_start_slot
        int original_room_id FK
        string reason "opciono"
        bool no_makeup
        date new_date "prazno dok nema nadoknade"
        int new_start_slot
        int new_room_id FK
    }
    PlacementChange {
        int id PK
        int class_session_id FK
        date week_start "ponedeljak prve nedelje u kojoj važi"
        int room_id FK
        int day
        int start_slot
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
- **Parametri ograničenja** su JSON čiji oblik zavisi od tipa ograničenja. Proverava ih kod tog tipa. Parametri mogu da upućuju na nastavnika, pa tu vezu ne čuva baza: tip proverava da nastavnik postoji, a brisanje nastavnika briše i njegova ograničenja.
- **Stanje verzije** je nacrt ili konačna. **Poreklo** je generisana, ručna ili kopija.
- **Semestar je pokrenut** kad ima oba datuma. Posebnog stanja nema.
- **Raspored po datumima se ne čuva.** Za svaku nedelju se računa iz smeštaja konačne verzije, trajnih pomeranja, izmena termina, događaja i neradnih perioda. U bazi je samo ono što od tipske nedelje odstupa.
- **Izmena termina se vezuje za čas i nastavnu nedelju**, a ne za prvobitni datum, pa ostaje ispravna i ako se čas kasnije trajno pomeri. Prvobitni datum se čuva radi prikaza. Čas ima najviše jednu izmenu termina po nedelji.
- **Događaj pripada semestru** jer je dozvoljen samo u njegovom opsegu datuma i koristi njegovu mrežu termina.

## 8. Ugovor generatora

Generator je crna kutija iza jednog interfejsa, pa se različiti generatori mogu zameniti i porediti. Ugovor će se menjati.

```python
def solve(problem: Problem, settings: SolveSettings, should_stop: Callable[[], bool]) -> Solution: ...
```

Generator prima i vraća obične podatke. Nema pristup bazi ni veb sloju. Radnik mu prosleđuje `should_stop`, koji generator povremeno poziva i staje kad vrati tačno.

**Ulaz (`Problem`):**

- mreža termina: dani, broj slotova dnevno
- učionice: kapacitet, tip, oprema
- časovi: nastavnik, grupe sa veličinom, trajanje u slotovima, zahtevi za učionicu
- primerci ograničenja: tip, parametri, težina, tvrdo ili meko
- zaključani smeštaji, koje generator ne sme da menja
- polazni smeštaji ostalih časova, u režimu „doradi”

**Podešavanja (`SolveSettings`):** vremensko ograničenje, seme slučajnosti, režim i parametri koje konkretan generator razume.

**Izlaz (`Solution`):**

- smeštaj za svaki raspoređen čas: dan, početni slot, učionica
- spisak časova koje nije uspeo da rasporedi, sa razlogom za svaki
- stanje: potpun, delimičan ili nerešiv

Izlaz nema prekršenih tvrdih ograničenja. Ocenu rasporeda ne računa generator nego evaluator, da bi se različiti generatori poredili istom merom.

### Redosled izvođenja

1. Lažni generator koji svaki čas stavlja u prvi slobodan termin i ne gleda meka ograničenja. Služi da se ostatak sistema napravi i testira.
2. Sopstveni generator, lokalnom pretragom.
3. Generator nad postojećom bibliotekom, radi poređenja sa sopstvenim.

### Sopstveni generator

1. Provera: svaki čas dobija spisak mogućih mesta (dan, početni slot, učionica) koja prolaze kapacitet, tip učionice, opremu, tvrde vremenske prozore i zaključane smeštaje. Čas sa praznim spiskom znači stanje „nerešiv”.
2. Početni raspored: časovi se smeštaju redom, prvo oni sa najmanje mogućih mesta. U režimu „doradi” početni raspored je polazna verzija.
3. Popravka: dok ima konflikata, bira se čas u konfliktu i premešta na mesto sa najmanje konflikata.
4. Poboljšanje: simulirano kaljenje nad ispravnim rasporedom. Potez je premeštanje jednog časa ili zamena mesta dva časa. Potez koji bi prekršio tvrdo ograničenje se odbija, a potez koji pogoršava ocenu se prihvata sa verovatnoćom koja opada tokom pretrage.
5. Kraj: ako konflikti ostanu do isteka vremena, uklanja se najmanji broj časova potreban da ostatak bude ispravan, i oni se vraćaju kao neraspoređeni.

Jedno pokretanje je jedna pretraga u jednom procesu. Tabele zauzeća nastavnika, grupa i učionica po slotu čuvaju broj časova, pa se promena ocene računa samo nad delovima koje potez dotiče (odeljak 6).

### Merilo uspeha

Generator se poredi sa postojećim, ručno napravljenim rasporedom, koji se ocenjuje istim evaluatorom i istim težinama.

1. Ispravan: nad stvarnim podacima, ispočetka, raspoređuje sve časove bez prekršenog tvrdog ograničenja u podrazumevanom vremenu.
2. Dobar kao ručni: ocena nije gora od ocene postojećeg rasporeda.
3. Stabilan: u oko deset pokretanja sa različitim semenom svako je ispravno, a razlike u oceni su male.

Poređenje se prikazuje po pravilu, a ne samo zbirno: slotovi pauza, nastavni dani, slotovi preko dnevne granice i slotovi u vremenskim prozorima. Vremenski prozori se porede tek kad dostupnost bude uneta, jer u vreme pravljenja postojećeg rasporeda nije postojala. Uz stvarne podatke testovi koriste male primere sa poznatim najboljim rešenjem i primere koji nemaju rešenje.

### Merenje nad stvarnim podacima

Mereno 30. 12. 2026. nad zimskim semestrom 2026/27: 376 časova, 29 učionica, podrazumevane težine. Dostupnost je uneta za jednog od 98 nastavnika. Deset pokretanja ispočetka, svako po 60 sekundi i sa svojim semenom, upoređeno je sa postojećim rasporedom. Merenje se ponavlja komandom `python -m app.generator.compare`, koja podatke samo čita.

Kazna po pravilu:

| Pokretanje | Časova | Tvrdih prekršaja | Ocena | Nastavni dani | Pauze grupa | Pauze nastavnika | Vežbe pre predavanja | Dnevna granica | Van termina „želi” |
|---|---|---|---|---|---|---|---|---|---|
| Postojeći raspored | 376 | 0 | 4083 | 3324 | 273 | 228 | 146 | 88 | 24 |
| Seme 1 | 376 | 0 | 2741 | 2550 | 24 | 12 | 70 | 70 | 15 |
| Seme 2 | 376 | 0 | 2700 | 2532 | 15 | 12 | 70 | 56 | 15 |
| Seme 3 | 376 | 0 | 2712 | 2520 | 48 | 12 | 42 | 66 | 24 |
| Seme 4 | 376 | 0 | 2706 | 2508 | 54 | 4 | 51 | 74 | 15 |
| Seme 5 | 376 | 0 | 2705 | 2490 | 42 | 24 | 49 | 82 | 18 |
| Seme 6 | 376 | 0 | 2663 | 2478 | 18 | 4 | 70 | 78 | 15 |
| Seme 7 | 376 | 0 | 2691 | 2508 | 24 | 20 | 56 | 68 | 15 |
| Seme 8 | 376 | 0 | 2706 | 2514 | 33 | 0 | 60 | 84 | 15 |
| Seme 9 | 376 | 0 | 2741 | 2544 | 39 | 16 | 75 | 52 | 15 |
| Seme 10 | 376 | 0 | 2720 | 2544 | 24 | 16 | 53 | 68 | 15 |

Broj jedinica koje pravilo broji:

| Pravilo | Težina | Jedinica u postojećem | Jedinica u generisanom, prosek | Najmanje – najviše |
|---|---|---|---|---|
| Nastavni dani | 6 | 554 | 420 | 413 – 425 |
| Pauze grupa | 3 | 91 | 11 | 5 – 18 |
| Pauze nastavnika | 4 | 57 | 3 | 0 – 6 |
| Vežbe pre predavanja | 1 | 146 | 60 | 42 – 75 |
| Dnevna granica | 2 | 44 | 35 | 26 – 42 |
| Van termina „želi” | 1–5 | 8 | 5 | 5 – 8 |

Ocena po vremenskom ograničenju, pet semena za svako:

| Ograničenje | Najbolja | Medijana | Najgora |
|---|---|---|---|
| 10 s | 2804 | 2880 | 2925 |
| 15 s | 2763 | 2823 | 2859 |
| 30 s | 2723 | 2752 | 2803 |
| 60 s | 2700 | 2706 | 2741 |
| 120 s | 2622 | 2659 | 2663 |
| 240 s | 2607 | 2619 | 2632 |

Sva pokretanja, i najkraća, raspoređuju svih 376 časova bez tvrdog prekršaja.

Odluke:

1. Ispravan: jeste. Svako od deset pokretanja raspoređuje sve časove bez tvrdog prekršaja u podrazumevanom vremenu.
2. Dobar kao ručni: jeste. Ocena je od 2663 do 2741 prema 4083 postojećeg rasporeda, i bolja je po svakom pravilu.
3. Stabilan: jeste. Raspon ocena je 78, oko 3 % ocene.
4. Podrazumevano vremensko ograničenje ostaje 60 sekundi. Dvostruko vreme popravlja ocenu za manje od 2 %, a četvorostruko za oko 3 %.
5. Više pretraga sa različitim semenom se ne uvodi. Najbolje od deset pokretanja po 60 sekundi (2663) nije bolje od jednog pokretanja od 120 sekundi.
6. Čist Python je dovoljno brz. Posle 10 sekundi raspored je ispravan i bolji od postojećeg, a dalje vreme donosi sve manje.

Težine nisu menjane. Šta generator plaća za bolju ocenu, na pokretanju sa semenom 6:

- nijedan čas nije na mestu iz postojećeg rasporeda, a 13 ih je u istoj učionici;
- časova koji se završavaju posle 18:15 je 83, a u postojećem rasporedu 55. Časova koji počinju u 9:15 je 31, a u postojećem 79;
- parova nastavnika i dana sa nastavom je 180 prema 252, a parova grupe i dana 232 prema 302.

Generator, dakle, smanjuje broj nastavnih dana i pauze tako što nastavu pomera ka večeri, jer nijedno pravilo ne razlikuje jutarnji termin od večernjeg. Zato je dodato pravilo „Doba dana”, za sada sa težinom 0: kasni termini se broje uz ocenu, a smer i težina se određuju pregledom generisanog rasporeda (#125).

Pitanja o prevođenju prioriteta u težinu, normalizaciji kazne po opterećenju i koeficijentu pravila „tesno” (#94) ostaju otvorena dok dostupnost ne bude uneta za više nastavnika: želje jednog nastavnika nose 15 do 24 od oko 2700 poena, pa se na njima ništa ne vidi.

## 9. Otvorena pitanja

| Pitanje | Trenutno stanje |
|---|---|
| Ko određuje koje grupe slušaju koji čas | Pretpostavka: to je ulazni podatak. Čeka potpune podatke. |
| Odakle stižu učionice, grupe i broj studenata | Nema ih u privremenom fajlu. Traže se od fakulteta. Do tada se kapacitet meri u grupama (odeljak 4.4). |
| Ponašanje pri ponovnom uvozu | Za sada se baza briše, a dok je neki semestar pokrenut uvoz se odbija. Zabrana važi dok ne postoji uvoz koji dopunjuje postojeće podatke. On je potreban najkasnije kad se naredna školska godina uvozi pored pokrenutog semestra. |
| Zamena dana | Subota po rasporedu drugog dana se ne vodi. Traži odluku da li je subota radni dan semestra i kako je prikazi pokazuju. |
| Zahtevi nastavnika | Nastavnik bi sam našao termin i učionicu i poslao zahtev administratoru. Dolazi posle prijave i uloga, ako bude potrebno. |
| Neslaganje broja termina u privremenom fajlu | Za 23 predmeta zbir dodeljenih termina se razlikuje od broja na predmetu. Uvoz prijavljuje upozorenje. |
| Da li je fond časova po terminu ili ukupan | Pretpostavka: po terminu. |
| Koja biblioteka za generator radi poređenja | Nije izabrana. Sopstveni generator je prvi (odeljak 8). |
| Težine mekih ograničenja | Početne vrednosti su u odeljku 4.4. Doteruju se prema prvim generisanim rasporedima. |
| Opšti CSV uvoz sa mapiranjem kolona | Ideja za kasnije. |

## 10. Organizacija rada

- Metodologija je Kanban, na tabli GitHub Projects uz ovaj repozitorijum. Najviše dva zadatka su istovremeno u radu.
- Prekretnice prate faze projekta: specifikacija, implementacija, bezbednost, testiranje, analiza arhitekture, uputstva.
- Zadatak je uspravan isečak sa vidljivim rezultatom i kriterijumima prihvatanja.
- Oznake na zadacima kazuju kom ispitnom predmetu i kojoj komponenti zadatak pripada.
- Svaki zadatak ima svoju granu i zahtev za spajanje. Spajanje traži da provere prođu.
