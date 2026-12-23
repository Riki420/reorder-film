# 🎬 Reorder Film

Riconosce, rinomina e organizza la tua collezione di film, e te la fa sfogliare come una videoteca: locandine, generi, saghe, registi, anni.

## Scaricare l'app
Dalla pagina **Releases** del repository GitHub (a destra, «Releases»):
- **`ReorderFilmSetup.exe`**: installa l'app per il tuo utente (senza permessi da amministratore), con icona nel menu Start e sul desktop; si disinstalla da *Impostazioni di Windows → App*.
- **`ReorderFilm.exe`**: la stessa app in un file unico, da avviare senza installare (per esempio da una chiavetta).

Gli **aggiornamenti** arrivano dentro l'app: all'avvio controlla se c'è una versione nuova, e da *Impostazioni → Informazioni → Controlla aggiornamenti* la installa con un clic. La chiave TMDb è personale e non è dentro l'app: al primo avvio la inserisci tu (anche da un file di testo, con «Carica da file…»). Le novità di ogni versione sono in [CHANGELOG.md](CHANGELOG.md).

## Requisiti
- Windows 10 o 11 a 64 bit.
- Nient'altro: `dist\ReorderFilm.exe` è un file unico che contiene già tutto, Python compreso. Si copia su qualsiasi PC e si avvia con un doppio clic.
- Una **chiave API di TMDb**, gratuita: [themoviedb.org](https://www.themoviedb.org/settings/api) → Impostazioni → API. Va bene sia la "Chiave API" sia il "Token di accesso in lettura".

> **Antivirus.** L'exe non è firmato digitalmente, quindi:
> - al primo avvio Windows mostra «Windows ha protetto il PC»: scegli *Ulteriori informazioni → Esegui comunque*;
> - alcuni antivirus (per esempio **Avast**) lo chiudono in una sandbox o lo mettono in quarantena. In quel caso gli spostamenti falliscono con «accesso negato» oppure l'exe sparisce. Aggiungi la cartella dell'exe alle eccezioni dell'antivirus. Se invece è la «Protezione ransomware» o l'«Accesso alle cartelle controllato» a bloccare Desktop e Documenti, consenti `ReorderFilm.exe` oppure tieni i film su un disco esterno.

## Come si usa
1. Avvia `ReorderFilm.exe`: la prima volta una **configurazione guidata** in quattro passaggi (benvenuto, chiave TMDb, cartella dei film, «Analizza ora») ti porta fino alla prima analisi. Per la chiave gratuita di TMDb ci sono i pulsanti che aprono le pagine giuste, i testi del modulo pronti da copiare e la **Guida chiave TMDb.pdf** con le schermate di ogni passaggio; appena copi la chiave dalla pagina di TMDb, l'app la trova da sola.
2. Sotto l'intestazione, a destra, scrivi la cartella dei film (per esempio `E:\`) o clicca l'icona della cartella per sceglierla, poi premi **Analizza**.
3. Sfoglia il risultato e correggi quello che non ti convince (vedi *Correggere a mano*). Togli la spunta ai film da non toccare.
4. Controlla il riepilogo in basso («26 film da sistemare · 25 rinomine · 26 spostamenti») e premi **Ciak, si gira!**

Nulla viene modificato prima di «Ciak, si gira!», e **Annulla ultima operazione** riporta tutto com'era.

**Apertura istantanea:** se l'ultima collezione aperta ha già il suo archivio (e il disco è collegato), all'avvio l'app la riapre da sola, senza premere Analizza.

Se Windows o l'antivirus impediscono di modificare la cartella, o il disco è in sola lettura, l'app **lo dice subito** all'analisi, con le istruzioni per sbloccarla (anche su misura per Avast, AVG e altri).

## La collezione: Film e Serie TV
La collezione è la cartella che contiene **due cartelle principali**, `Film` e `Serie TV`: di solito l'intero hard disk (per esempio `E:\`).
- Se scegli proprio la cartella `Film` (per esempio `E:\Film`), l'app propone di usare quella sopra (`E:\`).
- Nella collezione l'app guarda **solo** `Film`, `Serie TV` e i file video sciolti nella cartella principale (per esempio appena scaricati). Le altre cartelle del disco (programmi, giochi, backup…) **non vengono mai toccate**.
- Se l'archivio stava in `E:\Film\.reorderfilm` (versioni precedenti), viene trasferito da solo in `E:\.reorderfilm`.

```
E:\
├── Film\
│   ├── Animazione\
│   │   └── Cars - Motori ruggenti (2006).mp4
│   ├── Avventura\
│   │   └── Il Signore degli Anelli\                       ← saga
│   │       ├── Il Signore degli Anelli - La Compagnia dell'Anello (2001).mkv
│   │       └── Il Signore degli Anelli - Le due torri (2002).mkv
│   ├── Fantascienza\
│   │   └── Avatar (2009)\                                 ← film diviso in più file
│   │       ├── Avatar (2009) - CD1.avi
│   │       └── Avatar (2009) - CD2.avi
│   ├── Sportivo\
│   │   └── Creed II (2018).mp4   (+ Creed II (2018).ita.srt)
│   └── Da verificare\                                     ← film non riconosciuti
├── Serie TV\
│   ├── Animazione\                                        ← i cartoni animati
│   │   └── Mucca e Pollo (1997)\
│   │       └── Stagione 04\
│   │           ├── Mucca e Pollo - S04E01 - Una foca di chewing gum.mkv
│   │           └── Mucca e Pollo - S04E02 - La pecora nera di famiglia.mkv
│   └── Dramma\
│       └── Breaking Bad (2008)\
│           ├── Stagione 01\
│           │   └── Breaking Bad - S01E01 - Questione di chimica.mkv
│           └── Stagione 02\
└── .reorderfilm\                                          ← archivio della collezione (nascosto)
```

## Serie TV
**Come riconosce gli episodi**
- dal nome: `Breaking.Bad.S01E02`, `La Casa di Carta 1x03`, `4x01.Mucca.E.Pollo` (codice all'inizio), `Friends S05E14E15` (episodio doppio), «Stagione 2 Episodio 4»;
- dalla cartella: «Season 1», «Stagione 01», o qualsiasi cosa dentro `Serie TV`, anche se il file si chiama solo `03.mkv` (la serie è la cartella sopra la stagione).

**Come li sistema**
- La serie viene cercata su TMDb **come serie TV**, con lo stesso aiuto dei film: nome ripulito, anno, lettere camuffate, nome scritto a mano.
- Nome del file nel formato standard, comprensibile e riconosciuto da Kodi, Plex e Jellyfin: **`Serie - S01E02 - Titolo dell'episodio`**. Il titolo è in italiano da TMDb; se TMDb ha solo «Episodio 2», viene omesso. Gli episodi doppi diventano `S05E14-E15`.
- Cartelle: `Serie TV\<Genere>\<Serie (Anno)>\Stagione 01\` (gli speciali in `Speciali`). Tutta la serie sta nello stesso genere; i **cartoni animati** finiscono in `Animazione`.
- I sottotitoli seguono il loro episodio. Una serie **non riconosciuta resta dov'è**, finché non la cerchi a mano («Non è questa serie? Cerca…»).

**Nell'app**
- Schede **Home · Film · Serie TV** accanto alla ricerca: **Film** mostra tutti i film in griglia, **Serie TV** tutte le serie, dalla A alla Z e senza la divisione per anno; la Home mostra tutto. In Riorganizza le stesse schede (Tutti · Film · Serie TV) mostrano l'Elenco.
- Nella Home e nelle griglie una serie è **una sola scheda**, con l'etichetta blu «SERIE · 24 EP · 3 ST». Nell'Elenco ogni episodio ha la sua riga («📺 Breaking Bad · S01E02 · Senza ritorno»).
- Filtri, ordinamenti e Home funzionano anche per le serie: genere, anno, «Ideata da» al posto della regia, qualità.
- Nella scheda della serie: ideatori, trama, trailer, serie simili, e soprattutto **stagioni ed episodi**: «Stagione 1: 7/7 ✓ completa», «Stagione 2: 10/13 · mancano 4, 7, 12», «Stagione 3: nessun episodio (ne esistono 13)». Contano solo gli episodi già usciti.
- **Stagioni ed episodi sono dentro la scheda della serie**: le stagioni come pulsanti, sotto l'elenco degli episodi. **← →** cambiano stagione, **↑ ↓** scorrono gli episodi, **Invio** (o doppio clic) guarda; lo stesso con il telefono come telecomando. Ci sono tutti gli episodi della stagione: quelli che hai con ▶ (✓ se già visti, «visto al 40%» se iniziati), quelli che mancano in grigio, quelli non ancora usciti con la data. All'apertura è già scelto l'episodio da cui continuare, e il pulsante grande diventa «Riprendi S01E02 da 10:00» o «Guarda S01E03». In modalità TV gli episodi si aprono in una finestra a parte, con gli stessi comandi, che si chiude da sola quando parte l'episodio.
- **Numerazione degli episodi**: nella scheda della serie si sceglie «Come TMDb» o «Italiana». Alcune serie in Italia sono uscite numerate diversamente: in «Mucca e Pollo», per esempio, TMDb conta anche i segmenti di «Io sono Donnola» (senza titolo italiano), quindi il 4x03 italiano per TMDb è l'E04. La numerazione italiana salta gli episodi senza titolo italiano. L'app la propone quando riconosce lo schema, e la scelta viene ricordata per la serie.
- La spunta, il genere e la ricerca manuale di una scheda serie valgono per **tutti i suoi episodi**.

## Come riconosce i film
**1. Pulisce il nome del file.** Toglie risoluzione, codec, lingue e sorgente (`1080p`, `x264`, `ITA`, `WEBDL`…), tag tra parentesi quadre, indirizzi web, nomi di **siti e canali di streaming** (altadefinizione, CB01, Cineblog01, StreamingCommunity, IlGenioDelloStreaming, `@NetfluzFilm`…) e parole come «streaming». Esempio:

`Zathura_Un'avventura_spaziale_streaming_2005_CB01_FILM_S.mp4` → «Zathura Un'avventura spaziale», 2005

**2. Cerca il film**, in quest'ordine:
1. nell'**archivio sull'hard disk**: istantaneo, anche senza internet;
2. su **TMDb**, con il titolo pulito;
3. con le **lettere vere** al posto di quelle camuffate (`G4rf1eld` → Garfield, `J@ck@ss` → Jackass, `$hrek` → Shrek). I titoli veri con numeri, come *Se7en* o *300*, restano intatti;
4. con il **titolo che hai scritto a mano**, così per esempio si scopre l'anno che nel nome mancava.

Da TMDb prende titolo italiano, anno, generi, trama, voto, locandina, regia e saga.

**Film divisi in più file.**
- `CD1`, `CD2`, `DVD1`, `Disc 2` indicano sempre pezzi dello stesso film.
- `Parte 1`, `Part 2`, `Pt1` sono pezzi solo se TMDb non conosce un film con quel titolo e nella stessa cartella c'è l'altro pezzo. Così *Harry Potter e i Doni della Morte - Parte 1* e *Kill Bill - Volume 1* restano film interi.

I pezzi finiscono in una cartella con il nome del film e si chiamano `Titolo (Anno) - CD1`, `- CD2` (il formato che riconoscono anche Kodi e Jellyfin). Sulla locandina compare l'etichetta **CD 1 / CD 2**.

## Generi
- Ogni film ha **due generi**:
  - il **principale** decide la **cartella** sull'hard disk;
  - il **secondario** vale solo nei **filtri**.

  Il file esiste **una volta sola**: Rocky sta in `Sportivo\`, ma lo trovi anche filtrando «Dramma».
- Sulla locandina compaiono **due etichette**: prima il genere principale (dorata piena), poi il secondario (bordo dorato).
- **Sportivo**: TMDb non ha questo genere, quindi l'app lo ricava dalle parole chiave dei film (sports, boxing, basketball, racing…). Diventa il genere principale, tranne per i film d'animazione come Cars, dove resta il secondo.
- Un genere scelto a mano diventa il principale (sulla locandina compare il simbolo ✎).

## Saghe
- La saga viene letta da TMDb. Se nella collezione ci sono **almeno 2 film** della stessa saga, finiscono in `Genere\Nome della saga\`.
- Tutta la saga va **nello stesso genere**: quello scelto a mano per uno dei suoi film oppure, se non c'è, quello del primo film uscito. Una trilogia non si divide mai.
- Opzione **«Raggruppa le saghe in una cartella»**: spegnila se preferisci le cartelle dei generi senza sottocartelle.

## Cineportale e Riorganizza
La cartella dei film, **Analizza** e lo spazio sul disco si vedono in **Riorganizza** (nel Cineportale solo finché non hai ancora aperto una collezione).

Nel Cineportale i messaggi (per esempio «aggiunto ai Preferiti» o «Analisi completata») compaiono **a comparsa in basso a destra** per qualche secondo; la riga di stato si vede solo durante l'analisi e in Riorganizza. Se un titolo non ha l'immagine di scena, la sua scheda prende il colore principale della locandina.

Al centro dell'intestazione due schede separano le due anime dell'app (a destra ci sono **Modalità TV** e **Impostazioni** ⚙, che contiene anche **Informazioni su Reorder Film**):
- **Cineportale**: sfogli e guardi la collezione (Home, Film, Serie TV, filtri, schede di film e serie), senza nient'altro intorno.
- **Riorganizza**: numeri della collezione, opzioni, riepilogo, **Seleziona tutti**, «Annulla ultima operazione» e **«Ciak, si gira!»**, nella barra in basso. Si apre sull'Elenco, che mostra dove finirà ogni file. Il pulsante indica quanti file sono da sistemare (es. «Riorganizza · 9»).

## Sfogliare la collezione
- **Home**, in stile Netflix: in cima la **vetrina**, un grande riquadro con l'immagine di scena di un titolo in evidenza (metà fra gli ultimi arrivati, metà a caso fra quelli con un buon voto), con il logo del titolo quando c'è, che cambia da solo ogni 6 secondi con una dissolvenza; i pallini in basso a destra passano a un altro titolo, **Apri la scheda** (o un clic sul riquadro) apre la sua scheda. Poi la riga **Aggiunti di recente**, la classifica **I più votati** (i 10 titoli con il voto TMDb più alto, con i grandi numeri accanto alle locandine; compare se almeno 10 titoli hanno un voto), poi un **decennio per riga** (Anni 2020, Anni 2010, …, dal più recente; dentro ogni riga i film vanno dal più vecchio al più nuovo) e, se ci sono, i film con **anno sconosciuto**. Passando sopra una riga compaiono le frecce ‹ › sui bordi per scorrerla; **Vedi tutti** apre le locandine già filtrate. Mentre una locandina arriva da TMDb al suo posto c'è una sagoma grigia con un riflesso che scorre. La rotella scorre la pagina, Maiusc+rotella la riga. Cercare o scegliere un filtro dalla Home porta direttamente ai risultati.
- **Un clic su una locandina** apre la **scheda** del titolo, a pop-up sopra la collezione (nell'Elenco: doppio clic o Invio; anche dal tasto destro: «Apri la scheda»). **Il film si avvia solo dalla scheda**, con **Guarda il film**: un clic sulla locandina non lo fa mai partire. **Ctrl/Maiusc + clic** seleziona più titoli senza aprire la scheda. Passando col mouse su una locandina compare in alto a destra un **cuore**: un clic aggiunge o toglie dai Preferiti senza aprire la scheda (il cuore pieno resta visibile sui Preferiti). Nel **Cineportale** le locandine sono pulite (titolo, anno e voto): generi, qualità e doppioni compaiono passandoci sopra col mouse, e la locandina si solleva un poco. Spunta, stato e titoli esclusi si vedono solo in **Riorganizza**. La scheda compare con una breve dissolvenza. Nella scheda **← →** (o le frecce ai lati) passano al titolo precedente o successivo, **Invio** fa partire il film, **Esc** o un clic fuori la chiudono. La scheda contiene:
  - in alto, sopra l'immagine di scena: **locandina**, titolo, anno, durata, generi, **voto** (verde da 7 in su) e i pulsanti **Guarda il film** (per una serie l'episodio scelto), **Trailer**, **Preferito** (il cuore, che fa un battito), **Visto** (la spunta, che si disegna quando segni il titolo come visto) e **Liste**; dietro la scheda la collezione si vede sfocata;
  - a sinistra **trama**, **stagioni** (per le serie), **la saga** (gli altri film della stessa saga che hai, come piccole locandine in ordine di uscita, e il pulsante **Tutta la saga ›**: una pagina con tutti i film della saga secondo TMDb, quelli visti con la spunta, quelli che mancano scuriti, e **Continua la saga** che fa partire il primo che hai e non hai visto) e **film simili**;
  - a destra il riquadro **Dettagli**: regia e generi (**un clic** mostra tutti i titoli di quel regista o genere), saga, titolo originale, qualità, durata, audio (con l'avviso se manca l'italiano), sottotitoli e dimensione; sotto, il **file** (nome, cartella e se verrà rinominato o è «già in ordine») e gli strumenti per **sistemare** (cambia genere, cerca il titolo giusto, mostra nella cartella).
- **Ordine**: le schede Film e Serie TV sono dalla A alla Z; «Vedi tutti» di una riga della Home tiene l'ordine di quella riga (per esempio gli ultimi arrivati). Nell'Elenco di Riorganizza si può cliccare l'intestazione di una colonna.
- **Trailer**: tasto «🎬 Guarda il trailer» nella scheda (e nel menu del tasto destro). Apre su YouTube il trailer trovato da TMDb, prima in italiano e poi in inglese; se non c'è, apre la ricerca «titolo anno trailer ita».
- **Film simili**: nella scheda, i film consigliati da TMDb che **hai già** (un clic e ci vai) e quelli **da scoprire** (link alla pagina TMDb).
- **Filtri** combinabili tra loro, nel pannello che si apre dal pulsante **Filtri** accanto alla ricerca (il pulsante dice quanti sono attivi, es. «Filtri · 2»). Ogni filtro attivo compare accanto alla ricerca come etichetta con la ✕, che lo toglie. Esc o un clic fuori chiudono il pannello:
  - **Cerca**: titolo, titolo originale, nome del file, regista;
  - **Genere**: considera entrambi i generi di ogni film;
  - **Regista**: i più presenti in alto; puoi anche scrivere il nome per cercarlo;
  - **Anno**: i decenni («Anni 1990») e «Anno sconosciuto»;
  - **Qualità**: 4K, 1080p, 720p, SD, «Senza audio italiano», «Qualità non letta»;
  - **Stato**: tutti, riconosciuti, da verificare, scelti a mano, doppioni, saghe, ♥ Preferiti e le tue liste.

  **✕ Azzera filtri** li riporta tutti a zero.

  I numeri tra parentesi contano i film, non i file: i due CD di Avatar valgono uno.
- **Guarda il film**, nella scheda, lo apre nel **lettore integrato**, a schermo intero:
  - **riprende da dove eri rimasto** (dopo almeno un minuto; il pulsante della scheda diventa «Riprendi da 50:00», e nel lettore «Ricomincia dall'inizio» riparte da zero);
  - sceglie da solo l'**audio italiano** se c'è, altrimenti i **sottotitoli italiani**; dai pulsanti **Audio** e **Sottotitoli** si cambia traccia (quelli dentro il file e quelli in file .srt, vedi sotto);
  - per le serie, già durante i **titoli di coda** (ultimi 45 secondi) compare «Prossimo episodio … tra 10 s»: allo zero salta i titoli e parte il successivo; «Guarda ora» o «Annulla», oppure **Prossimo episodio** in qualsiasi momento;
  - i comandi spariscono quando il mouse è fermo; tasti: **Spazio** pausa, **← →** 10 secondi indietro/avanti (**Maiusc + ← →** un minuto), **0–9** salta a quel punto del film (5 = a metà), **−** e **+** velocità, **M** muto, **F** schermo intero, **N** episodio successivo, **Esc** torna alla collezione;
  - ogni comando mostra un **indicatore al centro** del video (pausa, ±10 s, volume, velocità…) che sfuma da solo; dopo 4 secondi di **pausa** compare una schermata con titolo, trama e «Arrivato a 45:12 di 1:59:00 · finisce alle 22:47»;
  - accanto alla durata c'è **a che ora finisce** il film; un clic sulla durata mostra quanto manca. Il pulsante **1×** cambia la **velocità** (da 0,5× a 2×). Sulla barra del tempo il mouse mostra il minuto sotto il puntatore e un clic porta proprio lì. Il **volume** scelto resta per la volta dopo;
  - **↑** porta ai pulsanti in basso (evidenziati in oro): **← →** per sceglierne uno, **Invio** per premerlo, **↓** o **Esc** per tornare al video. Così audio, sottotitoli e prossimo episodio si scelgono anche senza mouse;
  - un film diviso in **CD1, CD2…** continua da solo con la parte successiva;
  - finché il film va, **lo schermo non si spegne** e il PC non va in sospensione;
  - **sottotitoli in file .srt** accanto al film (per esempio `Film.ita.srt`, anche in una sottocartella `Subs`): compaiono nel menu Sottotitoli con la lingua presa dal nome; se l'audio non è italiano e non ci sono sottotitoli italiani dentro il file, quello italiano si accende da solo. **G** li anticipa e **H** li ritarda di mezzo secondo, se sono fuori sincrono;
  - se un file non si legge, propone **Apri con il lettore esterno** (c'è anche nella scheda e nel tasto destro). Nelle **Impostazioni** si può scegliere di usare sempre il lettore di Windows (VLC, Film e TV…).
- **Continua a guardare**: in cima alla Home i titoli iniziati e non finiti (per una serie l'ultimo episodio); sulle locandine una barretta rossa dice quanto hai visto, verde quando è finito. Il punto raggiunto sta nell'archivio sull'hard disk e resta anche se il file viene rinominato o spostato.
- **Già visti**: una riga della Home con i titoli visti fino in fondo (una serie quando ne hai visto tutti gli episodi), dall'ultimo guardato; nel filtro *Stato* ci sono **Già visti** e **Da vedere**. Dal tasto destro **Segna come visto** / **Segna come da vedere** (anche per più titoli o una serie intera).
- **Telefono come telecomando**: l'icona del telefono in alto apre un **codice QR**; inquadralo con il telefono (sulla stessa rete Wi-Fi del PC) e si apre una pagina con frecce, OK, Indietro, pausa, volume e Modalità TV, che comanda la collezione, la modalità TV e il lettore. L'indirizzo contiene un codice segreto e resta lo stesso, quindi si può salvare tra i preferiti del telefono. Funziona solo sulla rete di casa; la prima volta Windows può chiedere il permesso del firewall (scegli *Reti private*). «Spegni il telecomando» lo ferma. In cima alla pagina c'è una casella **Cerca**: scrivi sul telefono e la ricerca parte nella collezione o in modalità TV. Il comando parte appena il dito tocca il tasto e la connessione resta aperta fra un tasto e l'altro, per avere meno ritardo.
- **Sfondo di scena**: in cima alla scheda c'è l'immagine di scena del film o della serie (da TMDb), sfumata dietro la locandina. Viene scaricata una volta sola e resta nell'archivio sull'hard disk (come le locandine, scade dopo 6 mesi).
- **Più dischi**: con almeno due dischi analizzati, in Riorganizza compare il loro elenco, con lo spazio libero. Un clic apre un disco; **Analizza tutti** aggiorna quelli collegati uno dopo l'altro. Un disco si riconosce dal suo archivio, quindi l'app lo ritrova anche se cambia lettera. «Ciak, si gira!» lavora solo sul disco aperto.
- **Spazio sul disco**: in Riorganizza, accanto alla cartella, «E:\ liberi 120 GB su 2 TB». Diventa arancione quando lo spazio sta finendo (meno del 10% o di 50 GB) e rosso quando il disco è quasi pieno.

## Cosa guardo stasera?
Il pulsante **Cosa guardo stasera?** propone **tre titoli a caso**, con locandina, anno, generi, durata, voto e trama. **Apri la scheda** apre la scheda di quello scelto, da cui guardarlo. **Altri 3** pesca nuove proposte senza ripetere quelle già viste.
Rispetta i filtri: scegli prima *Commedia* e *Anni 1990*, oppure solo *Serie TV*, e le proposte arrivano da lì.

## Preferiti e liste personali
- **♥ Preferiti**: dal tasto destro su una locandina (anche su più titoli selezionati) o dal cuore nella scheda.
- **Liste tue**: *Liste → Nuova lista…* («Natale», «Con i bambini», «Da rivedere»…). Dallo stesso menu metti o togli un titolo da ogni lista, e rinomini o elimini una lista (i film restano dove sono).
- Ogni lista è una **riga della Home**, subito dopo «Aggiunti di recente», ed è una voce del filtro **Stato**.
- **📋 Le mie liste** (pulsante accanto alla ricerca): tutte le liste in una finestra, ognuna con le sue prime locandine a ventaglio, quanti titoli contiene e i primi nomi. **Apri ›** (o un clic sulla scheda) mostra le locandine di quella lista, con gli altri filtri azzerati; da lì puoi anche creare, rinominare ed eliminare le liste. Se un titolo della lista non è più sul disco, la scheda lo dice.
- Le liste stanno nell'**archivio sull'hard disk** (quindi le ritrovi sull'altro PC) e nelle copie di sicurezza. Un titolo riconosciuto resta nella lista anche se il file viene rinominato o spostato.

## Modalità TV
**Modalità TV** (in alto, oppure **F11**) mostra la collezione **a schermo intero**, da usare da lontano, per esempio con il PC collegato alla TV con un cavo HDMI:
- in alto l'immagine di scena del titolo scelto, con il **logo del titolo** (la scritta del film, da TMDb, in italiano se c'è; altrimenti il titolo scritto, che si rimpicciolisce finché ci sta tutto), dati, le etichette della **qualità** (1080p/4K, HDR, audio, sottotitoli ITA) la barretta del punto raggiunto («Arrivato a 45:12») o «Già visto», e la trama; testi con un'ombra e una sfumatura scura, che si leggono anche sopra immagini molto chiare. Lo sfondo prende un **alone del colore del film**, e passando da un titolo all'altro le immagini di scena **sfumano** una nell'altra; in alto a destra c'è l'**ora**;
- sotto, le stesse righe della Home (recenti, Preferiti, liste, decenni), con locandine grandi: la **spunta oro** sui titoli visti e la **barretta rossa** su quelli iniziati; nella riga **I più votati** ci sono i grandi numeri della classifica accanto alle locandine;
- **← →** scorrono la riga, **↑ ↓** cambiano riga, **Esc** esce. Funzionano anche il mouse e la rotella.
- **Invio** (o doppio clic) apre la **scheda grande** del titolo, a tutto schermo: immagine di scena, locandina, dati, trama e i pulsanti **▶ Guarda** (o **▶ Riprendi da 45:12** se l'avevi iniziato; per una serie **Stagioni ed episodi**), **♡ Preferiti**, **Segna come visto**, **La saga** (per i film di una saga), **Trailer** e **Indietro**, da scegliere con **← →** e confermare con **Invio**. **Esc** torna alla collezione.
- **La saga** apre la saga a tutto schermo: immagine di scena, «Ne hai 3 su 6 · 1 già visto · ne mancano 3», **▶ Continua la saga** e tutte le locandine in ordine di uscita (quelli visti con la spunta, quelli che non hai scuriti con «Non ce l'hai»); **Invio** su un film apre la sua scheda, **Esc** torna al film. Tutto funziona anche dal telefono.
- **🎲 A caso** nella barra in alto apre la scheda di un titolo pescato fra quelli mostrati (con i filtri scelti); nella scheda **Un altro** ne pesca un altro.
- **Salvaschermo**: dopo 5 minuti senza toccare niente scorrono a tutto schermo le immagini di scena dei tuoi film, che si avvicinano piano e sfumano una nell'altra; un tasto qualsiasi (anche dal telefono) torna dov'eri. Non parte mentre guardi un film.
- I caratteri sono più grandi che nella finestra normale; si ingrandiscono ancora con *Impostazioni → Dimensione del testo*.

### Cercare e filtrare in modalità TV
In cima c'è una barra con **🔍 Cerca**, **Tutti / 🎬 Film / 📺 Serie TV**, **🎲 A caso**, **Genere ▾**, **Anni ▾**, **Liste ▾** e **✕ Azzera**:
- **basta scrivere** per cercare: i risultati compaiono subito, dalla A alla Z (e, se sono tanti, anche divisi per decennio). **Invio** o **↓** porta ai risultati, **Esc** cancella la ricerca;
- dalla prima riga, **↑** sale alla barra; **← →** scelgono la voce e **Invio** la usa. Genere, Anni e Liste aprono un menu al centro dello schermo, da scorrere con **↑ ↓** e confermare con **Invio** (con il numero di titoli accanto a ogni voce);
- si parte dai filtri che avevi nella finestra, ma quelli cambiati in TV non toccano la finestra normale.

## Doppioni
- Se lo stesso film è presente più volte (anche in qualità diverse), sulla locandina compare l'etichetta rossa **DOPPIONE ×2**. I due CD di un film diviso contano come una copia sola.
- Filtro **Stato → Doppioni** per vederli tutti insieme.
- Nella scheda del film compare l'elenco delle copie, con nome, dimensione e cartella, e il tasto **🗑 Elimina questo file…**. Lo stesso comando c'è anche nel menu del tasto destro, per qualsiasi film.
- Il file e i suoi sottotitoli vanno nel **Cestino di Windows**, quindi si recuperano da lì. Sulle chiavette USB e sui dischi di rete Windows non ha il Cestino: in quel caso l'app avvisa prima che l'eliminazione sarà definitiva.

## Qualità, durata e lingue
L'app legge le **intestazioni dei file video** (non il nome e non tutto il video) con MediaInfo. Ne ricava:
- la **qualità** (4K, 1080p, 720p, SD, più HDR), mostrata con un'etichetta in alto a destra sulla locandina e nella colonna *Qualità* dell'Elenco;
- la **durata**;
- le **lingue dell'audio e dei sottotitoli** interni. Se tutte le tracce audio dichiarano una lingua e nessuna è italiana, compare l'etichetta arancione **NO ITA**. Molti file non dichiarano la lingua: in quel caso non c'è nessun avviso.

La lettura richiede circa mezzo secondo per file su un disco USB, e si fa **una volta sola**: il risultato resta nell'archivio, anche dopo rinomine e spostamenti. Nei doppioni si vede subito quale copia è migliore.

## Correggere a mano
Dalla scheda del film o con il tasto destro su una locandina:
- **Non è questo film? Cerca…**: scegli il film giusto su TMDb. In alto scegli **🎬 Film** o **📺 Serie TV**:
  - un file che l'app ha preso per un film ma è una **puntata** (per esempio «Bravo Dooby Doo», senza `S01E08` nel nome): passa a *Serie TV*, cerca la serie (Johnny Bravo), premi «Avanti» e scegli **stagione ed episodio** dall'elenco con i titoli italiani. L'app lo unisce alla serie e in Riorganizza lo propone come `Serie TV\Animazione\Johnny Bravo (1997)\Stagione 01\Johnny Bravo - S01E08 - Bravo Dooby Doo`;
  - al contrario, un file preso per un episodio che invece è un film: passa a *Film* e scegli il film;
  - la scelta viene ricordata, anche nell'archivio sull'hard disk, finché il file non viene sistemato;
- **Lo conosco: titolo e genere a mano…**: per i film che TMDb non conosce;
- **Cambia genere…**: anche su più film selezionati insieme.

Le scelte manuali vengono ricordate, anche nell'archivio sull'hard disk.

## Le opzioni in basso
- **Rinomina i file** con il titolo italiano: `Titolo (Anno)`.
- **Organizza in «Film» e «Serie TV», per genere.**
- **Raggruppa le saghe in una cartella.**
- **Metti i film non riconosciuti in «Da verificare».**

## Archivio della collezione e uso offline
Nella cartella dei film l'app crea `.reorderfilm\` (nascosta), con `collezione.db` e le locandine.
- **Viaggia con l'hard disk**: attaccato a un altro PC, la collezione si apre subito, con dati e locandine, **anche senza internet**.
- Un film spostato o rinominato fuori dall'app viene ritrovato dalla dimensione del file.
- I **dati tuoi** (quale film è ogni file, scelte manuali, Preferiti e liste) restano per sempre.
- I **dati di TMDb** (trame, locandine, regia, saghe…) **scadono dopo 6 mesi**, come chiedono i termini d'uso di TMDb. Appena sei online vengono riscaricati in automatico tramite l'ID del film, senza doverlo riconoscere di nuovo.
- **Offline**, i film mai riconosciuti prima restano dove sono (stato «Offline») e vengono sistemati alla prima analisi online.
- **Copia di sicurezza sul PC**: a ogni analisi, dopo «Ciak, si gira!» e alla chiusura, l'app copia in `%APPDATA%\ReorderFilm\backup\` i tuoi dati (quale film è ogni file, le scelte fatte a mano, Preferiti e liste, i film visti e il punto raggiunto nel lettore), non i video né i dati TMDb. Il ripristino riporta anche visti e punto raggiunto. Pesa pochi KB, viene salvata solo se è cambiato qualcosa e si tengono le ultime 10. Se l'archivio sull'hard disk sparisce o si rovina, alla prossima analisi l'app propone di ripristinarla. Puoi ripristinare una copia a scelta anche da *Impostazioni → Ripristina una copia di sicurezza…*: le scelte attuali vengono salvate prima, quindi si può tornare indietro.
- Se il disco non permette di scrivere l'archivio (in sola lettura o protetto dall'antivirus), l'app funziona lo stesso, solo senza archivio.

## Sicurezza dei file
- Sullo stesso disco i film vengono **rinominati e spostati, mai copiati**: nessun rischio di doppioni a metà. Tra dischi diversi l'app copia, controlla la copia e solo dopo cancella l'originale.
- I **sottotitoli e i file .nfo** con lo stesso nome del video seguono il loro film. Quando il film viene rinominato, i sottotitoli prendono il **nome standard** riconosciuto da Kodi, Jellyfin, VLC e dai lettori delle TV: `Film.ITA.Forced.srt` → `Titolo (Anno).ita.forced.srt` (lingua a 3 lettere, poi forced/sdh).
- **Sottotitoli scaricati a parte**, con il nome del download e senza il loro video accanto (per esempio `Shrek.2001.1080p.BluRay.x264.YIFY-it.srt` nella cartella principale): l'analisi li abbina al film con lo stesso titolo e anno, anche se il nome dice «Sottotitoli Ita» o «Episodio» manca, e in Riorganizza compaiono nel riepilogo («· 2 sottotitoli»). **Ciak, si gira!** li sposta accanto al film con il nome giusto (`Shrek (2001).ita.srt`); **Annulla** li rimette dov'erano. Nel dubbio (due film possibili, o un nome generico come `Ita.srt` in una cartella senza video) restano dove sono, e non si sovrascrive mai un sottotitolo che c'è già.
- Se un file è aperto da un altro programma l'app riprova per qualche secondo, poi lo lascia intatto e spiega il motivo («in uso» oppure «accesso negato» dall'antivirus).
- Ogni spostamento viene annotato subito: **Annulla ultima operazione** funziona anche se l'app si chiude a metà lavoro.
- Le cartelle rimaste **completamente vuote** vengono rimosse. Nessun film viene mai cancellato.

## Aggiornamenti
*Impostazioni → Controlla aggiornamenti* confronta la versione dell'app con l'ultima pubblicata. Se ce n'è una nuova mostra le novità, scarica `ReorderFilm.exe`, controlla che sia arrivato intero (dimensione e impronta SHA-256 dichiarate da GitHub) e con **Riavvia e aggiorna** chiude l'app salvando tutto, mette l'exe nuovo al posto del vecchio e la riapre. Archivio, scelte e impostazioni restano come sono. All'avvio l'app controlla da sola, al massimo una volta al giorno, e se c'è una versione nuova lo dice.

**Per ora il controllo è spento**: il repository dell'app è privato, quindi serve un repository GitHub **pubblico** da cui scaricare gli exe. Per attivarlo:
1. scegli il repository pubblico (un secondo repository solo per gli exe, oppure questo reso pubblico) e fai in modo che la Release automatica pubblichi lì `ReorderFilm.exe`;
2. scrivi il suo nome in `UPDATE_REPO` in `reorder_film/updater.py` (per esempio `"Riki420/reorder-film-download"`) e pubblica una nuova versione.

Da quella versione in poi chi ha l'app si aggiorna da solo, senza che tu gli passi niente.

## Dove stanno i dati
| Percorso | Contenuto |
|---|---|
| `Film\.reorderfilm\` | archivio della collezione e locandine (viaggia con l'hard disk) |
| `%APPDATA%\ReorderFilm\config.json` | impostazioni e chiave TMDb |
| `%APPDATA%\ReorderFilm\catalogo\` (o la cartella scelta nelle Impostazioni) | il catalogo di tutti i dischi: i film di ogni disco analizzato, con dati TMDb e locandine, per vederli anche a disco scollegato |
| `%APPDATA%\ReorderFilm\cache\` | cache di questo PC (riconoscimenti, saghe, locandine) |
| `%APPDATA%\ReorderFilm\undo\` | registri per «Annulla ultima operazione» |
| `%APPDATA%\ReorderFilm\backup\` | copie di sicurezza dell'archivio (ultime 10 per collezione) |
| `%APPDATA%\ReorderFilm\errori.log` | registro degli errori |

Su un altro PC basta copiare l'exe e reinserire la chiave TMDb, oppure copiare anche `%APPDATA%\ReorderFilm`. «Annulla» vale solo sul PC dove è stata fatta l'operazione.

## Problemi comuni
| Problema | Soluzione |
|---|---|
| «Accesso negato» su tutti i file | L'antivirus blocca l'app: aggiungi l'eccezione (vedi *Requisiti*). |
| «File in uso da un altro programma» | Chiudi lettore video e finestre di Esplora file sulla cartella, poi ripremi «Ciak, si gira!». |
| Doppione da togliere | Stato → Doppioni, scegli la copia peggiore e premi «Elimina questo file…» (va nel Cestino). |
| L'exe è sparito | Quasi certamente è in quarantena nell'antivirus: ripristinalo e aggiungi l'eccezione. |
| Film sbagliato | «Non è questo film? Cerca…». Se manca l'anno nel nome, aggiungerlo aiuta molto. |
| Una puntata presa per un film | «Cerca…» → 📺 Serie TV → la serie → stagione ed episodio. |
| Genere che non ti convince | «Cambia genere…»: la scelta viene ricordata. |

## Sviluppo
```powershell
pip install -r requirements-dev.txt
python main.py        # avvia dal sorgente
python -m pytest      # test automatici (oltre 230, circa un minuto)
python tools/make_licenses.py   # aggiorna LICENZE.txt (componenti di terze parti)
.\build.ps1           # crea dist\ReorderFilm.exe
```

I **test automatici** (`tests/`) controllano pulizia dei nomi, parti e CD, saghe, generi, doppioni, sottotitoli, spostamenti e annulla su file veri, archivio sull'hard disk e cache TMDb. Non usano internet (TMDb è simulato) e non toccano i dati veri: impostazioni e cache finiscono in cartelle temporanee. Vanno lanciati prima di ogni nuova versione.

**Su GitHub, in automatico:**
- a ogni caricamento sul ramo `main` si lanciano i test (*Actions → Test*);
- per pubblicare una nuova versione: aggiorna `APP_VERSION` in `reorder_film/__init__.py`, aggiungi le novità in cima a `CHANGELOG.md`, fai il commit e carica un tag con lo stesso numero:
  ```powershell
  git tag v2.1.0
  git push origin v2.1.0
  ```
  GitHub lancia i test, crea `ReorderFilm.exe` e lo pubblica nelle **Releases** con le novità della versione (*Actions → Release*). Se il tag non corrisponde ad `APP_VERSION`, si ferma.

Struttura del codice:
- `reorder_film/parser.py`: pulizia dei nomi, parti e CD, lettere camuffate;
- `reorder_film/tmdb.py`: client TMDb e cache (saghe, regia, Sportivo);
- `reorder_film/organizer.py`: scansione, piano delle cartelle, spostamenti, annulla;
- `reorder_film/library.py`: archivio SQLite sull'hard disk;
- `reorder_film/trash.py`: eliminazione nel Cestino di Windows;
- `reorder_film/videoinfo.py`: qualità, durata e lingue dal file (MediaInfo);
- `reorder_film/gui/`: interfaccia (PySide6):
  - `main_window.py`: la finestra principale, che unisce le parti seguenti, ognuna nel suo file;
  - `window_ui.py`: costruzione di barre, viste e scheda;
  - `window_views.py`: viste, Home, filtri, Cineportale/Riorganizza e statistiche;
  - `window_analysis.py`: analisi, «Ciak, si gira!», annulla e copie di sicurezza;
  - `window_actions.py`: azioni sui titoli (cerca, genere, serie, riproduci, elimina);
  - `window_detail.py`, `detail_widgets.py` e `detail_popup.py`: scheda a pop-up del titolo, sfondo di scena, saga e film simili;
  - `saga_page.py`: la pagina della saga (tutti i film, visti e mancanti);
  - `splash.py`: la schermata di avvio (logo, poi dissolvenza nella finestra);
  - `player_osd.py`: le scritte del lettore sopra il video (indicatore al centro e schermata di pausa);
  - `icons.py`: le icone a linea dei pulsanti e dei menu;
  - `hero.py`: la vetrina in cima alla Home;
  - `frost.py` e `animated.py`: l'effetto vetro e le icone animate; il carattere dei titoli (Bebas Neue, SIL OFL) è in `assets/fonts`;
  - `player.py` e `window_player.py`: il lettore integrato, il punto raggiunto, «Continua a guardare» e i visti;
  - `power.py`: schermo acceso durante i film;
  - `remote.py` e `window_remote.py`: il telefono come telecomando (con il codice QR di [segno](https://github.com/heuer/segno), licenza BSD);
  - `toast.py`: i messaggi a comparsa;
  - `welcome.py`: la configurazione guidata del primo avvio;
  - `window_lists.py` e `my_lists.py`: Preferiti, liste personali e finestra «Le mie liste»;
  - `window_tv.py` e `tv_mode.py`: modalità TV a schermo intero;
  - `tonight.py`: «Cosa guardo stasera?»;
  - `helpers.py`: testi, HTML e immagini usati dalla finestra;
  - `home.py`, `series_dialog.py`, `dialogs.py`, `model.py`, `widgets.py`, `workers.py`: Home, scheda della serie, finestre di dialogo, modello dei dati, disegno delle locandine, lavori in sottofondo.

---

**Componenti di terze parti**: l'elenco completo, con licenze e indirizzi del codice sorgente, è in [`LICENZE.txt`](LICENZE.txt), accanto all'exe e dentro l'app (*Impostazioni → Informazioni su Reorder Film → Licenze di terze parti*). Qt/PySide6 e FFmpeg (il motore del lettore) sono sotto licenza LGPL; l'elenco si rigenera con `python tools/make_licenses.py`.

Lettura dei file video: [MediaInfo](https://mediaarea.net/MediaInfo) (licenza BSD-2-Clause), tramite pymediainfo.

Dati e locandine: [TMDB](https://www.themoviedb.org). Questo prodotto usa le API di TMDB ma non è approvato né certificato da TMDB.
