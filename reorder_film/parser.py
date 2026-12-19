"""Estrae titolo, anno e parte (CD1/CD2) da nomi di file "sporchi"."""

from __future__ import annotations

import re
from dataclasses import dataclass

VIDEO_EXTENSIONS = {
    ".mkv", ".mp4", ".avi", ".m4v", ".mov", ".wmv", ".mpg", ".mpeg",
    ".ts", ".m2ts", ".divx", ".xvid", ".flv", ".webm", ".ogm", ".vob", ".iso",
}

# File che seguono il film quando viene rinominato/spostato (stesso nome base).
SIDECAR_EXTENSIONS = {".srt", ".sub", ".idx", ".ass", ".ssa", ".vtt", ".smi", ".nfo"}

# Parole che indicano l'inizio della "spazzatura" tecnica nel nome.
JUNK_WORDS = {
    # risoluzione / sorgente
    "480p", "576p", "720p", "1080p", "1080i", "2160p", "4k", "uhd", "fhd", "hd", "sd",
    "bluray", "blu", "bdrip", "brrip", "bdremux", "remux", "bd", "bdmux", "dvdrip",
    "dvdscr", "dvd", "dvd5", "dvd9", "dvdmux", "webrip", "webdl", "web", "webmux",
    "hdtv", "hdrip", "tvrip", "satrip", "dtt", "dttrip", "cam", "camrip", "ts", "tc",
    "telesync", "screener", "scr", "r5", "hdcam", "hdts", "vhsrip",
    "amzn", "nf", "dsnp", "hmax", "atvp", "netflix", "amazon", "disney",
    # codec video / audio
    "x264", "x265", "h264", "h265", "hevc", "avc", "xvid", "divx", "av1", "vp9",
    "10bit", "8bit", "hdr", "hdr10", "dv", "dovi", "sdr",
    "ac3", "eac3", "dd", "dd5", "ddp", "ddp5", "dts", "dtshd", "truehd", "atmos",
    "aac", "mp3", "flac", "lpcm", "opus", "5", "51", "71", "2ch", "6ch",
    # lingua / sottotitoli
    "ita", "italian", "italiano", "eng", "english", "multi", "multisub", "dual",
    "dub", "dubbed", "sub", "subs", "subbed", "subita", "sottotitoli", "audio",
    "md", "ld", "mic", "ac3ita", "ita-eng", "itaeng", "spa", "fre", "ger",
    # versione / varie
    "extended", "uncut", "unrated", "remastered", "directors", "director's",
    "theatrical", "proper", "repack", "rerip", "internal", "limited", "complete",
    "cut", "edition", "imax", "3d", "sbs", "hsbs", "ou", "hou",
    "rip", "mux", "upscale", "upscaled", "dl", "fullhd",
    # estensioni finite dentro il nome («Film.mkv.mp4»), programmi di conversione
    "mkv", "mp4", "avi", "m4v", "converter",
    "despecialized", "integrale", "redux", "completo",
    # streaming
    "streaming", "stream", "streamingita", "gratis",
}

# Gruppi di rilascio e tag che talvolta precedono il titolo.
LEADING_JUNK = re.compile(
    r"^\s*(?:"
    r"\[[^\]]*\]"                                  # [qualunque cosa]
    r"|\{[^}]*\}"
    r"|\((?!\s*\d+\s*\))[^)]*\)"                    # (DivX-ITA), ( Horror) — ma non «(500) giorni insieme»
    r"|(?:www\.)?[a-z0-9\-]+\.(?:com|org|net|info|me|tv|to|it|cc|ws|biz|xyz|link|club|io|co|ch|eu|la|lt|ru|site|online)\b"
    r")\s*[-_.:]*\s*",
    re.IGNORECASE,
)

URL_ANYWHERE = re.compile(
    r"(?:https?://)?(?:www\.)[a-z0-9\-.]+\.[a-z]{2,6}\b|"
    r"\b[a-z0-9\-]+\.(?:com|org|net|info|tv|to|cc|ws|biz|xyz|link|club)\b",
    re.IGNORECASE,
)

