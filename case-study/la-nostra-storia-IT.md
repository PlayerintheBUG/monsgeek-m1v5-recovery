# MonsGeek M1 V5 TMR ISO (dev_id 4211) — Storia completa del recupero

**Data:** 3 dicembre 2026 · **Esito: ✅ SUCCESSO** — tastiera reflasheada e funzionante
(`38ee:0040`, tutti i tasti). Scritta dall'agente (Mistral Vibe) con la supervisione
e il lavoro manuale del proprietario (the owner).

---

## 1. Come abbiamo iniziato: il brick

La tastiera (MonsGeek M1 V5 **TMR** ISO, switch magnetici, finish "black gradient")
era **brickata**: collegata al PC, crash-loopava sull'USB ogni ~500 ms senza mai
enumerare. Log kernel tipico:

```
usb 1-5.2: new full-speed USB device number 39
usb 1-5.2: device descriptor read/64, error -32   ← il device muore leggendo i descrittori
usb 1-5.2: attempt power cycle
usb 1-5.2: Device not responding to setup address.
usb 1-5.2: device not accepting address 41, error -71
usb 1-5.2: unable to enumerate USB device          ← e ricomincia da capo
```

**Come ci siamo arrivati:** il proprietario aveva provato a "sistemarla" flashando un
firmware **v402** preso per una MonsGeek **M1W/M1 V5 di dev_id 2679** (pacchetto del
repo `heeen/monsgeek-akko-linux`) **dopo** un factory reset fallito. Il flash era
avvenuto **solo sulla regione app** (`0x08005000`) via IAP vendor. Risultato: app
presente ma incompatibile/config sporca → crash-loop.

La catena logica iniziale:
- l'app morta non può gestire le scorciatoie da tastiera → niente vie software;
- l'unico ingresso residuo è l'hardware: il **BOOT0** del MCU (AT32F405/RongYuan
  RY5088) che forza il **ROM DFU** della mask ROM (`2e3c:df11`);
- ma prima di scrivere qualsiasi cosa: **dump completo** e verifica di ogni ipotesi.

## 2. La fase di ricerca (7+7 LLM in parallelo)

Per non fidarci di un solo modello, il proprietario ha preparato briefing e proposte
e li ha dati in pasto a **7 LLM nel round 1** e **7 nel round 2** (ChatGPT, Claude,
Gemini 4, Grok, Lumo, Perplexity, Qwen 3.8), conservando tutto in
`02-llm-round1-e-round2/`. Io (Vibe) verificavo ogni affermazione contro fonti
reali: sorgente dfu-util, disassembly dell'IAP, repo `dot-agi/ry5088-flasher`,
`echtzeit-solutions/monsgeek-akko-linux`, manuali AT32.

**Convergenza raggiunta (proposal v3, in `01-report-e-procedure/`):**
1. ROM DFU via ponte BOOT0→3.3V all'inserimento USB;
2. doppio dump 256KB **prima** di qualsiasi scrittura;
3. **minimal-first**: cancellare solo la regione app (70 pagine), preservare
   IAP + user data + calibrazione TMR;
4. reflash **esclusivamente** con il pacchetto ufficiale V501 del dev_id 4211 su Windows;
5. mai mass-erase, mai unprotect, mai firmware/calibrazione del donore.

**Scoperte tecniche chiave verificate in questa fase:**
- **Logica di boot dell'IAP confermata a livello istruzione** (disassembly del donore
  + literal pool): `boot_mode=1` (resta in IAP) ⇐ (mailbox `0x08004800` == `0x55AA55AA`)
  OPPURE (chip-ID a `0x08005000` ≠ `"AT32F405 8KMKB"`). Il `cbnz` a `0x080012be`
  chiudeva l'ambiguità del pseudocodice: memcmp uguale→avvia app, diverso/cancellato
  → resta nel bootloader.
