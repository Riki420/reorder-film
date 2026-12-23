# Novità di Reorder Film

Le versioni seguono lo schema `MAGGIORE.MINORE.CORREZIONE`:
- **MAGGIORE** per i grandi cambiamenti;
- **MINORE** per le nuove funzioni;
- **CORREZIONE** per i soli errori corretti.

Ogni versione ha il suo exe nella pagina **Releases** del repository GitHub.

## 4.40.0 — 23 dicembre 2026

### 💽 Più dischi insieme
- In **Riorganizza** c'è l'elenco dei dischi analizzati (compare quando sono almeno due), con nome, spazio libero e numero di file. Un clic apre un disco collegato; quelli scollegati sono in grigio.
- **Analizza tutti** aggiorna uno dopo l'altro i dischi collegati e alla fine torna a quello aperto. «Interrompi» ferma tutto. Nessun file viene spostato: «Ciak, si gira!» lavora sempre solo sul disco aperto.
- Un disco già analizzato viene **riconosciuto appena lo colleghi**, anche se Windows gli ha cambiato lettera: i suoi film si possono guardare subito, e all'avvio si riapre l'ultimo disco dove si trova adesso.

### 🔧 Corretto
- Un disco scollegato poteva risultare collegato se un altro disco aveva preso la sua lettera.

## 4.39.0 — 22 dicembre 2026

### 📁 Una cartella per ogni raccolta di corti
- In Riorganizza i corti vanno in `Film\Corti\Looney Tunes e Merrie Melodies`, `Film\Corti\Corti Disney`, `Film\Corti\Corti Pixar` e `Film\Corti\Altri corti`. Le cartelle si creano solo se servono.
- L'app riconosce la raccolta anche dalla cartella: un cartone messo a mano in una di queste viene cercato fra quelli di quella raccolta.

## 4.38.1 — 22 dicembre 2026

### 🔧 Looney Tunes con la locandina sbagliata
- Nelle raccolte numerate («2_05_Le_avventure_di_Robin_Hood…») alcuni cartoni prendevano la locandina di un film qualsiasi. Ora si cercano solo fra i Looney Tunes e Merrie Melodies di TMDb, anche quando il titolo italiano è un po' diverso o scritto male.
- Riconosciuti anche alcuni titoli del doppiaggio che TMDb non ha: «Mi piace cantare», «Uno strano concerto», «Il cavaliere Bugs», «Un maritozzo scarlatto».
- Un cartone che non si trova resta fra i Corti senza locandina, invece di averne una a caso. Un titolo scelto a mano non viene più ricontrollato.

## 4.38.0 — 22 dicembre 2026