# Siti e canali di streaming che finiscono nei nomi dei file, in qualunque posizione:
# "altadefinizione01", "CB01", "IlGenioDelloStreaming-2", "www.cb01.uno"…
STREAMING_SITES = (
    "altadefinizione(?:community|01|hd)?", "altastreaming", "cb01", "cineblog(?:01)?", "eurostreaming",
    "filmsenzalimiti", "filmpertutti", "guardaserie", "guardarefilm", "ilgeniodellostreaming",
    "streamingcommunity", "piratestreaming", "casacinema", "cinemalibero", "tantifilm", "ilcorsaronero",
    "corsaronero", "tntvillage", "netfluz[a-z]*", "italiafilm", "filmstreaming", "streamingita",
    "toonitalia", "animeworld", "animesaturn", "cineblog01", "mondoserie", "seriehd", "guardafilm",
    "altadefinizioneclick", "filmgratis", "ilmegashow", "piratebay", "ilcinemaonline",
)
_TLD = "com|org|net|info|tv|to|cc|ws|biz|xyz|link|club|io|co|it|me|uno|cloud|online|site|live|fun|one|top|vip|click|blog|zone|world|store|lol|nl|sx|bz|art|best|life|cafe|rest|shop|tech|space|website"
STREAMING_RE = re.compile(
    rf"(?<![A-Za-z0-9])@?(?:www\.)?(?:{'|'.join(STREAMING_SITES)})\d*(?:\.(?:{_TLD}))*(?:[-_]\d+)?(?![A-Za-z0-9])",
    re.IGNORECASE,
)

YEAR_RE = re.compile(r"(?<![0-9])(19[1-9][0-9]|20[0-4][0-9])(?![0-9])")
PART_RE = re.compile(
    r"(?:^|[\s._\-\[(])(cd|dvd|disc|disk|part|pt|parte)[\s._\-]?([1-9])(?=$|[\s._\-\])])",
    re.IGNORECASE,
)
# CD/DVD/Disc indicano sempre un pezzo di file; Part/Parte/Pt possono invece far parte
# del titolo ("Harry Potter e i Doni della Morte - Parte 1", "Dune - Parte due")
DISC_WORDS = {"cd", "dvd", "disc", "disk"}

_PART_WORDS = {
    1: ("1", "i", "uno", "one", "primo", "prima"),
    2: ("2", "ii", "due", "two", "secondo", "seconda"),
    3: ("3", "iii", "tre", "three", "terzo", "terza"),
    4: ("4", "iv", "quattro", "four"),
    5: ("5", "v", "cinque", "five"),
}


# Lettere camuffate da numeri e simboli ("G4rf1eld", "J@ck@ss", "$hrek"): i siti di
# streaming lo fanno per sfuggire ai filtri. "1" può essere sia i sia l.
_LEET = str.maketrans({"0": "o", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b",
                       "@": "a", "$": "s", "!": "i", "|": "l", "€": "e"})
_LEET_CHARS = set("013457 8@$!|€".replace(" ", ""))


def _is_leet_word(word: str) -> bool:
    return any(c.isalpha() for c in word) and any(c in _LEET_CHARS for c in word)


def deleet_variants(title: str) -> list[str]:
    """Possibili titoli veri di un titolo camuffato; lista vuota se non è camuffato.

    Le parole fatte solo di cifre ("300", "2012") restano come sono.
    """
    words = title.split(" ")
    if not any(_is_leet_word(w) for w in words):
        return []
    variants = []
    for one in ("i", "l"):
        fixed = [w.translate(_LEET).replace("1", one) if _is_leet_word(w) else w for w in words]
        text = " ".join(fixed)
        if text not in variants:
            variants.append(text)
        if not any("1" in w for w in words if _is_leet_word(w)):
            break
    return [_tidy_title(v) for v in variants]


def title_has_part(title: str, part: int) -> bool:
    """Il titolo di un film contiene "Parte 2", "Part II", "Volume 1", "Capitolo due"…?"""
    words = "|".join(_PART_WORDS.get(part, (str(part),)))
    return bool(re.search(
        rf"\b(?:parte|part|pt|vol|volume|capitolo|chapter|atto)\.?\s*(?:{words})\b", title, re.IGNORECASE,
    ))
RESOLUTION_RE = re.compile(r"\b\d{3,4}[pi]\b", re.IGNORECASE)
AUDIO_CHANNELS_RE = re.compile(r"\b[257]\.[01]\b")


@dataclass
class ParsedName:
    title: str
    year: int | None
    part: int | None
    # Per "Parte/Part/Pt N": il titolo con la parte inclusa. Se TMDb conosce un film con
    # quel titolo, è un film a sé e non un pezzo di file (vedi resolve_part).
    title_with_part: str | None = None
    # Il nome cominciava con un numero d'ordine ("01_Poltergeist…", "04 La vendetta divina"):
    # il file fa parte di una raccolta, e la cartella aiuta a capire quale
    indexed: bool = False

    @property
    def ambiguous_part(self) -> bool:
        return self.title_with_part is not None

    def as_whole_film(self) -> "ParsedName":
        """Stesso nome, ma "Parte N" fa parte del titolo: niente "- CD1"."""
        if self.title_with_part is None:
            return self
        return ParsedName(title=self.title_with_part, year=self.year, part=None)

    def as_split_file(self) -> "ParsedName":
        return ParsedName(title=self.title, year=self.year, part=self.part)

    @property
    def query(self) -> str:
        return self.title