- **Auto-erase dell'IAP**: entrando in boot mode, l'IAP chiama `0x08000420` (unlock,
  70 erase da `0x08005000`, lock) **prima** dell'init USB. Confermato anche da una
  fonte esterna indipendente ("il bootloader cancella l'intera regione applicativa
  prima di inizializzare USB — non si torna indietro").
- **Quirk dfu-util 0.11** (verificati sul sorgente, master + tarball):
  - il CRC del suffisso è `~crc32(file[0:-4])` (niente XOR finale);
  - il target prefix DfuSe è di **274 byte** (non 271 come da spec ST teorica) con
    `dwNbElements` a offset 270 — i nostri file ci rispettavano, lo script
    `make_config_erase_dfu.py` di heeen NO (non rigenerare!);
  - **il container deve avere `bcdDFU=0x011A` nel suffisso** (non `0x0100`): il primo
    tentativo di download è stato rifiutato con "Only DfuSe file version 1.1a is
    supported" — **prima di toccare il device**. Patchata a caldo la riga del CRC
    ricalcolato (vedi `04-artefatti-dfu/CHECKSUMS.txt` per gli hash finali);
  - dfu-util emette **ERASE (0x41) per ogni pagina 2KB** prima di scrivere ogni chunk
    (dfuse.c), quindi l'erase vero lo fa il chip su comando, non "scrivere 0xFF";
  - il device riporta `wTransferSize=2048`; noi abbiamo forzato `-t 1024` (più sicuro).

## 3. L'esecuzione (timeline reale del 3/12)

| Ora | Azione | Esito |
|---|---|---|
| 14:32 | Foto PCB (in `04-artefatti-dfu/foto-PCB-BOOT1-e-J2.jpg`): MCU `RY5088 SC42C-000`, header 5 pin (silk J2, **foro quadrato = pin 1 = 3.3V**), pad tondo silk **BOOT1** + pad TX | pad identificati |
| 15:46 | Test porta: tastiera su porta posteriore mobo → `usb 1-12` (nessun hub) e crash-loop atteso | ✓ |
| ~16:10 | Multimetro (nero su GND dell'header): foro quadrato J2 = **3.277V** ✓, pad BOOT1 = **0.010V** ✓ | pad confermati elettricamente |
| 16:15 | Ponte con **graffetta** BOOT1↔3.3V mentre si inserisce il cavo → **`2e3c:df11` "Artery-Tech DFU in FS Mode"**! Graffetta rilasciata subito | 🎉 ROM DFU |
| 16:16 | `dfu-util -l`: alt0 = `@Internal Flash /0x08000000/128*002Kg` (256KB), alt1 = Option bytes (mai toccati). Permessi via `chmod 666` + regola udev | ✓ |
| 16:18 | **Dump 1** completo 256KB → 262144 B esatti, vettori plausibili | ✓ |
| 16:19 | **Dump 2** → `cmp` = **byte-identici**. Analisi (vedi §4) | ✓ |
| 16:26 | **Tentativo erase #1** → rifiutato da dfu-util (`bcdDFU 0x0100≠0x011A`), nessuna scrittura | patch |
| 16:2x | **Erase app** con file patchato: fase "Erase" 70 pagine al 100%, "Download done", exit 0 | ✓ |
| 16:2x | **Read-back**: app tutta 0xFF; IAP, user data, calibrazione, coda **byte-identici** al dump | ✓ |
| 16:26 | Ricollegamento senza ponte → **`3151:502A` "USB KEYBOARD BOOT" enumerato pulito e stabile** (una sola enumerazione, driver HID agganciato, zero errori) | 🎉 Step 5 superato |
| ~16:3x | **Windows**: copiato il pacchetto ufficiale, `ry_upgrade.exe` → flash **V501** | ✓ |
| 16:40 | (dopo riavvio PC) La tastiera enumera **`38ee:0040`** con tutte le interfacce HID | 🎉 **RIPRISTINATA** |

**Il proprietario sta scrivendo questo archivio DALLA MONSGEEK.**

## 4. Cosa conteneva la flash (dal dump pre-scrittura)

| Regione | Range | Stato al dump | Dopo il recupero |
|---|---|---|---|
| IAP bootloader | `0x08000000–0x04FFF` | **identico al donore** (0/20480 byte differenti) | **preservato byte-per-byte** |
| Flag mailbox | `0x08004800` | `0xFFFFFFFF` | toccato solo dall'IAP, non da noi |
| App (fw v402 difettoso) | `0x08005000–0x27FFF` | magic `AT32F405 8KMKB` + codice | **cancellata** (70 pagine) |
| User data (config/keymap) | `0x08028000–0x2FFFF` | dati strutturati | **preservata** (non è servito cancellarla) |
| Zona non classificata | `0x08030000–0x31FFF` | tutto 0xFF | intatta |
| **Calibrazione TMR** | `0x08032000–0x377FF` | dati validi per-tasto | **preservata 100%** |
| Coda flash | `0x08037800–0x3FFFF` | tutto 0xFF | intatta |

FAP (protezione lettura): **disattivata** (dimostrato dal fatto che il dump ha
restituito dati reali). Non abbiamo mai usato `:unprotect`, `:mass-erase` o alt=1.

## 5. Perché questi passaggi (il ragionamento, in breve)

- **Perché il ROM DFU e non l'IAP?** L'IAP (`3151:502A`) richiede di entrare in boot
  mode, cosa che normalmente fa l'app con un comando HID — e l'app era morta. Il ROM
  DFU della mask ROM (`2e3c:df11`) si attiva con BOOT0 alto al reset: indipendente da
  qualsiasi firmware. In più il ROM DFU **non cancella nulla** da solo (l'IAP sì!).
- **Perché il dump prima?** Regola assoluta: non si scrive mai su un device senza
  backup completo e verifica della diagnosi. Il dump ha anche confermato FAP assente,
  IAP identico al donore, e la posizione esatta del problema.
- **Perché cancellare tutta l'app e non solo il magic?** Erase di pagina = unità
  minima su NOR flash (2KB); erasere solo 2KB sarebbe bastato a invalidare il magic,
  ma l'erase completo delle 70 pagine rende lo stato deterministico e coincide con
  ciò che l'IAP avrebbe fatto da solo. Costo identico, meno incognite.
- **Perché NON cancellare user data e calibrazione?** La calibrazione è fisica
  (magneti di QUESTA unità): non esiste download che la ripristini. User data: il
  minimal-first dice "solo se il dump dimostra corruzione o se il ripristino
  fallisce" — non è servito.
- **Perché il tool ufficiale su Windows per il reflash?** Il V501 del dev_id 4211 non
  è pubblicato sul cloud (`iot_driver`), esiste solo il pacchetto locale cifrato
  (`x1`) che solo `ry_upgrade.exe` sa decifrare e scrivere col protocollo giusto
  (mailbox, magic, reboot). Reinventarlo sarebbe stato peggio.

## 6. Epilogo: dump V501 e kit autosufficiente (pomeriggio del 3/12)

Con la tastiera di nuovo viva (e the owner che ci scrive), l'ultimo obiettivo dichiarato era
trasformare il kit in un **punto di ripristino completo**, senza più dipendere da Windows:

1. **Rientro in ROM DFU** (stesso ponte graffetta BOOT1↔J2 — funziona ogni volta) e
   **doppio dump** da 256 KB: le due letture sono identiche
   (`03-dump-flash/v501_post_restore_full_*.bin`, sha256 `b17898b5…`).
2. **Confronto col dump pre-brick**: IAP e flag page **byte-identici** (ry_upgrade non li
   tocca); app riscritta con V501; user data (408 B) e calibrazione (blocco per-tasto,
   `0x18`→`0x3f`) cambiate — **perché è the owner stesso che, dopo il reflash, ha
   ricalibrato e modificato le impostazioni**. Il nuovo dump è quindi lo snapshot
   fedele dello stato funzionante attuale.
3. **Ispezione V501**: magic `AT32F405 8KMKB` a `0x08005000`, vettori SP `0x200126F0` /
   reset `0x080054F9`, codice fino a ≈`0x08026000`, stringhe **`M1 V5 HE BT1`** e
   `MonsGeek Keyboard` (HE = Hall Effect: conferma definitiva della variante magnetica).
4. **Nuovi artefatti** in `07-kit-di-ripristino/`: `restore_v501_app.dfu` (sola app),
   `restore_v501_userdata.dfu`, `restore_v501_calib.dfu` e il combinato
   **`restore_working_v501.dfu`** (3 elementi in un contenitore: app+config+calib).
   Verifica strutturale completa alla dfu-util (magic, size, target, elementi, bcdDFU,
   CRC) e **rigenerazione byte-identica** di tutti i file con `make_dfuse.py`, esteso
   con la modalità `--multi`.
   ⚠️ Mai testati *scrivendo* sulla tastiera (era viva e non c'era motivo di rischiare):
   la struttura è verificata, il contenuto proviene da un dump verificato doppio.
5. Da qui in poi, un eventuale brick dell'app si risolve **tutto su Linux**: DFU →
   `erase_app.dfu` → `restore_v501_app.dfu` → riavvio. Windows serve solo se un giorno
   Akko publishes un firmware più nuovo.

## 7. Mappa dell'archivio

```
MonsGeek-M1V5-recupero/
├── 00-STORIA.md                        ← questo file
├── 01-report-e-procedure/
│   ├── M1V5-TMR-brick-report.md        (report tecnico completo, 13 sezioni)
│   ├── M1V5-TMR-recovery-proposal.md   (proposal v3 FINALE con livelli di evidenza)
│   └── M1V5-round2-verdict.md          (risposte alle 10 domande dei revisori + foto PCB)
├── 02-llm-round1-e-round2/             (TUTTO il materiale dei 7+7 LLM)
│   ├── chatgpt.txt claude.txt          (prompt del round 1)
│   ├── grok.txt lumo.md Perplexity.txt qwen3.8.txt Gemini.pdf  (risposte round 1)
│   ├── revisioni/                      (round 2: chatgpt, gemini, grok, lumo, qwen, nota utente)
│   ├── gemini4/                        (review + recovery-proposal-v3 di Gemini 4)
│   └── M1V5-TMR-recovery-proposal.md   (versione v2 STORICA data ai revisori)
├── 03-dump-flash/
│   ├── m1_dump_full_1.bin              (dump 256KB pre-scrittura, lettura 1)
│   ├── m1_dump_full_2.bin              (dump 256KB pre-scrittura, lettura 2 — identica)
│   ├── v501_post_restore_full_1.bin    (dump 256KB POST-ripristino: V501+ricalibrazione, lettura 1)
│   ├── v501_post_restore_full_2.bin    (lettura 2 — identica, sha256 b17898b5…)
│   ├── SHA256SUMS  LEGGIMI.txt
├── 04-artefatti-dfu/
│   ├── erase_app.dfu                   (patchato bcdDFU=0x011A — usato con successo)
│   ├── erase_userdata.dfu              (patchato — MAI usato, non ne è valsa la pena)
│   ├── iap_donor.bin                   (IAP del donore, per confronto — MAI scritto)
│   ├── CHECKSUMS.txt  foto-PCB-BOOT1-e-J2.jpg
├── 05-firmware-ufficiale/
│   └── ID4211_..._V501_83KEY{.zip,/}   (pacchetto ufficiale usato il 3/12)
├── 06-log-kernel/
│   └── enumerazione-2026-12-03.log     (crash-loop 13:55, DFU 16:15, 502A 16:26, 38ee 16:40)
└── 07-kit-di-ripristino/               ← KIT DI RIPRISTINO (leggere KIT-README.md)
    ├── KIT-README.md                   (documentazione per agenti e umani: decision tree,
    │                                     comandi esatti, scoperte verificate, regole di sicurezza)
    ├── restore_v501_app.dfu            (app V501 @0x08005000 — recupero SOLO Linux, senza Windows)
    ├── restore_v501_userdata.dfu       (config del 3/12 post-ripristino @0x08028000)
    ├── restore_v501_calib.dfu          (calibrazione riscalibrata da the owner @0x08032000)
    ├── restore_working_v501.dfu        (le 3 regioni sopra in UN contenitore: stato buono completo)
    ├── restore_userdata.dfu            (ripristina keymap/config PRE-brick @0x08028000)
    ├── restore_calibration.dfu         (ripristina calibrazione PRE-brick @0x08032000)
    ├── restore_iap.dfu                 (SOLO ESPERTI: IAP @0x08000000, ultima spiaggia)
    ├── make_dfuse.py                   (generatore DfuSe corretto per dfu-util 0.11 —
    │                                     prefix 274 byte, bcdDFU 0x011A, CRC ~crc32; modalità
    │                                     --multi per contenitori a N elementi; con selfcheck)
    └── SHA256SUMS
```

## 8. Note per il futuro

- Se mai servisse di nuovo il ROM DFU su questa tastiera: regola udev già in
  `/etc/udev/rules.d/70-artery-dfu.rules` (2e3c:df11 → MODE 0666); ponte graffetta
  BOOT1(pad)→foro quadrato J2(3.3V) all'inserimento.
- Il repo di riferimento `~/Progetti/monsgeek-akko-linux` (heeen) resta al suo posto:
  contiene PROTOCOL.md, HARDWARE.md e il firmware donore — **non** cancellato.
- `erase_userdata.dfu` è rimasto in archivio ma **non è mai stato usato**: il
  minimal-first ha pagato.
- Gli unici file persi: i read-back transitori `rb_*.bin` (erasi dal riavvio di
  `/tmp`); l'esito della verifica è comunque registrato in §3.
