# Istoric versiuni

Toate versiunile publice ale Monitorului Dunărea sunt documentate aici. Proiectul
folosește versiuni semantice, iar tag-ul Git corespunzător este proba exactă a
codului lansat.

## Unreleased

- documentația Monitorului Dunărea se deschide local cu `npm run docs` în
  Letopiseț. [Metoda 0.15](docs/adoption.md) păstrează contractele API și de
  calcul, planul și dovezile în notele datate din `ops/` și verificările
  locale înainte de publicare. [Dovada adoptării](ops/method-and-letopiset-2026-12-30.md).

- fluxul agenților păstrează ICE → Spec → Plan și documentația README/DEPLOY/ops:
  AGENTS canonic, import explicit în CLAUDE, contract corect al verificărilor,
  review independent și autoritate pentru commit/push coerent prin verificările
  normale, fără deploy implicit. [Acceptanță, plan și dovezi](ops/agent-workflow-repair-evidence-2026-09-13.md).

- auditul de prospețime și verificările release-ului din 12 septembrie sunt
  urmărite în [dovada locală/live](ops/source-freshness-evidence-2026-09-12.md).

- receipt-ul de release este integrat în `ops/write_build_revision.py` prin
  copia canonică Ops `ops/write-release-receipt.mjs`, fără port Python sau
  modificarea scriptului Forge: `.release-receipt.json` este gitignored,
  păstrează SHA-ul checkout-ului și declară `artifacts: {}` pentru site-ul
  Python/static fără build; stdout rămâne SHA-ul capturat de Forge, iar logul
  receipt-ului merge pe stderr. Node este necesar la pregătire și în teste;
  mecanismul este verificat local și live în deployment-ul Forge `77396437`,
  cu receipt-ul în release, 152 de teste reușite și SHA identic în runtime.
  [Dovadă și mapping](ops/release-receipt-evidence-2026-09-10.md).

- contract public pentru consumatorii API-ului în [API.md](API.md): unitățile pe
  sufixe (`_m3s` debit, `_cm` cotă, `_km3` volum, `percentila` ca rang P0–P100),
  fusul orar al câmpurilor doar-dată față de marcajele cu decalaj propriu al
  sursei, semnificația exactă a lui `stale` și `cache_age_s`, registrul de
  proveniență cu regula dependențelor, distincția `requested_start` ≠
  `effective_start` și tabelul stărilor de eroare;
- un test cu dependență ascunsă de ceas este reparat: fixtura HydroWeb măsura
  vechimea față de ceasul real, deci suita a început să pice pe 2026-09-08, la
  ziua 36 din pragul de 35, fără nicio schimbare de cod; data este acum fixată
  cu același tipar ca testul EDO vecin, iar suita a fost reverificată cu ceasul
  împins cu +30, +90 și +365 de zile;
- `robots.txt` servit de Cloudflare Managed Content intră în inventarul de edge:
  nu există în repo, declară `search=yes,ai-train=no,use=reference` cu `Allow: /`
  și blochează crawlerele de antrenare, iar fiind generat la edge se poate
  schimba fără commit sau deploy — deci se recitește la fiecare verificare a
  suprafeței publice;
- inventarul suprafeței publice, confirmarea că ruta AI publică nu poate porni
  un apel plătit, prospețimea surselor verificată cu monitorul existent și
  reconcilierea mailului de recovery cu manifestul sunt consemnate în
  [nota din 9 septembrie](ops/api-surface-and-recovery-review-2026-09-09.md);

- documentația DevOps este adoptată pentru particularitățile Danube: entrypoint
  [AGENTS.md](AGENTS.md), runbook-ul existent și indexul `ops/` leagă referința
  Ops, transporturile/API-ul curent, proprietarii hostului comun, efectele
  comenzilor și probele de deploy; retenția și exemplele istorice sunt
  reconciliate. [Dovadă și verificări](ops/devops-adoption-evidence-2026-09-06.md).