def _normalize_separators(text: str) -> str:
    # I punti tra lettere singole vengono preservati come acronimi ("S.W.A.T.", "L.A.");
    # due lettere minuscole sono invece parole ("Harry.Potter.e.i.Doni")
    text = re.sub(r"\b(?:[A-Za-z]\.){2,}[A-Za-z]\b|\b[A-Z]\.[A-Z]\b",
                  lambda mm: mm.group(0).replace(".", "\x00"), text)
    text = AUDIO_CHANNELS_RE.sub(" ", text)
    text = re.sub(r"[._]+", " ", text)
    text = text.replace("\x00", ".")
    return re.sub(r"\s+", " ", text).strip()


# Parole tecniche che a volte stanno PRIMA del titolo («DivX ITA - Full metal jacket»)
LEADING_TECH = {"divx", "xvid", "ita", "italian", "dvdrip", "bdrip", "brrip", "webrip", "hdtv", "x264", "h264",
                "ac3", "dvd", "film", "video", "download", "down", "load", "watch"}


def _cut_at_junk(words: list[str]) -> list[str]:
    # via le parole tecniche in testa, se dopo resta un titolo
    while len(words) > 1 and re.sub(r"[^\w]", "", words[0]).lower() in LEADING_TECH:
        words = words[1:]
    while words and words[0] in ("-", "–"):
        words = words[1:]
    for i, word in enumerate(words):
        token = re.sub(r"[^\w'\-]", "", word).lower()
        if not token:
            continue
        bare = token.replace("-", "")
        if i == 0:
            continue  # la prima parola è sempre titolo (es. "Web", "Cam", "Dune")
        # numeri lunghi («476737») e nomi di siti di torrent («JackTorrents») chiudono il titolo
        if re.fullmatch(r"\d{5,}", token) or "torrent" in token:
            return words[:i]
        if token in JUNK_WORDS or bare in JUNK_WORDS or RESOLUTION_RE.fullmatch(token):
            return words[:i]
        # gruppo di rilascio attaccato con trattino, es. "x264-SPARKS"
        if "-" in token and token.split("-")[0] in JUNK_WORDS:
            return words[:i]
    return words


def _tidy_title(title: str) -> str:
    title = re.sub(r"[\[\](){}]", " ", title)
    title = re.sub(r"\s+-\s*$|^\s*-\s+", "", title)
    title = re.sub(r"\s*[-–:]+\s*$", "", title)
    title = re.sub(r"^\s*[-–:]+\s*", "", title)
    title = re.sub(r"\s+", " ", title).strip(" -_.,")
    # Se tutto maiuscolo o tutto minuscolo, mettiamo in forma leggibile.
    letters = [c for c in title if c.isalpha()]
    if letters and (all(c.isupper() for c in letters) or all(c.islower() for c in letters)):
        title = " ".join(
            w if w.isdigit() or "." in w else (w.upper() if re.fullmatch(r"[ivxIVX]{2,4}", w) else w.capitalize())
            for w in title.split(" ")
        )
    return title


ORDINAL_PART_RE = re.compile(r"[\s._\-(\[]*\b([1-9])\s*[ª°º]\s*parte\b[\s._\-)\]]*", re.IGNORECASE)


def parse_filename(stem: str) -> ParsedName:
    """Analizza il nome (senza estensione) e ricava titolo, anno e parte."""
    # «Io sto con gli ippopotami (1ª Parte)»: una metà del film
    ordinal = ORDINAL_PART_RE.search(stem)
    if ordinal and not PART_RE.search(stem):
        parsed = _parse(stem[: ordinal.start()] + " " + stem[ordinal.end():], int(ordinal.group(1)))
        return parsed
    m = PART_RE.search(stem)
    if not m:
        return _parse(stem, None)
    part = int(m.group(2))
    parsed = _parse(stem[: m.start()] + " " + stem[m.end():], part)
    if m.group(1).lower() not in DISC_WORDS:
        # "Parte 1": il titolo con la parte, ripulito allo stesso modo
        whole = _parse(stem[: m.start()] + f" Parte {part} " + stem[m.end():], None)
        if whole.title.lower() != parsed.title.lower():
            parsed.title_with_part = whole.title
    return parsed