### 🎞 La scheda Corti
- **Corti** è una nuova scheda accanto a Film e Serie TV (compare quando nella collezione c'è almeno un corto), anche in modalità TV. Dentro c'è una riga per raccolta: **Looney Tunes e Merrie Melodies**, **Corti Disney**, **Corti Pixar** e gli altri.
- Per TMDb i vecchi corti sono film come gli altri: l'app li riconosce dalla durata (fino a 40 minuti) e da chi li ha prodotti, qualunque sia il nome del file. La prima analisi dopo l'aggiornamento è un po' più lunga, perché scarica questi dati.
- I corti con la data nel nome (`LT_02_11_1946_…`, `MM_03_05_1952_…`) non sono più una serie: stanno nella stessa raccolta degli altri e, quando TMDb li conosce, hanno locandina e trama. I file restano dove sono.
- Nella Home i corti hanno una riga sola e non coprono più i film appena aggiunti; «Cosa guardo stasera?» li propone solo se li scegli.
- In Riorganizza gli altri corti vanno in `Film\Corti`. Con «Cambia genere…» puoi mettere o togliere un titolo dai Corti.

### 🔧 Riconoscimento
- Nelle raccolte numerate di corti (`1_01 …`, `1_02 …`) un file abbinato al film sbagliato o non trovato viene cercato di nuovo fra i corti dello stesso studio: «Pazzo di te» è il cartone del 1953, non la commedia del 2000.

## 4.37.0 — 21 dicembre 2026

### 🎨 Colori dal film
- Nella Home lo sfondo della finestra e la barra in alto si tingono piano del colore del titolo in vetrina: rosso per Alien, verde per Jaws. Il colore scivola dall'uno all'altro quando la vetrina cambia titolo e si spegne nelle altre schermate.
- Con il tema chiaro diventa un pastello leggero dello stesso tono.
- Si spegne in Impostazioni → Aspetto → «Colori dal film».

## 4.36.0 — 20 dicembre 2026

### 📦 Setup e aggiornamenti
- **`ReorderFilmSetup.exe`**: un setup vero. Installa per il tuo utente senza permessi da amministratore, con le icone nel menu Start e sul desktop, la guida PDF a portata di mano e la disinstallazione da Impostazioni di Windows. I tuoi dati non si toccano mai.
- **Aggiornamenti attivi**: l'app controlla le nuove versioni nelle Releases di GitHub e si aggiorna con un clic (Impostazioni → Informazioni → Controlla aggiornamenti).
- GitHub crea e pubblica da solo sia il setup sia l'exe a ogni nuova versione.

### 🔑 Chiave da un file
- **«Carica da file…»** nel benvenuto e nelle Impostazioni: scegli un file di testo con la chiave TMDb (per esempio dalla chiavetta) e l'app la trova e la verifica. La chiave non è mai dentro l'app né nel setup.

## 4.35.0 — 20 dicembre 2026

### 🎨 Ritocchi grafici (dalla revisione delle schermate)
- **Vetrina più compatta**: etichetta, titolo, dati e trama si appoggiano sopra «Guarda» e «Scheda» invece di partire dall'alto; niente più vuoto in mezzo, l'immagine del film resta più libera.
- **Anno e voto subito sotto il titolo** nelle schede delle locandine (prima restavano in fondo, staccati).
- **Riorganizza**: le intestazioni delle colonne sono allineate a sinistra come il testo sotto.

## 4.34.0 — 20 dicembre 2026

### ⚙️ Impostazioni ridisegnate
- **Menu a sinistra** con sei sezioni: Generale, Aspetto, Sottotitoli, Chiave TMDb, Catalogo e copie, Informazioni. Ogni voce ha una riga che spiega a cosa serve.
- **Interruttori** al posto delle caselle; scelte a pulsanti al posto dei menu a tendina.
- **Aspetto**: il tema si sceglie da due **miniature** (Scuro · la sala, Chiaro · il foyer); un avviso ricorda che tema e testo cambiano al prossimo avvio.
- **Sottotitoli**: **anteprima dal vivo** su una scena luminosa, che cambia mentre scegli dimensione, colore e riquadro.
- **Chiave TMDb**: se c'è già, si vede solo «✓ Chiave collegata ····1234» con «Cambia chiave»; le istruzioni compaiono solo quando servono.
- **Si salva anche senza internet**: la chiave si verifica solo se l'hai cambiata (prima, offline, non si poteva salvare nemmeno il tema).

## 4.33.0 — 20 dicembre 2026

### 🔤 Sottotitoli a modo tuo
- Nelle Impostazioni: **dimensione** (piccoli, normali, grandi, molto grandi), **colore** (bianchi o gialli) e **riquadro scuro dietro il testo**, per leggerli bene anche sulle scene chiare e da lontano. Valgono per i sottotitoli in file .srt.

### 🎞️ Anteprima sulla barra del tempo
- Nel lettore, passando il mouse sulla barra compare il **fotogramma di quel punto** con il minuto, come su YouTube.

### ☀️ Tema chiaro
- Nelle Impostazioni, **Tema: Scuro (sala) / Chiaro (foyer)**, dal prossimo avvio. Con il chiaro le pagine, gli elenchi e le finestre diventano color carta; **il lettore, la modalità TV e la vetrina** restano al buio, come al cinema.

## 4.32.0 — 20 dicembre 2026

### 📤 «Copia su…» più semplice
- I film vanno **direttamente nella cartella principale** della chiavetta (niente Film\Genere\…): chi la usa li trova subito. Due file con lo stesso nome diventano «Titolo [2]». Se servono, ci sono le opzioni (spente) **Mantieni le cartelle della collezione** e **Aggiungi i dati per Reorder Film**.
- **Scelta dei titoli dentro la finestra**: a sinistra tutta la collezione con caselle, locandina e dimensione, **ricerca**, filtri Tutti / Film / Serie TV, «Tutti i visibili» e «Nessuno»; un clic su tutta la riga spunta o toglie. I titoli selezionati prima arrivano già spuntati, in cima. Sotto, il totale (titoli e GB) confrontato con lo spazio libero.
- Nuovo pulsante con la **chiavetta** in alto, accanto al telefono, per aprire la copia in qualsiasi momento.

### Correzioni
- Le dimensioni sotto il MB comparivano come «771.484375 KB»: ora «771 KB».

## 4.31.1 — 20 dicembre 2026

### Correzioni
- Eliminando un file (o con la Pulizia) poteva comparire «Windows non ha potuto spostare il file nel Cestino (codice 32)»: il file era aperto in quel momento da un altro programma, spesso Reorder Film stessa che subito dopo l'avvio legge qualità e lingue dei file. Ora l'app **riprova da sola per qualche secondo**, e se il file resta occupato spiega cosa succede e cosa fare.

## 4.31.0 — 20 dicembre 2026

### 🧹 Pulizia
- **«Pulizia…»** in Riorganizza: i file lasciati dai download (.txt, .url, .torrent, .nfo dei gruppi, spezzoni «sample», Thumbs.db…) e le **cartelle rimaste vuote**, divisi per gruppi con il numero e lo spazio; si sceglie cosa togliere. Immagini e programmi (.exe) si propongono ma non sono spuntati.
- Si guarda solo in «Film», «Serie TV» e nella radice della collezione; video e sottotitoli non si toccano mai, e i file vanno nel **Cestino di Windows**. Sui dischi senza Cestino (chiavette) l'app lo dice e chiede una conferma in più.

### ⚠ «Cercali prima»
- Nell'anteprima del Ciak, se ci sono file non riconosciuti, un avviso propone di **cercarli prima** invece di riempire «Da verificare»: un clic e Riorganizza mostra solo quelli, pronti da cercare a mano.

### 💽 Salute del disco
- In Riorganizza, accanto allo spazio libero, un pallino con la **salute del disco** come la vede Windows (buona, attenzione, a rischio; anche lo spazio quasi finito è un «attenzione»). Un clic per i dettagli: nome, tipo, spazio e, quando Windows li fornisce, temperatura, ore di accensione, usura ed errori di lettura.

## 4.30.0 — 20 dicembre 2026

### 🗂 Riorganizza più ordinata
- Al posto dei quattro riquadri con i numeri, una fila di **filtri con il conteggio**: *Tutti · Da sistemare · Da verificare · Già in ordine · Doppioni* (quest'ultimo solo se ce ne sono). Un clic mostra solo quel gruppo; accanto, «Seleziona tutti».
- L'elenco è **ordinato per importanza**: prima i «da verificare», poi quelli da sistemare, in fondo quelli già in ordine, che ora dicono **«✓ già in ordine»** in verde invece di «(nessuna modifica)».
- Le opzioni sono **interruttori compatti** nella barra in basso (*Rinomina · Per genere · Saghe · «Da verificare»*), con la spiegazione completa nel suggerimento: niente più testi tagliati.
- In Riorganizza non ci sono più «Cosa guardo stasera?» e «Le mie liste», che restano nel Cineportale.
- Nel filtro «Stato» anche *Da sistemare* e *Già in ordine*.

## 4.29.0 — 20 dicembre 2026

### 🎬 «Prima del ciak»: l'anteprima di cosa succede
- Premendo **«Ciak, si gira!»** si apre una finestra con **file per file** cosa sta per succedere: come si chiama ora e dove era, come si chiamerà e dove andrà.
- In alto il riepilogo: quanti file, quanti rinominati, quanti spostati e in quante cartelle (e quante nuove), quanti finiscono in «Da verificare» (in oro), quanti sottotitoli vanno accanto al loro film.
- Filtri **Tutti / Rinominati / Spostati / Da verificare / Sottotitoli** e una casella per **cercare** un titolo.
- **Togli la spunta** a quello che non ti convince: resta com'è (la riga diventa grigia) e il pulsante dice quanti file si sistemeranno davvero.

## 4.28.0 — 20 dicembre 2026

### 📤 Copia su chiavetta, altro disco o cartella
- **«Copia su…»** nel tasto destro (anche su più titoli selezionati con Ctrl o Maiusc) e nella scheda del film: una copia dei film scelti, con i loro sottotitoli; per una serie tutti gli episodi, per un film in più parti tutte le parti. Gli originali restano dove sono.
- Si sceglie fra le **chiavette e i dischi collegati** (con spazio libero e formato) o una cartella qualsiasi.
- **Controlli prima di partire**: spazio sufficiente, e il limite delle **chiavette FAT32** (niente file oltre 4 GB): l'app dice quali film non ci stanno e copia gli altri. I file già presenti con la stessa dimensione si saltano.
- Durante la copia: barra, MB/s, tempo che manca e **Annulla** (nessun file lasciato a metà).
- Sulla destinazione i film arrivano con la stessa struttura (`Film\Genere\Titolo (Anno).mkv`) e con un piccolo **archivio con dati e locandine**: collegata a un PC con Reorder Film, la collezione compare subito, anche senza internet.

## 4.27.1 — 20 dicembre 2026

### Ritocchi e correzioni
- Nella scheda dei film non c'è più l'elenco «Da scoprire (su TMDb)»: restano solo i film simili che hai nella collezione (e se non ce n'è nessuno la sezione non compare).
- Il catalogo di tutti i dischi non si può più chiudere mentre si sta aggiornando in sottofondo (poteva far chiudere l'app, per esempio cambiando la sua cartella durante un aggiornamento).

## 4.27.0 — 20 dicembre 2026

### 🎬 Il Cineportale come la modalità TV
- **Vetrina senza riquadro**: l'immagine di scena sfuma nello sfondo, con l'**alone del colore del film** dietro al testo (anche lui in dissolvenza da un titolo all'altro).
- Logo o titolo, la riga dei dati e le **etichette della qualità** (1080p/4K, HDR, audio, sottotitoli) come in TV; sotto, «Arrivato a 45:12» con la barretta o «✓ Già visto»; testi con l'ombra, leggibili anche su immagini chiare.
- Due pulsanti: **▶ Guarda** (che diventa «Riprendi da…»; per una serie apre gli episodi) e **Scheda**.
- Nelle righe, la locandina sotto il mouse ha la **cornice oro** come quella scelta in modalità TV.

## 4.26.0 — 20 dicembre 2026

### 💽 Catalogo di tutti i dischi
- Ogni disco analizzato entra in un **catalogo unico**: accanto ai film del disco aperto compaiono quelli degli altri dischi, anche **scollegati** e **senza internet**, con locandina, scheda, trama e ricerca come sempre.
- Sulle locandine un'etichetta con il **nome del disco** («4T FILM»); se il disco è scollegato la locandina è un po' velata e «Guarda» dice quale disco collegare. Se il disco è collegato, il film parte normalmente.
- In **Riorganizza** si vede solo il disco aperto: i film degli altri dischi non si spostano né si rinominano da qui.
- Visti, punto raggiunto e liste degli altri dischi compaiono anche a disco scollegato (restano salvati sul disco di ogni film).
- Senza nessun disco collegato, all'avvio si apre direttamente il catalogo.
- Il catalogo sta in `%APPDATA%\ReorderFilm\catalogo`; nelle **Impostazioni → Catalogo di tutti i dischi** si può scegliere un'altra cartella (quello che c'è viene copiato). I dati di TMDb si rinnovano ogni 6 mesi, come chiedono le loro regole; titoli, posizione dei file e i tuoi dati restano per sempre.

## 4.25.1 — 20 dicembre 2026

### Ritocchi
- Nella riga **I più votati** il numero **10** non finisce più sopra la locandina del 9: i numeri a due cifre si stringono in larghezza e restano alti come gli altri (anche in modalità TV).
- La **vetrina** in cima alla Home è un po' più alta (390 pixel invece di 340).

## 4.25.0 — 20 dicembre 2026

### 🔑 La chiave TMDb, facile
- **Configurazione guidata nuova**: tre passaggi numerati con i pulsanti che aprono le pagine giuste di TMDb; i testi da mettere nel modulo di TMDb (Nome, URL e Sommario dell'applicazione) già pronti, ognuno con il suo pulsante **Copia**.
- **La chiave si trova da sola**: quando copi la chiave dalla pagina di TMDb (la Chiave API o l'API Read Access Token), l'app se ne accorge, la inserisce e la verifica.
- **Guida illustrata in PDF** («Guida chiave TMDb.pdf»): ogni passaggio con la schermata vera di TMDb e i punti dove cliccare cerchiati e numerati. Si apre dal pulsante *Guida illustrata (PDF)* nella configurazione guidata e nelle Impostazioni, e sta anche accanto all'exe, da mandare a chi ne ha bisogno.

## 4.24.0 — 19 dicembre 2026

### 🔎 Gli ultimi «da verificare»
- **Le ricerche fallite con le regole vecchie si riprovano** (una volta): prima una ricerca senza risultato restava tale per 6 mesi, anche quando le regole nuove l'avrebbero trovata. Così «Greystoke» e «Hercules» (1997) ora si riconoscono.
- **L'anno giusto** quando nel nome ce n'è più di uno: quello seguito dalle sigle tecniche («L.Evocazione.The.Conjuring.**2013**.BRrip … mutu_1980» → *L'evocazione - The Conjuring*).
- **Miniserie TV** salvate come film: se il titolo non è un film si prova fra le serie, solo se il risultato è quasi identico («I Langolieri», 1995).
- Altri tentativi: due parole che sono una sola («Page Master» → *Pagemaster*), il trattino come spazio, l'inizio del titolo quando un numero lo separa dal resto («Melissa P. 100 colpi di spazzola» → *Melissa P.*).

## 4.23.1 — 19 dicembre 2026

### Correzioni
- Alcuni corti Looney Tunes comparivano con la locandina e i dati di serie e film sbagliati («PRS 01», «18H02», «29 10 88», «M3GAN 2.0»…): erano abbinamenti fatti dalle versioni precedenti, quando la data del nome veniva letta come titolo, e rimasti nell'archivio. Ora i corti ignorano quegli abbinamenti e tornano tutti nella scheda «Looney Tunes e Merrie Melodies»; alla prossima analisi le voci sbagliate (320) vengono tolte dall'archivio.

## 4.23.0 — 19 dicembre 2026

### 🐰 Corti Looney Tunes e Merrie Melodies
- I file come `LT_02_11_1946_La_minaccia_del_topo_Mouse.avi` o `MM_03_05_1952_Silvestro_e_cappuccetto.avi` sono riconosciuti dal nome: **una sola scheda «Looney Tunes e Merrie Melodies»**, come una serie, con gli **anni** al posto delle stagioni e i corti di ogni anno in ordine di uscita, con il titolo italiano.
- Non vengono cercati su TMDb (i titoli inglesi nei nomi sono troncati) e **restano dove sono**, con il loro nome.

### 🔎 Altri nomi riconosciuti
- «Watch Garfield 2006 mp4 473661», «Lilo amp Stitch» (la & scritta come nelle pagine web), «Io sto con gli ippopotami (1ª Parte)», «…Despecialized Edition», «Sadame no Fansub», «… versione integrale» (ma «La versione di Barney» resta com'è).
- CD1/CD2 dentro una cartella «CD1»: il titolo è quello della cartella sopra («The.Worst.Horror.Movie.Ever.Made.2005\CD1\twhmem1-hvid.avi»).
- Altri tentativi: parole attaccate («CineseBruno Bozzetto»), il testo dopo un numero («Special TV 02 La storia di Trunks»), prima della virgola, l'inizio o la fine dei titoli quando il resto sono attori o il regista («Gallo cedrone Carlo Verdone», «Sopauvissuto The martian»), i titoli che cominciano così («Greystoke» → *Greystoke - La leggenda di Tarzan…*), «Star Wars Episodio IV» → *Guerre stellari*.
- Prova sui nomi veri: 72 su 76 riconosciuti, nessuno sbagliato.

### Più prudenza
- Con un tentativo di riserva, se il nome del file ha l'anno il film trovato deve avere lo stesso anno (±1): «Grano rosso sangue Runaway (2018)» non diventa più il film del 1984. E il titolo trovato deve somigliare a quello cercato, non basta l'anno.

## 4.22.0 — 19 dicembre 2026

### 🔎 Ancora più film riconosciuti
- **Parole tecniche prima del titolo**: «Divx.ITA.Requiem.For.A.Dream», «DivX_ita_Mamma_ho_Riperso_l'Aereo», «DivX Ita - Full metal jacket» (prima restava solo «DivX»).
- **Canali e siti davanti**: «@film_down_load GENERAZIONE PROTEUS», «@down_load_film_One_Piece…», «… -parte-1-IL RITORNO DEI MORTI VIVENTI».
- **Estensioni e numeri dentro il nome**: «La.banda.dei.babbi.natale.CB01.mkv.mp4», «Cappuccetto rosso sangue mkv 369105».
- **Due metà numerate**: «Death_of_a_Salesman_01_JackTorrents» e «…_02_…» sono la parte 1 e 2 dello stesso film.
- **CD1.avi, CD2.avi** senza titolo: il titolo è quello della cartella («Gran Torino», «SAW III», «The Orphanage»).
- **Contenuti speciali** («bonus 1.avi», «Extras», «Making of») non finiscono più tra i film.
- Altri tentativi quando il titolo non si trova: la metà più lunga intorno a un trattino («Sergio Leone-Per qualche dollaro in più», «Eyes wide shut-Kubrick»), senza il numero finale («American Pie 1», «Gr4v1ty 72» → *Gravity*), senza il nome della cartella ripetuto davanti («Aldo Giovanni e Giacomo Così è la vita»), le ultime parole dei titoli lunghi («Bud Spencer & Terence Hill Porgi l'altra guancia»), «Guerre Stellari» → «Star Wars», e il trattino lungo («Clerks 2 – Cercasi commessi» → *Clerks II*).

### Correzioni
- «The.Breakfast.Club» diventava «The» (.Club scambiato per un sito); «The Final Destination», «Apocalypse Now», «The Thin Red Line» e «Full Monty» venivano tagliati («Final», «Now», «Line», «Full» erano tra le parole tecniche).
- Un titolo trovato solo togliendo l'ultima parola deve somigliare di più: «Lillo e Stitch» non diventa più «Lillo e Greg».
- I numeri romani restano maiuscoli («SAW III», non «Saw Iii»).

## 4.21.0 — 19 dicembre 2026

### 🔎 Più film riconosciuti dai nomi difficili
- **Numeri d'ordine** in testa: «01_Poltergeist…», «03_L.Armata.Delle.Tenebre», «04 La vendetta divina» (i titoli che cominciano davvero con un numero, come «21 Jump Street» o «300», restano come sono).
- **Parentesi e parole in testa**: «(DivX-ITA) Tel chi el telun», «( Horror) Saw IV», «mm The Shining», «thecollector@THE SHINING».
- **La cartella aiuta**: i file numerati dentro «dragonball movies» diventano i film di Dragon Ball Z giusti, anche quando lo stesso titolo («Il più forte del mondo») esiste per altri film.
- Se il titolo non si trova, si provano anche le due metà intorno a « - » («Tel chi el telun - Aldo, Giovanni e Giacomo») e il nome senza doppie («Lillo e Stitch 2» → *Lilo & Stitch 2*).
- «Film (2).mkv», la copia fatta da Windows, non diventa più «Film 2».
- Prova sui file veri: 16 su 17 riconosciuti; quello rimasto resta «da verificare» invece di finire su un film sbagliato.

## 4.20.1 — 19 dicembre 2026

### Correzioni
- Tornando indietro dal lettore l'app poteva **smettere di rispondere**. Il lettore ora si chiude con più ordine: prima spegne indicatore, schermata di pausa, sottotitoli e timer, poi il video; la schermata di pausa non si riapre più a ogni movimento del mouse.
- **Registratore di blocchi**: se la finestra resta ferma più di 8 secondi, nel registro degli errori (`%APPDATA%\ReorderFilm\errori.log`) viene annotato il punto esatto in cui è bloccata, per poterlo correggere.

## 4.20.0 — 19 dicembre 2026

### 🎬 Lettore più bello e più comodo
- **Indicatore al centro** del video per ogni comando: pausa e riprendi, ±10 secondi (con il punto raggiunto), volume con la barretta, muto, velocità, sincronia dei sottotitoli. Compare un attimo e sfuma.
- **Schermata di pausa**: dopo 4 secondi di pausa, su una sfumatura scura a sinistra, titolo, anno e generi, la trama e «Arrivato a 45:12 di 1:59:00 · finisce alle 22:47». Muovendo il mouse o premendo un tasto sparisce.
- **A che ora finisce**: accanto alla durata, «finisce alle 22:47» (tiene conto della velocità). Un clic sulla durata mostra invece quanto manca.
- **Velocità** 0,5× – 2× con il pulsante «1×» o con i tasti **−** e **+**.
- **Barra del tempo**: passando il mouse mostra il minuto sotto il puntatore, e un clic porta proprio lì; si ingrossa al passaggio.
- **Tasti nuovi**: **0–9** saltano a quel punto del film (5 = a metà), **Maiusc + ← →** un minuto indietro o avanti.
- **Il volume scelto viene ricordato** per la volta dopo.
- Aspetto: pulsante ▶ grande e tondo, barre con una leggera sfumatura, barra del tempo rossa sfumata.

### 📺 Modalità TV
- Spostandosi con le frecce, le **locandine e le righe scivolano** al loro posto invece di saltare; la locandina scelta si ingrandisce piano e la cornice oro compare in dissolvenza.
- In modalità TV ci sono ora anche **Continua a guardare** e **Già visti**, come nella Home.

### 🏠 Home
- Nuove righe **Serie da finire** (le serie iniziate e non finite) e **Saghe da finire** (per ogni saga iniziata, il prossimo film da vedere in ordine di uscita), anche in modalità TV.

## 4.19.0 — 19 dicembre 2026

### ✨ Schermata di avvio
- All'apertura compare subito una schermata con il logo, «Reorder Film · Il tuo cinema, in ordine» e una barretta oro che scorre, mentre l'app si prepara e riapre la collezione.
- Quando la collezione è pronta (al massimo dopo 6 secondi, anche se l'hard disk è lento a svegliarsi) la schermata sfuma e la finestra entra in dissolvenza.

## 4.18.0 — 19 dicembre 2026

### 📺 Modalità TV più completa
- **Scheda grande**: oltre a Guarda e Trailer ci sono **♡ Preferiti**, **Segna come visto** e **La saga**; se il film era iniziato, il pulsante diventa **▶ Riprendi da 45:12**. Con tanti pulsanti il testo si stringe per stare in una riga.
- **La saga a tutto schermo**, da comandare con frecce o telefono: immagine di scena, quanti film hai e quanti ne hai visti, **▶ Continua la saga** e tutte le locandine in ordine di uscita (anche quelle che non hai, scurite).
- **Punto raggiunto**: sotto i dati «Arrivato a 45:12» con la barretta, oppure «✓ Già visto»; sulle locandine la barretta rossa dei titoli iniziati e la spunta oro di quelli visti.
- **Colore del film**: dietro al testo un alone del colore che domina l'immagine di scena (rosso, blu, verde…), che cambia da un titolo all'altro.
- **Dissolvenza**: cambiando titolo l'immagine di scena sfuma nella nuova invece di cambiare di colpo.
- **Orologio** in alto a destra, anche nel salvaschermo.

## 4.17.0 — 19 dicembre 2026

### ⏭ Prossimo episodio durante i titoli di coda
- Negli ultimi 45 secondi di un episodio (i titoli di coda) parte già «Prossimo episodio: S01E03 · Titolo tra 10 s»: allo zero salta il resto dei titoli e parte l'episodio dopo. «Guarda ora» lo fa subito, «Annulla» lo ferma fino alla fine del file.

### 🎞 Pagina della saga
- Nella scheda di un film che fa parte di una saga c'è **Tutta la saga ›** (anche se ne hai un film solo): tutti i film della saga secondo TMDb in ordine di uscita, con l'immagine della saga, la trama e «Ne hai 4 su 6 · 2 già visti · ne mancano 2».
- I film visti hanno la spunta oro, quelli che non hai sono scuriti con «Non ce l'hai» (un clic apre la loro pagina su TMDb); un clic su uno dei tuoi apre la sua scheda.
- **Inizia / Continua la saga** fa partire il primo film della saga che hai e non hai ancora visto.
- La saga si scarica da TMDb la prima volta che la apri, poi resta salvata (6 mesi, come gli altri dati).

## 4.16.0 — 19 dicembre 2026

### 🏆 Classifica anche in modalità TV
- Nella riga **I più votati** della modalità TV ci sono i grandi numeri della classifica (contorno oro, la locandina appoggiata sopra), come nella Home; quello del titolo scelto è più acceso.

## 4.15.0 — 19 dicembre 2026

### 🎬 Logo del titolo
- In modalità TV e nella vetrina della Home, al posto del titolo scritto c'è il **logo del film** (la scritta come sulla locandina), da TMDb: in italiano se c'è, altrimenti in inglese. I loghi neri, che su sfondo scuro non si vedrebbero, lasciano il posto al titolo scritto.
- Il logo si scarica alla prima analisi online, una volta sola per tutta la collezione (come le immagini di scena), e scade dopo 6 mesi come le locandine.

### Correzioni
- In modalità TV i titoli lunghi venivano tagliati a metà della seconda riga: ora il titolo scritto si rimpicciolisce finché ci sta tutto.

## 4.14.0 — 19 dicembre 2026

### 💬 Sottotitoli scaricati a parte
- I sottotitoli con il nome del download e senza il loro video accanto (es. `Shrek.2001.1080p.BluRay.x264.YIFY-it.srt`) vengono **abbinati al film** con lo stesso titolo e anno, anche con «Sottotitoli Ita» nel nome o senza «Episodio».
- In Riorganizza compaiono nel riepilogo; **Ciak, si gira!** li sposta accanto al film con il nome giusto (`Shrek (2001).ita.srt`) e **Annulla** li rimette dov'erano.
- Nel dubbio restano dove sono; un sottotitolo che c'è già non viene mai sovrascritto.

### ♥ Cuore sulla locandina
- Nel Cineportale, passando col mouse su una locandina, il cuore in alto a destra aggiunge o toglie dai Preferiti senza aprire la scheda. Sui Preferiti il cuore pieno resta sempre visibile.

## 4.13.0 — 19 dicembre 2026

### 🎨 Ritocchi estetici
- **Titoli da cinema**: i titoli grandi usano Bebas Neue (incluso nell'app, licenza SIL OFL); i testi Segoe UI Variable su Windows 11.
- **Vetro smerigliato**: dietro la scheda la collezione si vede sfocata; pannello dei filtri e messaggi a comparsa a vetro; menu semitrasparenti con gli angoli arrotondati.
- **Etichetta delle serie** scura con il televisore e il numero di episodi, al posto di quella blu.
- **Icone animate**: il cuore dei Preferiti fa un battito; nuovo pulsante **✓ Visto** nella scheda, con la spunta che si disegna.

## 4.12.0 — 19 dicembre 2026

### 📱 Ricerca dal telefono
- Nella pagina del telecomando c'è una casella **Cerca**: quello che scrivi sul telefono si cerca nella collezione o in modalità TV, e le frecce scorrono i risultati.

### 🌙 Salvaschermo in modalità TV
- Dopo 5 minuti senza toccare niente scorrono a tutto schermo le immagini di scena dei tuoi film, con un lento avvicinamento e una dissolvenza. Un tasto qualsiasi torna dov'eri; non parte mentre guardi un film.

### 💬 Sottotitoli .srt
- Il lettore trova i **.srt accanto al film** (o in una sottocartella *Subs*) e ne riconosce la lingua dal nome. Se l'audio non è italiano, quello italiano si accende da solo.
- **G** anticipa e **H** ritarda i sottotitoli di mezzo secondo, per quelli fuori sincrono (anche dal menu Sottotitoli).

### Correzioni
- I test automatici potevano bloccarsi su una finestra di benvenuto aperta da una finestra di prova.

## 4.11.1 — 19 dicembre 2026

### Correzioni
- Alla chiusura l'app poteva andare in crash dopo aver già salvato tutto: le icone tenute in memoria venivano distrutte dopo Qt. Ora si svuotano prima.
- I test automatici si chiudevano a volte con un crash dopo essere passati tutti (stessa causa, più finestre di prova rimaste aperte): ora escono sempre puliti.

## 4.11.0 — 19 dicembre 2026

### ⬇ Controlla aggiornamenti
- Nuovo pulsante in **Impostazioni → Controlla aggiornamenti**: confronta la versione con l'ultima pubblicata, mostra le novità, scarica l'exe controllando che sia integro e con **Riavvia e aggiorna** sostituisce l'app e la riapre.
- All'avvio un controllo automatico, al massimo una volta al giorno.
- **Per ora spento**: serve un repository GitHub pubblico da cui scaricare gli exe (vedi README, «Aggiornamenti»).

## 4.10.0 — 19 dicembre 2026

### 🛟 Copie di sicurezza più complete
- Le copie sul PC ora salvano anche i **film visti** e il **punto raggiunto** nel lettore; il ripristino li riporta. Le copie fatte prima tengono i visti attuali.

### 📄 Licenze di terze parti
- Nuovo file **LICENZE.txt** (accanto all'exe e nella Release) con tutti i componenti inclusi, la loro licenza e dove trovare il codice sorgente: Qt/PySide6 e FFmpeg (LGPL), Requests, MediaInfo, Segno e gli altri.
- Si legge anche dall'app: *Impostazioni → Informazioni su Reorder Film → Licenze di terze parti*.

### 🔧 Correzioni
- `build.ps1` creava l'exe con opzioni vecchie, escludendo il motore del lettore integrato: ora usa lo stesso file di compilazione della Release.
- README aggiornato con le novità della 4.9.

## 4.9.0 — 18 dicembre 2026

### 📺 Modalità TV più leggibile
- Trama e dati con un'ombra e una sfumatura più scura: si leggono anche sopra immagini di scena molto chiare.
- Etichette della **qualità** (1080p/4K, HDR, audio, sottotitoli ITA) nella scheda grande e in alto.
- Pulsante **🎲 A caso** nella barra: apre la scheda di un titolo pescato fra quelli mostrati; «Un altro» ne pesca un altro.
- Caratteri un po' più grandi.

### ⚙ Dimensione del testo
- Nelle Impostazioni: Normale, Grande, Molto grande. Ingrandisce tutta la finestra (dal prossimo avvio) e i testi della modalità TV (subito).

## 4.8.0 — 18 dicembre 2026

### 📺 Stagioni ed episodi nella scheda della serie
- Nel Cineportale niente più finestra a parte: nella scheda della serie le stagioni sono pulsanti e sotto c'è l'elenco degli episodi (✓ visti, «visto al 40%» se iniziati).
- **← →** stagione, **↑ ↓** episodio, **Invio** guarda: uguale con la tastiera e con il telefono.
- All'apertura è già scelto l'episodio da cui continuare; il pulsante grande dice «Riprendi S01E02 da 10:00» o «Guarda S01E03».
- In modalità TV la finestra degli episodi si comanda col telefono e si chiude da sola prima di aprire il lettore (prima restava sopra e bloccava i comandi).

### 📱 Telecomando più reattivo
- Il comando parte al tocco (non al rilascio) e la connessione resta aperta fra un tasto e l'altro.

## 4.7.0 — 18 dicembre 2026

### ▶ Lettore
- **Lo schermo non si spegne** e il PC non va in sospensione finché il film va.
- **CD1 → CD2**: un film diviso in più file continua da solo con la parte successiva.
- **Comandi con le frecce**: ↑ porta ai pulsanti in basso, ← → li scorrono, Invio li preme, ↓ o Esc tornano al video.

### ✓ Già visti
- Nuova riga **Già visti** nella Home; nel filtro *Stato* **Già visti** e **Da vedere**.
- Dal tasto destro **Segna come visto** / **Segna come da vedere**, anche per una serie intera.

### 📱 Telefono come telecomando
- Icona del telefono in alto: un **codice QR** apre sul telefono una pagina con frecce, OK, Indietro, pausa, volume e Modalità TV.
- Solo sulla rete di casa, con un codice segreto nell'indirizzo; «Spegni il telecomando» lo ferma.

## 4.6.0 — 18 dicembre 2026

### ▶ Lettore integrato
- **Guarda** apre il film nel lettore dell'app (Qt con FFmpeg: mkv, mp4, avi, H.264 e H.265), a schermo intero, con comandi che spariscono da soli.
- **Riprende da dove eri rimasto**: la scheda mostra «Riprendi da 50:00»; nel lettore «Ricomincia dall'inizio».
- **Audio italiano** scelto da solo se c'è, altrimenti i **sottotitoli italiani**; menu Audio e Sottotitoli per cambiare.
- **Episodio successivo** in automatico per le serie (con conto alla rovescia e «Annulla»).
- Se un file non si legge: **Apri con il lettore esterno**, anche dalla scheda e dal tasto destro. Nelle Impostazioni si può tornare al lettore di Windows.

### 🍿 Continua a guardare
- Nuova riga in cima alla Home con i titoli iniziati e non finiti; **barretta** sulle locandine (rossa: a che punto sei, verde: visto).
- Il punto raggiunto è salvato nell'archivio sull'hard disk e resta anche dopo rinomine e spostamenti.

L'exe passa da 53 a 63 MB, per il motore video.

## 4.5.0 — 18 dicembre 2026

### 🎨 Grafica
- **Intestazione piatta e più bassa**: niente perforazioni della pellicola, logo e titolo su una barra scura con una linea sottile.
- **Filtri in un pannello**: un pulsante «Filtri» (con quanti ne sono attivi) apre genere, regista, anni, qualità e stato. I filtri attivi compaiono accanto alla ricerca come etichette con la ✕. Sparisce la riga dei menu.
- **Messaggi a comparsa** in basso a destra, che svaniscono da soli. Nel Cineportale la riga di stato si vede solo durante l'analisi.
- **Frecce sui bordi** delle righe della Home, solo passandoci sopra col mouse; niente più barra di scorrimento sotto le righe.
- **I più votati**: nuova riga della Home con i 10 titoli dal voto più alto e i grandi numeri di classifica.
- **Locandine in arrivo** con una sagoma grigia e un riflesso che scorre, invece del riquadro vuoto.
- **Scheda colorata dalla locandina** quando manca l'immagine di scena.

### 👋 Configurazione guidata
- Al primo avvio quattro passaggi: benvenuto, chiave TMDb (con verifica), cartella dei film e «Analizza ora».

## 4.4.0 — 18 dicembre 2026

- **Vetrina** più vivace: cambia titolo ogni 6 secondi (prima 9).
- **Filtro degli anni** con i soli decenni e «Anno sconosciuto»: niente più menu lunghissimo con un anno per riga.
- **Cartella, Analizza e spazio sul disco** solo in **Riorganizza**. Nel Cineportale compaiono solo se non c'è ancora una collezione aperta, per sceglierla.

## 4.3.0 — 18 dicembre 2026

### 🧹 Finestra più pulita
- **Cartella e Analizza** stanno in una riga sola, compatta, insieme ai messaggi e allo spazio sul disco: niente più striscia a tutta larghezza. L'icona della cartella nel campo apre la scelta della cartella (il pulsante «Sfoglia» non serve più).
- **Schede Home · Film · Serie TV** al posto di Home / Locandine / Elenco e dei pulsanti Tutti / Film / Serie TV: **Film** e **Serie TV** mostrano tutti i titoli in griglia, dalla A alla Z e senza divisione per anno. In Riorganizza le stesse schede (Tutti · Film · Serie TV) mostrano l'Elenco.
- **Informazioni** si apre dalle **Impostazioni** (pulsante «Informazioni su Reorder Film»): in alto restano solo Modalità TV e l'ingranaggio.
- Tolto il menu **Ordina**.

## 4.2.0 — 18 dicembre 2026

### 🖼 Locandine pulite nel Cineportale
- Solo locandina, titolo, anno e voto. Generi, qualità e doppioni compaiono **passandoci sopra col mouse**.
- Spunta, stato «fatto», «Da verificare» e titoli esclusi si vedono solo in **Riorganizza**, dove servono.

### ✨ Vetrina in cima alla Home
- Un grande riquadro con l'immagine di scena di un titolo in evidenza, titolo, dati, trama e **Apri la scheda**.
- Metà dei titoli fra gli ultimi arrivati, metà a caso fra quelli con un buon voto; cambia da solo ogni 9 secondi, con una dissolvenza. I pallini passano a un altro titolo.

### 🎞 Animazioni leggere
- La scheda compare con una breve dissolvenza salendo un poco.
- Le locandine si sollevano con un'ombra al passaggio del mouse.

### 📺 Modalità TV: prima la scheda
- **Invio** apre una scheda grande a tutto schermo con immagine di scena, locandina, dati e trama.
- Da lì **▶ Guarda** (o Stagioni ed episodi), **Trailer** e **Indietro**, con le frecce e Invio; **Esc** torna alla collezione.

## 4.1.0 — 18 dicembre 2026

### 🧭 Intestazione riordinata
- L'intestazione è più bassa: a sinistra il logo, **al centro Cineportale / Riorganizza**, a destra Modalità TV e i pulsanti a icona **Informazioni** e **Impostazioni**.
- La riga della cartella contiene solo percorso, **Sfoglia** e **Analizza**; l'icona della cartella nel campo apre anch'essa la scelta della cartella.
- **Seleziona tutti** si è spostato nella barra in basso di Riorganizza, accanto a «Ciak, si gira!», l'unico posto dove serve.
- Lo spazio sul disco ha un'icona a linea (un triangolo di avviso quando sta finendo).

### Correzioni
- Nel pulsante «Riorganizza · N» ricompariva l'emoji 🛠.

## 4.0.0 — 18 dicembre 2026

### ▶ Il film parte solo dalla scheda
- Niente più pulsante ▶ sulle locandine: **un clic apre sempre la scheda**, e il film si avvia da lì con **Guarda il film** (o Invio).
- Anche il tasto destro e «Cosa guardo stasera?» aprono la scheda invece del lettore video.

### 🪟 Nuovo layout della scheda
- In alto, sopra l'immagine di scena: locandina, titolo, anno, durata, generi, voto e i pulsanti **Guarda**, **Trailer**, **Preferito** e **Liste**.
- Sotto, su due colonne: a sinistra trama, stagioni, saga e simili; a destra il riquadro **Dettagli** (regia e generi cliccabili, saga, titolo originale, qualità, durata, audio, sottotitoli, dimensione), il file e gli strumenti.

### 🎨 Pulsanti più professionali in tutta l'app
- **Icone a linea** disegnate apposta, monocromatiche e nitide, al posto delle emoji colorate (pulsanti, menu del tasto destro, ricerca).
- Pulsanti **piatti**, senza sfumature, con la stessa altezza e lo stesso arrotondamento ovunque; testi in minuscolo («Analizza», «Ciak, si gira!», «Guarda il film»).
- Colori con un significato preciso: oro per l'azione principale, rosso per guardare e applicare, grigio per le secondarie; al passaggio del mouse un leggero schiarimento invece del bordo oro.

## 3.9.0 — 18 dicembre 2026

### 🪟 La scheda diventa un pop-up
- Niente più barra laterale: le locandine usano tutta la larghezza della finestra.
- **Un clic sulla locandina** apre la scheda a pop-up, più grande, sopra la collezione scurita. Nell'Elenco si apre con doppio clic o Invio.
- **▶** sulla locandina fa ancora partire subito il film; **Ctrl/Maiusc + clic** seleziona più titoli senza aprire la scheda.
- Nella scheda: **← →** (o le frecce ai lati) per il titolo precedente o successivo, **Invio** per guardare, **Esc** o un clic fuori per chiudere.
- I pulsanti della scheda (Preferito, Liste, Cambia genere…) valgono per il titolo mostrato; per più titoli insieme c'è il tasto destro.
- «Scheda» in «Cosa guardo stasera?» apre direttamente il pop-up.

## 3.8.0 — 18 dicembre 2026

### 🎞 Scheda del film e della serie rinnovata
- In alto l'immagine di scena con **locandina, titolo, anno e voto** affiancati.
- Qualità, durata, audio, sottotitoli e dimensione come **etichette**; **▶ Guarda**, Trailer, Preferito e Liste subito in vista.
- **Generi e regista cliccabili**: un clic mostra tutti i titoli di quel genere o di quel regista.
- Nuova sezione **La saga**: gli altri film della stessa saga che hai, come piccole locandine in ordine di uscita.
- **Film simili** che hai come piccole locandine; gli altri restano link a TMDb.
- Il file in fondo, con «✓ già in ordine» o il nuovo nome; gli strumenti per sistemare sono più discreti.

### Correzioni
- I generi non comparivano nella scheda dei film senza saga e delle serie.

## 3.7.0 — 18 dicembre 2026

### 📺 Modalità TV: ricerca e filtri
- In cima alla modalità TV c'è una barra con **ricerca**, **Tutti / Film / Serie TV**, **Genere**, **Anni** e **Liste**, tutta da usare con le frecce e Invio.
- Basta scrivere per cercare; i risultati compaiono dalla A alla Z e, se sono tanti, anche divisi per decennio.
- Genere, Anni e Liste si scelgono da un menu grande al centro dello schermo, con quanti titoli ha ogni voce.
- Si parte dai filtri della finestra; quelli cambiati in TV non toccano la finestra normale.

## 3.6.0 — 18 dicembre 2026

### 📋 Le mie liste
- Un nuovo pulsante mostra **tutte le liste** in una finestra: per ognuna le prime locandine a ventaglio, quanti titoli contiene (film e serie) e i primi nomi.
- **Apri ›** mostra le locandine di quella lista, con gli altri filtri azzerati. Dalla stessa finestra si crea, si rinomina e si elimina una lista.
- La finestra si apre anche dal menu *📋 Liste* del tasto destro.

## 3.5.0 — 18 dicembre 2026

### 🎲 Cosa guardo stasera?
- Un pulsante propone **tre titoli a caso** fra quelli che vedi, con locandina, dati e trama. Si guarda subito, si apre la scheda o si chiedono **altri 3** senza ripetizioni. Rispetta i filtri (genere, decennio, solo serie…).

### ♥ Preferiti e liste personali
- Preferiti e liste tue («Natale», «Con i bambini»…) dal tasto destro o dalla scheda. Ogni lista è una **riga della Home** e una voce del filtro *Stato*.
- Le liste stanno nell'archivio sull'hard disk e nelle copie di sicurezza.

### 📺 Modalità TV
- La collezione **a schermo intero** con immagine di scena, trama e locandine grandi, da usare con le frecce e Invio (F11 per entrare, Esc per uscire).

### Sfondi di scena e spazio sul disco
- In cima alla scheda c'è l'**immagine di scena** del film o della serie, sfumata dietro la locandina. Alla prima analisi online l'app la scarica per tutta la collezione, una volta sola.
- In alto a destra lo **spazio libero sul disco**, in arancione o in rosso quando sta finendo.

## 3.4.0 — 18 dicembre 2026

### Cerca: Film o Serie TV
- Nella finestra **Cerca** ora si sceglie in alto **🎬 Film** o **📺 Serie TV**.
- Una puntata che l'app aveva preso per un film (per esempio «Bravo Dooby Doo», senza `S01E08` nel nome) si sistema così: *Serie TV* → la serie (Johnny Bravo) → **stagione ed episodio** da un elenco con i titoli italiani, nella numerazione scelta per la serie. Il file si unisce alla serie e in Riorganizza viene proposto `Serie TV\Animazione\Johnny Bravo (1997)\Stagione 01\Johnny Bravo - S01E08 - Bravo Dooby Doo`.
- Funziona anche al contrario: un file preso per un episodio può diventare un film.
- La scelta viene ricordata sul PC e nell'archivio sull'hard disk (anche nelle copie di sicurezza). Gli archivi delle versioni precedenti vengono aggiornati da soli.

## 3.3.1 — 17 dicembre 2026

### Codice riordinato
- La finestra principale (oltre 1.700 righe in un solo file) è divisa in sei parti più piccole, una per argomento. Per chi usa l'app non cambia niente: le funzioni sono le stesse, controllate una per una.
- Nuova prova automatica che apre la finestra senza schermo, con film e serie, e passa da tutte le viste, modalità e filtri.

## 3.3.0 — 17 dicembre 2026

### Numerazione italiana degli episodi
- Alcune serie in Italia sono uscite con una numerazione diversa da TMDb. Per esempio in «Mucca e Pollo» TMDb conta anche i segmenti di «Io sono Donnola», che non hanno titolo italiano. Nella scheda della serie ora si sceglie la **numerazione**: «Come TMDb» o «Italiana», che salta gli episodi senza titolo italiano e rinumera 1, 2, 3…
- L'app la **propone** quando vede questo schema, ma non la attiva da sola.
- La scelta viene ricordata per ogni serie, anche nell'archivio sull'hard disk. Titoli, episodi mancanti e nomi dei file si aggiornano, e in «Riorganizza» compaiono le correzioni dei file già rinominati.

## 3.2.0 — 17 dicembre 2026

### Cineportale e Riorganizza
- Due schede in alto a sinistra: **🎬 Cineportale** per sfogliare e guardare la collezione, a tutto schermo, e **🛠 Riorganizza** per sistemare i file sul disco.
- Nel Cineportale spariscono i numeri della collezione e la barra con opzioni e «Ciak, si gira!»: più spazio per la Home.
- In Riorganizza tornano numeri, opzioni, riepilogo, «Annulla» e «Ciak, si gira!», e si passa all'Elenco, che mostra dove finirà ogni file.
- Il pulsante Riorganizza indica quanti file sono da sistemare (es. «Riorganizza · 9»). L'app ricorda l'ultima scheda usata.

## 3.1.0 — 17 dicembre 2026

### Scheda della serie
- Doppio clic (o ▶) sulla locandina di una serie apre la sua **scheda**: locandina, trama, ideatori, trailer e la scelta della **stagione** e dell'**episodio** da guardare.
- Per ogni stagione tutti gli episodi secondo TMDb: quelli che hai con ▶, durata, qualità e avviso audio; quelli che mancano in grigio; quelli non ancora usciti con la data di uscita.
- Si apre anche dal tasto «📺 Stagioni ed episodi» nella scheda laterale e dal menu del tasto destro.

## 3.0.0 — 17 dicembre 2026

### Serie TV
- **Gestione completa delle serie TV** (compresi i cartoni animati): riconoscimento con TMDb come serie, titoli italiani degli episodi, nomi nel formato standard `Serie - S01E02 - Titolo`, cartelle `Serie TV\<Genere>\<Serie (Anno)>\Stagione 01`.
- Episodi riconosciuti anche con il codice all'inizio (`4x01.Mucca.E.Pollo`), doppi (`S05E14E15`), dentro cartelle «Stagione N»/«Season N».
- **Stagioni ed episodi mancanti** nella scheda della serie.
- Pulsanti **Tutti / Film / Serie TV**; una scheda per serie nella Home e nelle Locandine, ogni episodio nell'Elenco.
- Ricerca manuale, genere e spunta di una serie valgono per tutti i suoi episodi.

### Nuova struttura della collezione
- Due cartelle principali, **`Film`** e **`Serie TV`**, ognuna divisa per genere. La collezione è la cartella che le contiene (di solito il disco, per esempio `E:\`); scegliendo `E:\Film` l'app propone `E:\`.
- Sul disco l'app guarda solo `Film`, `Serie TV` e i file sciolti: le altre cartelle non vengono toccate.
- L'archivio viene trasferito da solo da `E:\Film\.reorderfilm` a `E:\.reorderfilm`.

## 2.1.0 — 17 dicembre 2026

### Serie TV protette
- Gli **episodi di serie TV** vengono riconosciuti (`S01E02`, `1x03`, «Stagione 2 Episodio 4», cartelle «Season 1»/«Stagione 1», cartelle «Serie TV») e **lasciati esattamente dove sono**: niente rinomine, spostamenti o «Da verificare». Restano intatti anche i loro sottotitoli.
- Dopo l'analisi l'app dice quanti episodi ha lasciato intatti; la prima volta lo spiega con un messaggio.
- La gestione completa delle serie (riconoscimento con TMDb, cartelle «Serie/Stagione», episodi mancanti) arriverà in una versione successiva.

## 2.0.0 — 17 dicembre 2026

### Sfogliare la collezione
- **Home** in stile Netflix: «Aggiunti di recente» e poi un decennio per riga, con frecce e «Vedi tutti».
- **Ordinamento**: titolo, aggiunti di recente, anno, voto TMDb, durata, qualità.
- **Filtri** su due righe: genere (principale e secondario), regista, anno o decennio, qualità, stato; più «Azzera filtri».
- **Film simili** nella scheda: quelli che hai già (cliccabili) e quelli da scoprire.
- **Trailer**: tasto nella scheda e nel menu del tasto destro (prima in italiano, poi in inglese, altrimenti ricerca su YouTube).
- **Apertura istantanea** dell'ultima collezione.

### Qualità e file
- **Qualità, durata e lingue** lette dal file video (MediaInfo): etichette 4K/1080p/720p/SD e HDR, avviso «NO ITA».
- **Doppioni**: etichetta, filtro, elenco delle copie ed eliminazione nel Cestino di Windows.
- **Sottotitoli** rinominati con il nome standard (`Titolo (Anno).ita.forced.srt`).

### Riconoscimento e organizzazione
- **Saghe** raggruppate in una cartella, tutte nello stesso genere.
- **Film divisi in più file** in una cartella propria, con le etichette CD 1 / CD 2. «Parte 1» nel titolo non viene più scambiato per un CD.
- **Due generi per film**: il principale decide la cartella, il secondario vale nei filtri. Nuovo genere **Sportivo**.
- **Regia** dei film, con filtro e ricerca per regista.
- **Pulizia dei nomi**: siti e canali di streaming, lettere camuffate (`G4rf1eld`), titolo scritto a mano usato per trovare l'anno.

### Archivio e sicurezza
- **Archivio della collezione sull'hard disk**: viaggia con i film e funziona offline. I dati TMDb scadono dopo 6 mesi e si riscaricano dall'ID.
- **Copie di sicurezza** dell'archivio sul PC (ultime 10), con ripristino guidato.
- **Avviso** se Windows o l'antivirus bloccano la cartella, oppure se il disco è in sola lettura.

### Sviluppo
- Progetto su **GitHub**, con **test automatici** (pytest) lanciati da GitHub a ogni caricamento.
- L'exe di ogni versione viene creato e pubblicato da GitHub nelle **Releases**.
- Corretto: senza internet l'analisi si fermava con un errore nella lettura della cache.

## 1.0.0 — 5 dicembre 2026
- Prima versione: riconoscimento dei film con TMDb, rinomina in «Titolo (Anno)», cartelle per genere, «Da verificare», annulla dell'ultima operazione, vista Locandine ed Elenco, ricerca manuale e generi a mano.