- disciplina de runtime decisă de Ops pentru hostul Forge comun limitează
  explicit ambele rădăcini de release la cel mult două directoare, cu un
  pruner fail-closed care păstrează release-ul activ și cel mai nou rollback;
- configurația logrotate source-owned este unicul proprietar al celor două căi
  Danube și al tuturor logurilor PM2 de pe host, zilnic sau la 20 MiB, cu 14
  generații/14 zile, compresie întârziată și `copytruncate`; modulul duplicat
  `pm2-logrotate` este retras de pe host;
- un singur monitor de presiune pentru hostul fizic comun folosește pragurile
  80% warning, 90% critical și sub 75% recovery, re-alertează la șase ore și
  trimite o singură tranziție de recovery prin transportul Cloudflare existent;
- testele acoperă limitele de ștergere, dry-run-ul, release-ul activ, pragurile,
  escaladarea, re-alertarea, histerezisul și starea locală owner-only.

## [v1.1.5](https://github.com/0x730/dunarea/tree/v1.1.5) — 2026-12-30

- [Buletine zilnice INHGA](ops/live-data-review-2026-12-30.md#inhga-daily-archive-ice-and-plan).
  Data vine din titlul verificat al articolului, inclusiv când adresa
  repetă o zi anterioară. Se recunosc atât Baziaș, cât și Bazias.
  Arhiva caută și linkul publicat când adresa obișnuită răspunde 404.
  Un răspuns întârziat din arhivă nu mai poate șterge o măsurătoare.

## [v1.1.4](https://github.com/0x730/dunarea/tree/v1.1.4) — 2026-12-30

- În pagina România, [istoricul CNE Cernavodă și debitele afluenților](ops/live-data-review-2026-12-30.md#mobile-correction-ice-and-plan)
  încap pe ecranul telefonului. Până la 640 px, fișele cu etichete și
  surse folosesc lățimea disponibilă. Pe ecranele mai mari se păstrează
  tabelul cu derulare proprie.

## [v1.1.3](https://github.com/0x730/dunarea/tree/v1.1.3) — 2026-12-30

- [Verificarea surselor din 30 decembrie](ops/live-data-review-2026-12-30.md)
  restabilește hărțile de zăpadă și umiditate a solului prin catalogul
  Copernicus SFEOS. ANAR distinge o perioadă fără comunicat de o eroare de
  preluare și păstrează negația când volumul este insuficient.
  Raportul SNN din 11 noiembrie descrie doar programul anunțat.
  O copie expirată HydroWeb nu mai susține un semnal satelitar. Bilanțul
  arată și când GRACE provine din cache expirat.

- debitul INHGA de la Baziaș se citește și când buletinul îl scrie direct
  („a fost 1600 m³/s”, din 25 septembrie), în locul formei „la valoarea de”;
  pagina afișa „Buletinul INHGA nu a putut fi citit”. Diagnoza se oprește la
  fraza ei, deci nu mai preia valoarea din fraza de prognoză sau din fraza
  următoare; tendința `staționar` și „în ușoară creștere/scădere” sunt citite,
  iar variantele „ȋ” și „ӑ” chirilic sunt normalizate. Un buletin datat fără
  debit extras este `unknown` dacă e de azi sau de ieri. Un buletin mai vechi
  rămâne `stale`. Interfața indică lipsa valorii.
  Arhiva zilnică se completează la fiecare ciclu de mentenanță (ultimele
  14 zile), iar zilele eșuate se reîncearcă, în loc să rămână goluri până la un
  warmup complet;
- monitorul de prospețime ține minte ce a alertat: e-mail la probleme noi,
  reamintire săptămânală cu data începutului incidentului și o singură revenire,
  în locul unui e-mail zilnic pentru același gol Gönyű; o întârziere care
  avansează zilnic nu mai e o problemă nouă, iar un e-mail refuzat nu șterge
  memoria;
- ruptura INHGA↔model arată variația ambelor serii față de săptămâna
  anterioară și o prezintă drept posibil tranzitorie numai când modelul
  independent s-a mișcat cu cel puțin 15 %, iar măsurătoarea în același sens;
  verdictul și pragurile rămân aceleași;
- monitorul de presiune a hostului măsoară jurnalul systemd cu `du` pe
  directoarele jurnalului, ca Ops 0089, nu cu `journalctl --disk-usage`, care
  ca utilizator neprivilegiat număra doar o parte; un jurnal nemăsurabil este un
  warning și nu mai oprește verificarea de disk și inode.
  [Revizie, acceptanță și dovezi](ops/live-data-review-2026-09-26.md).

## [v1.1.2](https://github.com/0x730/dunarea/tree/v1.1.2) — 2026-09-13

- toate cererile către `hidro.ro` folosesc `INHGA_HTTP_TIMEOUT_S`, peste
  strângerea de mână TLS măsurată la 9–40 s: buletinul INHGA publicat nu mai
  ajunge livrare de rezervă din cauza bugetului implicit de 25 s, nici în calea
  de arhivă unde un timeout scria `None` în cache-ul permanent al zilei;
- sarcina de întreținere `inhga` întoarce rezultatul refreshului, deci o livrare
  din snapshot raportează `failed`, uniform cu celelalte taskuri; pentru această
  condiție monitorul zilnic raportează `failed` în locul lui `stale`, cu același
  volum de alerte și același cod de ieșire;
- `/api/health.maintenance` declară explicit regula în [API.md](API.md#5-prospețime);
- observația Gönyű veche de 13.08 rămâne un gol real la sursă, detectat corect;
  toleranțele nu se schimbă.
  [Diagnostic, măsurători și dovezi](ops/source-freshness-incident-2026-09-13.md).

## [v1.1.1](https://github.com/0x730/dunarea/tree/v1.1.1) — 2026-09-12

- verifică separat vechimea observațiilor și livrarea cache-ului; un feed mixt
  poate fi `partial_stale`, iar stațiile afectate sunt enumerate în interfață
  și în monitorul zilnic existent;
- păstrează metadatele surselor în rapoartele compuse și invalidează numai
  cache-urile rapoartelor cu schemă schimbată;
- izolează erorile taskurilor de mentenanță, expune starea lor în health și
  reîncearcă taskurile zilnice eșuate la următorul ciclu;
- refresh-ul browserului așteaptă toate panourile, limitează cererile la 45 s,
  suspendă polling-ul în taburi ascunse și reîmprospătează la revenire.

## [v1.1.0](https://github.com/0x730/dunarea/tree/v1.1.0) — 2026-09-01

- monitor nou de prospețime a surselor (`ops/source_freshness.py`): citește de
  pe instanța locală auto-evaluările aplicației (flagurile `stale`, erorile din
  `/api/overview`, vârsta raportului de anomalii din `/api/health`), iese
  non-zero la orice incident și, cu `--alert`, enumeră sursele vinovate într-un
  e-mail Cloudflare Email Sending — lecția incidentului Hydroinfo, în care o
  sursă a servit o săptămână un snapshot marcat `stale` fără ca cineva să afle;
- transportul de e-mail este extras în `_send_email` și partajat cu monitorul
  de backup, cu același contract strict de acceptare (destinatar în `delivered`
  sau `queued`, bounce permanent = eșec) și același fișier de configurare 0600
  (numai grupul de chei de alertă, fără cheile S3);
- job Forge `2120262` instalat la `09:25 UTC` rulează verificarea zilnic;
  dovada fiecărei rulări se scrie în secțiunea `sourceFreshness` a fișierului
  de status, lângă secțiunile de backup;
- testele fixează contractul: colectarea recursivă a flagurilor `stale` cu
  calea JSON, categorii publice de eșec fără detalii upstream, template HTML
  autonom cu escape și limită de dimensiune, alertă trimisă numai la incident
  (sau la `--test-alert`), validarea bazei URL și refuzul cheilor legacy.

## [v1.0.9](https://github.com/0x730/dunarea/tree/v1.0.9) — 2026-09-01

- Hydroinfo (OVF Ungaria) își reînnoise certificatul TLS pe 25.08.2026, dar
  serverul lor trimite alt intermediar decât emitentul real al certificatului;
  fetch-ul pica la verificare și tabelul Dunării rămânea blocat pe snapshotul
  din 25 august, marcat `stale`;
- `http_get` primește ancore CA suplimentare per host: intermediarul corect
  (din AIA) și rădăcina „e-Szigno RSA TLS Root CA 2025" cross-semnată de
  „Microsec e-Szigno Root CA 2009" din depozitul de sistem — lanțul se închide
  cu verificare TLS completă, fără `verify=off`;
- testele fixează contractul: verificarea rămâne `CERT_REQUIRED` cu
  `check_hostname`, ancorele sunt prezente, iar celelalte hosturi rămân pe
  depozitul implicit al sistemului.

## [v1.0.8](https://github.com/0x730/dunarea/tree/v1.0.8) — 2026-08-30

- `/api/raport` livrează imediat ultimul snapshot complet și mută
  reîmprospătarea potențial lentă în fundal, single-flight, astfel încât o
  expirare simultană a surselor nu mai ține cererea deschisă peste timeoutul
  proxy-ului;
- snapshoturile expirate sunt marcate explicit prin `livrare_snapshot`, iar un
  cache inițial gol răspunde rapid cu `503` și `Retry-After` până când warmup-ul
  finalizează prima copie;
- warmup-ul și watcherul de mentenanță pregătesc periodic snapshotul în afara
  firelor HTTP, iar testele acoperă livrarea imediată, refreshul concurent și
  contractul retryabil pentru cache rece.

## [v1.0.7](https://github.com/0x730/dunarea/tree/v1.0.7) — 2026-08-28

- alertele de recovery trimise prin Cloudflare includ acum un template HTML
  autonom, cu stiluri inline și stări vizuale distincte pentru fresh, stale,
  missing și failure;
- fiecare mesaj păstrează fallbackul plain-text, nu încarcă imagini, fonturi sau
  CSS extern și escapează valorile obiectului înainte de randarea HTML;
- testele fixează contractul multipart, diferențierea incidentelor, lipsa
  resurselor externe și limita de dimensiune a template-ului.

## [v1.0.6](https://github.com/0x730/dunarea/tree/v1.0.6) — 2026-08-28

- alerta operațională pentru backup migrează de la Scaleway TEM la API-ul REST
  Cloudflare Email Sending, cu token separat `Email Sending: Edit` și expeditor
  pe domeniul `0x730.com` deja onboarded; `dunarea.info` nu devine domeniu de
  email;
- răspunsul Cloudflare este acceptat numai dacă destinatarul apare în
  `delivered` sau `queued`, iar bounce-ul permanent și răspunsurile ambigue sunt
  eșecuri;
- monitorul nu mai trimite a doua alertă după ce alerta incidentului a fost deja
  acceptată înaintea ieșirii non-zero;
- `0x730.com` a fost citit ca activ pentru Email Sending, iar testul controlat
  cu tokenul separat a primit starea `delivered` sau `queued`; operatorul a
  confirmat mesajul în inbox. Configurarea, deploy-ul și testul post-deploy
  rămân porți distincte.

## [v1.0.5](https://github.com/0x730/dunarea/tree/v1.0.5) — 2026-08-28

Contractele publice corectate după doctorul flotei:

- pagina de start declară canonicalul exact `https://dunarea.info/`;
- `/sitemap.xml` răspunde cu sitemap XML valid pentru cele șapte vederi publice,
  în locul răspunsului JSON 404;
- testele verifică markup-ul, schema/URL-urile sitemapului și răspunsurile GET/
  HEAD cu MIME XML;
- documentația consemnează primele rulări reușite ale joburilor Forge `2117004`
  și `2117005`, prospețimea obiectului și acceptarea API a testului TEM, fără
  afirmație despre primirea în inbox.

## [v1.0.4](https://github.com/0x730/dunarea/tree/v1.0.4) — 2026-08-27

Reconciliere operațională după verificarea independentă a flotei:

- Quick Deploy rămâne dezactivat, iar runbook-ul numește precis fluxul în doi
  pași: push curat, urmat de invocarea explicită a deploy-ului prin Forge API;
- documentația reflectă joburile Forge instalate `2117004` și `2117005`, proba
  manuală criptată și faptul că primele execuții programate sunt încă în așteptare;
- proba TEM se oprește la acceptarea API și nu pretinde primire în inbox;
- `ops/verify_deploy.sh` folosește un singur workspace `mktemp -d`, eliminat prin
  trap la ieșire normală, eroare sau semnal, fără căi temporare predictibile.

## [v1.0.3](https://github.com/0x730/dunarea/tree/v1.0.3) — 2026-08-27

Remediere operațională pentru recovery și contractele publice:

- copia SQLite WAL-aware existentă este compusă cu criptare autentificată,
  upload privat Spaces, read-back de mărime/SHA, retenție Danube-only și cleanup;
- monitorul independent poate alerta prin Scaleway TEM, iar drill-ul restaurează
  numai într-o copie temporară și măsoară RPO/RTO;
- `/api/health.buildSha` este legat de checkout-ul Forge activ;
- `/.well-known/security.txt` publică contactul canonic cu MIME `text/plain`;
- Quick Deploy este dezactivat; după push, producția este pornită numai printr-o
  invocare explicită a deploy-ului Forge API în sesiunea proprietarului.

Testul parserului GRDC ocolește explicit cache-ul persistent de runtime, astfel
încât poarta Forge verifică fixture-ul izolat și rămâne deterministă pe server.

## [v1.0.2](https://github.com/0x730/dunarea/tree/v1.0.2) — 2026-08-27

Release candidate respins corect înainte de activare: testul GRDC folosea un
rezultat vechi din cache-ul persistent în locul fixture-ului temporar. Producția
nu a rulat această revizie; corecția și remedierea sunt publicate în `v1.0.3`.

## [v1.0.1](https://github.com/0x730/dunarea/tree/v1.0.1) — 2026-08-11

Patch de securitate pentru suprafața publică și transportul către surse:

- excepțiile upstream sunt publicate numai ca reason codes stabile, fără căi,
  URL-uri semnate sau fragmente din răspunsurile terțe;
- redirecturile cererilor HydroWeb autentificate rămân strict pe hostul oficial,
  HTTPS și portul 443;
- a fost eliminată complet facilitatea nefolosită care putea dezactiva
  verificarea certificatelor TLS;
- testele de regresie acoperă explicit cele trei bariere.

## [v1.0.0](https://github.com/0x730/dunarea/tree/v1.0.0) — 2026-08-11

Prima versiune publică de producție, disponibilă la
[dunarea.info](https://dunarea.info/).

- agregă și explică datele hidrologice, meteorologice, satelitare și energetice
  din sursele oficiale documentate în [METODE.md](METODE.md);
- publică proveniența, prospețimea, limitele și datele lipsă fără a transforma
  absența unei probe într-o concluzie;
- include pagina dedicată României și CNE Cernavodă, raportul JSON arhivabil și
  exporturile CSV;
- rulează prin Laravel Forge pe un server Hetzner existent, în spatele
  Cloudflare Full (strict), cu origine restricționată, rate limiting și backup
  SQLite verificat;
- include identitatea text, faviconul și corecțiile de prospețime pentru RHMZ,
  EDO, ERA5 și sursele satelitare validate la lansare.