def _parse(raw: str, part: int | None) -> ParsedName:
    # «Film (2).mkv»: la copia fatta da Windows, non un secondo film
    raw = re.sub(r"\s+\(\d\)\s*$", "", raw)
    stem = raw

    # Tag iniziali tipo "[www.sito.com] - " o "sito.org - "
    prev = None
    while prev != raw:
        prev = raw
        raw = LEADING_JUNK.sub("", raw, count=1)
    # «The.Breakfast.Club», «Ted.tv»: nei nomi con i punti una parola seguita da .club o
    # .tv è il titolo, non un sito (i siti veri hanno il www o stanno in STREAMING_RE)
    if raw.count(".") >= 2:
        raw = re.sub(r"(?:https?://)?www\.[a-z0-9\-.]+\.[a-z]{2,6}\b", " ", raw, flags=re.IGNORECASE)
    else:
        raw = URL_ANYWHERE.sub(" ", raw)
    raw = STREAMING_RE.sub(" ", raw)

    # Anno dentro parentesi: (2010) [2010]
    year = None
    bracket_year = re.search(r"[(\[]\s*(19[1-9][0-9]|20[0-4][0-9])\s*[)\]]", raw)
    if bracket_year:
        year = int(bracket_year.group(1))
        title_part = raw[: bracket_year.start()]
    else:
        title_part = None

    # Il contenuto tra quadre/graffe dopo il titolo è sempre spazzatura, come i nomi di
    # canali e account ("@NetfluzFilm", "@CartoonAnimeITA")
    cleaned = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", title_part if title_part is not None else raw)
    cleaned = re.sub(r"(?:^|(?<=[\s._\-]))@[A-Za-z][A-Za-z0-9]*", " ", cleaned)
    cleaned = re.sub(r"^[\s._\-]*(?:film[\s._]+)?down[\s._]*load(?:[\s._]+film)?\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^[\s._\-]*parte[\s._\-]*\d[\s._\-]*", " ", cleaned, flags=re.IGNORECASE)
    # «Lilo amp Stitch», «Tom_amp_Jerry»: la «&» scritta come nelle pagine web
    cleaned = re.sub(r"&amp;|(?<=[\s._])amp(?=[\s._])", " & ", cleaned, flags=re.IGNORECASE)
    # «Sadame no Fansub»: il nome di chi ha fatto i sottotitoli
    cleaned = re.sub(r"^.{0,30}?(?<![a-z])fansub(?![a-z])", " ", cleaned, flags=re.IGNORECASE)
    # «… - Versione Integrale», «redux versione integrale»: la versione, non il titolo
    cleaned = re.sub(r"(?<![a-z])versione[\s._-]+(?:integrale|estesa|completa)(?![a-z])", " ", cleaned,
                     flags=re.IGNORECASE)
    text = _normalize_separators(cleaned)

    if year is None:
        # Ultimo anno plausibile non in prima posizione (per "1917", "2012"...)
        matches = [mm for mm in YEAR_RE.finditer(text) if mm.start() > 0]
        if matches:
            # l'anno vero è quello seguito dalle sigle tecniche («…Conjuring.2013.BRrip 720p…
            # [MTX Group]mutu_1980»: 2013, non 1980); altrimenti l'ultimo
            def before_junk(mm) -> bool:
                after = text[mm.end():].split()
                return bool(after) and (re.sub(r"[^\w]", "", after[0]).lower() in JUNK_WORDS
                                        or bool(RESOLUTION_RE.fullmatch(after[0].lower())))
            tagged = [mm for mm in matches if before_junk(mm)]
            chosen = tagged[0] if tagged else matches[-1]
            year = int(chosen.group(1))
            text = text[: chosen.start()]

    # Rimuove parentesi tonde residue con contenuto tecnico
    text = re.sub(r"\(([^)]*)\)", lambda mm: " " if _is_junk_phrase(mm.group(1)) else " " + mm.group(1) + " ", text)
    words = _cut_at_junk(text.split())
    title = _tidy_title(" ".join(words))

    if not title:
        # Fallback: niente di riconoscibile, usiamo il nome normalizzato
        title = _tidy_title(_normalize_separators(stem))

    # «Death of a Salesman 01», «… 02»: due metà dello stesso film
    if part is None:
        half = re.search(r"\s0([1-9])$", title)
        if half and len(title) > half.start() + 2 and half.start() > 2:
            title, part = title[: half.start()].rstrip(" -"), int(half.group(1))

    # Numero d'ordine in testa: "01 La casa", "02_Che pasticcio…" (con lo zero davanti:
    # «21 Jump Street» o «300» restano come sono)
    indexed = False
    numbered = re.match(r"^0\d\s+(?=\S)", title)
    if numbered and len(title) > numbered.end() + 1:
        title = title[numbered.end():]
        indexed = True

    return ParsedName(title=title, year=year, part=part, indexed=indexed)


# titoli che TMDb conosce con un altro nome italiano
ALIASES = {"guerre stellari": "Star Wars", "star wars episodio iv una nuova speranza": "Guerre stellari",
           "star wars episodio iv": "Guerre stellari"}


def parse_path(path) -> ParsedName:
    """Il nome del file; se dal nome non si ricava nessun titolo («CD1.avi»), quello
    della cartella («Gran Torino\\CD1.avi» → Gran Torino, parte 1)."""
    parsed = parse_filename(path.stem)
    parent = path.parent
    disc = re.fullmatch(r"(?:cd|dvd|disc|disk)\s*([1-9])", parent.name.strip(), re.IGNORECASE)
    if disc:
        # «Film (2005)\CD1\twhmem1-hvid.avi»: il titolo sta nella cartella sopra
        folder = parse_filename(parent.parent.name)
        coded = " " not in parsed.title.strip() and bool(re.search(r"\d", parsed.title))
        if folder.title.strip() and (coded or not parsed.title.strip()):
            parsed.title = folder.title
            parsed.year = parsed.year or folder.year
        if parsed.part is None:
            parsed.part = int(disc.group(1))
        return parsed
    if parsed.title.strip():
        return parsed
    folder = parse_filename(parent.name)
    if folder.title.strip() and parent.name.strip().lower() not in GENERIC_FOLDERS:
        parsed.title = folder.title
        parsed.year = parsed.year or folder.year
    return parsed


EXTRA_RE = re.compile(r"^(?:bonus|extras?|featurettes?|making[\s._-]*of|dietro[\s._-]+le[\s._-]+quinte|"
                      r"contenuti[\s._-]+speciali|behind[\s._-]+the[\s._-]+scenes)[\s._-]*\d*$", re.IGNORECASE)


def is_extra(stem: str) -> bool:
    """«bonus 1.avi», «Extras.mkv», «Making of.avi»: contenuti speciali, non film."""
    return bool(EXTRA_RE.match(stem.strip()))


def title_fallbacks(title: str, year: int | None = None, folder: str | None = None) -> list[str]:
    """Altri modi di leggere un titolo che TMDb non trova, dal più probabile:
    senza il numero d'ordine, senza la prima parola («mm The Shining», «Horror Saw IV»),
    le due metà intorno a « - » e senza le doppie («Lillo e Stitch» → «Lilo e Stitch»)."""
    out: list[str] = []

    def add(text: str) -> None:
        text = re.sub(r"\s+", " ", text).strip(" -,.")
        if len(text) >= 3 and text.lower() != title.lower() and text.lower() not in (o.lower() for o in out):
            out.append(text)

    base = re.sub(r"^\d{1,3}\s+(?=[^\d\s])", "", title.replace("–", "-").replace("—", "-"))
    add(base)
    low = base.lower()
    for old, new in ALIASES.items():
        if low.startswith(old):
            add(new + base[len(old):])
    # il nome della cartella ripetuto davanti: «Aldo Giovanni e Giacomo Così è la vita»
    if folder:
        fwords = [w for w in re.split(r"[\s\-]+", folder.lower()) if w]
        bwords = base.split()
        if len(bwords) > len(fwords) and [w.lower() for w in bwords[:len(fwords)]] == fwords:
            add(" ".join(bwords[len(fwords):]))
    # errori di battitura con le doppie: «Lillo e Stitch 2» → «Lilo e Stitch 2»
    add(re.sub(r"[A-Za-zà-ù]{4,}", lambda w: re.sub(r"([a-zà-ù])\1", r"\1", w.group(0), flags=re.IGNORECASE), base))
    # numero in fondo: «American Pie 1», «Gr4v1ty 72»
    add(re.sub(r"\s+\d{1,3}$", "", base))
    # parole attaccate: «Ristorante CineseBruno Bozzetto» → «Ristorante Cinese Bruno Bozzetto»
    split = re.sub(r"(?<=[a-zà-ù]{3})(?=[A-Z][a-zà-ù]{2})", " ", base)
    if split != base:
        add(split)
        base_words = split.split()
    else:
        base_words = base.split()
    # prima della virgola: «… Bozzetto, Bernard Blier»
    if "," in base:
        add(base.split(",", 1)[0])
    # quello che segue un numero in mezzo: «Special TV 02 La storia di Trunks»
    middle = re.search(r"\s\d{1,2}\s+(?=\D)", base)
    if middle and middle.start() > 0 and len(base[middle.end():].split()) >= 2:
        add(base[middle.end():])
    if "@" in base:  # «thecollector@THE SHINING»: il nome di chi l'ha caricato, poi il titolo
        add(base.rsplit("@", 1)[1])
    if " - " in base:
        left, right = base.split(" - ", 1)
        add(left)
        add(right)
    elif re.search(r"\w-\w", base) and base.count("-") == 1:
        # «Eyes wide shut-Kubrick», «Sergio Leone-Per qualche dollaro in più»
        halves = base.split("-", 1)
        # prima la metà più lunga: il titolo di solito è quella («Per qualche dollaro in più»)
        for half in sorted(halves, key=lambda h: -len(h.split())):
            if len(half.split()) >= 2:
                add(half)
    # con un anno (che evita gli sbagli): l'inizio o la fine del titolo, quando il resto
    # sono nomi di attori o del regista («Gallo cedrone Carlo Verdone», «Sopauvissuto The
    # martian», «Bud Spencer & Terence Hill Porgi l'altra guancia», «Tarantola town»)
    words_all = [w.strip(",") for w in base_words if w not in ("-", "–", "&")]
    if year and len(words_all) >= 2:
        n = len(words_all)
        for k in (4, 3, 2):
            if n > k:
                add(" ".join(words_all[-k:]))
                add(" ".join(words_all[:k]))
        if n >= 2 and len(words_all[0]) >= 6:
            add(words_all[0])
    # il trattino come spazio: «Grano Rosso Sangue-genesis» → «Grano Rosso Sangue genesis»
    if "-" in base:
        add(re.sub(r"\s*-\s*", " ", base))
    # due parole che sono una sola: «Page Master» → «Pagemaster»
    two = base.split()
    if len(two) == 2 and all(len(w) >= 3 for w in two):
        add(two[0] + two[1].lower())
    words = base.split()
    first = words[0].lower() if words else ""
    # la prima parola si toglie solo se ha l'aria di un'aggiunta: corta («mm»), con cifre
    # o un genere («Horror Saw IV»); «Vendetta del mostro…» resta com'è
    droppable = len(first) <= 3 or any(ch.isdigit() for ch in first) or first in GENERIC_FOLDERS \
        or first in JUNK_WORDS
    if droppable and (len(words) >= 3 or (len(words) == 2 and len(words[1]) >= 4)):
        add(" ".join(words[1:]))
    add(re.sub(r"[A-Za-zà-ù]{4,}", lambda w: re.sub(r"([a-zà-ù])\1", r"\1", w.group(0), flags=re.IGNORECASE), base))
    return out


_HINT_WORDS = {"movies", "movie", "film", "films", "collection", "collezione", "trilogia", "trilogy", "saga",
               "completa", "complete", "serie", "cartoni", "the", "i", "gli", "le", "il", "la", "lo", "e", "di"}


def loose_fallbacks(title: str) -> list[str]:
    """L'inizio di un titolo lungo, anche senza anno («Melissa P 100 colpi di spazzola» →
    «Melissa P»). Si accettano solo risultati quasi identici (vedi lookup_movie)."""
    words = [w for w in title.split() if w not in ("-", "–", "&")]
    # solo quando un numero separa il titolo dal resto: «Melissa P | 100 colpi di spazzola»
    # (non «Vendetta del mostro | della palude», che è un altro film)
    for i, w in enumerate(words):
        if i >= 2 and w.isdigit() and len(words) - i >= 2:
            return [" ".join(words[:i])]
    return []


def folder_hint(path) -> str | None:
    """Il nome della cartella che contiene il file, se dice qualcosa sul film («dragonball
    movies» → «dragonball», «Poltergeist (trilogia)» → «poltergeist»); None per le
    cartelle generiche (generi, «Film», «Da verificare»…)."""
    try:
        name = path.parent.name
    except AttributeError:
        return None
    clean = _normalize_separators(re.sub(r"[(\[{].*?[)\]}]", " ", name)).lower()
    if not clean or clean.strip() in GENERIC_FOLDERS:
        return None
    words = [w for w in re.split(r"[\s\-]+", clean) if w and w not in _HINT_WORDS and not re.fullmatch(r"[\d\-]+", w)]
    hint = "".join(words)
    return hint if len(hint) >= 4 else None


def _is_junk_phrase(text: str) -> bool:
    words = re.split(r"[\s\-]+", _normalize_separators(text).lower())
    words = [w for w in words if w]
    return bool(words) and any(w in JUNK_WORDS or RESOLUTION_RE.fullmatch(w) for w in words)


INVALID_CHARS = re.compile(r'[<>"/\\|?*\x00-\x1f]')
RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def safe_filename(name: str) -> str:
    """Rende un nome valido su Windows."""
    name = name.replace(":", " -").replace("’", "'")
    name = INVALID_CHARS.sub("", name)
    name = re.sub(r"\s+", " ", name).strip().rstrip(". ")
    if name.upper() in RESERVED_NAMES:
        name = f"_{name}"
    return name or "Senza titolo"


# ------------------------------------------------------------------ Serie TV
# Episodi: "S01E02", "s1e2", "S01E01E02", "S01.E02", "1x03", "Stagione 2 Episodio 4",
# "Season 2 Episode 4". "1920x1080" no: prima della x al massimo due cifre.
EPISODE_RE = re.compile(
    r"(?<![a-z0-9])s(\d{1,2})[\s._-]?e(\d{1,3})(?!\d)"
    r"|(?<![a-z0-9])(\d{1,2})x(\d{2,3})(?![0-9])"
    r"|\b(?:stagione|season|serie)[\s._-]*(\d{1,2})[\s._,-]*(?:episodio|episode|ep)[\s._-]*(\d{1,3})\b",
    re.IGNORECASE,
)
# Cartelle di stagione: "Season 1", "Stagione 01", "S02"
SEASON_FOLDER_RE = re.compile(r"^(?:season|stagione|serie|s)[\s._-]*\d{1,2}$", re.IGNORECASE)
# Cartelle che contengono serie: tutto quello che c'è dentro resta intatto
SERIES_FOLDERS = {"serie tv", "serietv", "serie", "tv shows", "tv series", "series", "telefilm", "tv"}


def episode_numbers(stem: str) -> tuple[int, int] | None:
    """(stagione, episodio) se il nome è quello di un episodio, altrimenti None."""
    m = EPISODE_RE.search(stem)
    if not m:
        return None
    nums = [g for g in m.groups() if g is not None]
    return int(nums[0]), int(nums[1])


def is_tv_episode(path, root=None) -> bool:
    """Il file è un episodio di una serie TV? Dal nome, dalla cartella di stagione o
    da una cartella «Serie TV» fra quelle che lo contengono (sotto la radice)."""
    if episode_numbers(path.stem):
        return True
    if SEASON_FOLDER_RE.match(path.parent.name.strip()):
        return True
    parents = path.parents
    for folder in parents:
        if root is not None and folder == root:
            break
        if folder.name.strip().lower() in SERIES_FOLDERS:
            return True
    return False


# ------------------------------------------------------------- cortometraggi
SHORTS_SERIES = "Looney Tunes e Merrie Melodies"
SHORT_LABELS = {"lt": "Looney Tunes", "mm": "Merrie Melodies"}
SHORT_RE = re.compile(r"^(LT|MM)[\s._-]+(\d{1,2})[\s._-]+(\d{1,2})[\s._-]+((?:19|20)\d\d)[\s._-]+(.+)$", re.IGNORECASE)


@dataclass
class ShortInfo:
    label: str          # «Looney Tunes» / «Merrie Melodies»
    year: int
    month: int
    day: int
    title: str          # il titolo italiano
    original: str       # l'inizio del titolo inglese, se c'è


def parse_short(stem: str) -> ShortInfo | None:
    """I corti Looney Tunes / Merrie Melodies: «LT_02_11_1946_La_minaccia_del_topo_Mouse»,
    «LT_02-04-1955_Orme.nella.sabbia_Sandy.claws_@CartoonAnimeITA»."""
    m = SHORT_RE.match(stem.strip())
    if not m:
        return None
    day, month, year = int(m.group(2)), int(m.group(3)), int(m.group(4))
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return None
    rest = re.sub(r"[\s._-]*@\w+$", "", m.group(5))
    rest = re.sub(r"[_.]reencoded(?:[_.]by[_.][^_]+)?", "", rest, flags=re.IGNORECASE).strip("_. ")
    original = ""
    if "." in rest:
        # titolo italiano e inglese separati da «_», parole separate da «.»
        segments = [s for s in rest.split("_") if s]
        italian = segments[0].replace(".", " ")
        original = segments[1].replace(".", " ") if len(segments) > 1 else ""
    else:
        words = [w for w in rest.split("_") if w]
        # in fondo l'inizio del titolo inglese, con la maiuscola («…_del_topo_Mouse»)
        if len(words) > 1 and words[-1][:1].isupper():
            original = words.pop()
        italian = " ".join(words)
    italian = re.sub(r"\s+", " ", italian).strip()
    if not italian:
        return None
    italian = italian[:1].upper() + italian[1:]
    return ShortInfo(SHORT_LABELS[m.group(1).lower()], year, month, day, italian, original)


def season_name(season: int) -> str:
    """«Stagione 2», «Speciali»; per le raccolte divise per anno solo l'anno («1946»)."""
    if season == 0:
        return "Speciali"
    return str(season) if season >= 1900 else f"Stagione {season}"


@dataclass
class EpisodeInfo:
    series: str              # nome della serie ripulito ("" se non si ricava)
    year: int | None         # anno della serie, se scritto nel nome
    season: int | None       # None: episodio di una serie, ma numeri non ricavabili
    episodes: list[int]      # di solito uno; due o più per gli episodi doppi (S01E01E02)

    @property
    def code(self) -> str:
        """"S01E02", "S01E01-E02"."""
        if self.season is None or not self.episodes:
            return ""
        if self.season >= 1900:  # raccolte divise per anno (i corti): «1946 · 03»
            return f"{self.season} · {self.episodes[0]:02d}"
        code = f"S{self.season:02d}E{self.episodes[0]:02d}"
        if len(self.episodes) > 1:
            code += f"-E{self.episodes[-1]:02d}"
        return code


_MORE_EPISODES_RE = re.compile(r"^(?:[\s._-]*(?:e|ep|-)[\s._]?(\d{1,3}))+", re.IGNORECASE)
_EPISODE_IN_NAME_RE = re.compile(r"(?:^|[\s._-])(?:e|ep|episodio|episode|puntata)[\s._-]*(\d{1,3})(?!\d)", re.IGNORECASE)
_LEADING_NUMBER_RE = re.compile(r"^\s*(\d{1,3})(?!\d)")
_SEASON_NUMBER_RE = re.compile(r"(\d{1,2})\s*$")


# Cartelle "contenitore": non sono mai il nome di una serie
GENERIC_FOLDERS = SERIES_FOLDERS | {
    "film", "films", "movies", "download", "downloads", "scaricati", "nuovi", "da verificare", "altro",
    "azione", "avventura", "animazione", "commedia", "crime", "documentario", "dramma", "famiglia", "fantasy",
    "fantascienza", "guerra", "horror", "musica", "mistero", "romance", "storia", "thriller", "western",
    "sportivo", "televisione film", "azione e avventura", "fantascienza e fantasy", "guerra e politica",
    "bambini", "reality", "soap", "talk show", "notiziari", "cartoni", "cartoni animati", "anime",
}


def _series_from_folders(path, root) -> tuple[str, int | None]:
    """Nome della serie dalle cartelle: quella sopra «Stagione N», altrimenti la prima
    sotto una cartella «Serie TV» o di genere."""
    folder = path.parent
    if SEASON_FOLDER_RE.match(folder.name.strip()):
        folder = folder.parent
    if (root is not None and folder == root) or folder.name.strip().lower() in GENERIC_FOLDERS:
        return "", None
    parsed = _parse(folder.name, None)
    return parsed.title, parsed.year


def parse_episode(path, root=None) -> EpisodeInfo | None:
    """Serie, stagione ed episodi di un file; None se non è un episodio."""
    if not is_tv_episode(path, root):
        return None
    stem = path.stem
    m = EPISODE_RE.search(stem)
    if m:
        nums = [int(g) for g in m.groups() if g is not None]
        season, episodes = nums[0], [nums[1]]
        more = _MORE_EPISODES_RE.match(stem[m.end():])
        if more:  # "S01E01E02", "S01E01-E02", "S01E01-02"
            extra = [int(x) for x in re.findall(r"(\d{1,3})", more.group(0))]
            episodes += [n for n in extra if n > episodes[-1]]
        before = stem[: m.start()]
        parsed = _parse(before, None) if before.strip(" ._-[(") else None
        series, year = (parsed.title, parsed.year) if parsed and parsed.title else ("", None)
        if not series:
            # codice all'inizio: "4x01.Mucca.E.Pollo.@CartoonAnimeITA" -> la serie è dopo
            after = stem[m.end() + (more.end() if more else 0):]
            after = re.split(r"\s+-\s+", _normalize_separators(after).strip(" -_"), maxsplit=1)[0]
            parsed_after = _parse(after, None) if after.strip(" ._-") else None
            if parsed_after and parsed_after.title:
                series, year = parsed_after.title, parsed_after.year
        folder_series, folder_year = _series_from_folders(path, root)
        if not series:
            series, year = folder_series, folder_year
        elif year is None and folder_year and folder_series.lower() == series.lower():
            year = folder_year  # "Lost (2004)\Stagione 02\Lost - S02E05.mkv"
        return EpisodeInfo(series, year, season, episodes)

    # Senza codice nel nome: stagione dalla cartella, episodio dal nome ("05 - Titolo", "Ep 5")
    series, year = _series_from_folders(path, root)
    season = None
    season_match = _SEASON_NUMBER_RE.search(path.parent.name) if SEASON_FOLDER_RE.match(path.parent.name.strip()) else None
    if season_match:
        season = int(season_match.group(1))
    ep = _EPISODE_IN_NAME_RE.search(stem) or _LEADING_NUMBER_RE.match(stem)
    if season is None or not ep:
        return EpisodeInfo(series, year, None, [])
    return EpisodeInfo(series, year, season, [int(ep.group(1))])

