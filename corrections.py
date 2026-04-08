"""
corrections.py — Rule-based OCR error correction for early modern European books.

Supports: Latin, French, German, Italian.
Ported from latin-reader-ocr/scripts/extract_text.py.
"""

import re
import unicodedata
import statistics

from wordlist import get_latin_words


# ─── Character-level replacements (Latin abbreviation marks, ligatures) ───────

CHAR_REPLACEMENTS_LATIN = [
    # Abbreviation marks (precomposed Unicode)
    ("ã", "am"), ("Ã", "Am"),
    ("ẽ", "em"), ("Ẽ", "Em"),
    ("ĩ", "in"), ("Ĩ", "In"),
    ("õ", "on"), ("Õ", "On"),
    ("ũ", "um"), ("Ũ", "Um"),
    # Diaeresis used as ij ligature
    ("ÿ", "ii"), ("Ÿ", "Ii"),
    # Superscript/special q-forms
    ("ꝙ", "que"), ("ꝗ", "que"),
    # p abbreviations
    ("ꝑ", "per"), ("ꝓ", "pro"), ("ꝕ", "pre"),
    # b with stroke = -bus
    ("ƀ", "bus"),
    # Tironian et
    ("⁊", "et"),
    # Long-s (Unicode form)
    ("ſ", "s"),
    # Standard ligatures
    ("\ufb00", "ff"), ("\ufb01", "fi"), ("\ufb02", "fl"),
    ("\ufb03", "ffi"), ("\ufb04", "ffl"),
    # Round r
    ("ꝛ", "r"),
    # Double acute → um abbreviation
    ("ű", "um"), ("Ű", "Um"),
    # Vowel digraphs: æ→ae, œ→oe for Latin
    ("æ", "ae"), ("Æ", "Ae"),
    ("œ", "oe"), ("Œ", "Oe"),
    # e-ogonek (OCR artifact for ae)
    ("ę", "ae"), ("Ę", "Ae"),
    # Grave accents on Latin monosyllables (early modern typographic convention)
    ("à", "a"), ("è", "e"), ("ì", "i"), ("ò", "o"), ("ù", "u"),
    # Miscellaneous OCR artefacts
    ("\u2019", "'"), ("\u2018", "'"),
    ("\u201c", '"'), ("\u201d", '"'),
    ("\u2014", "—"), ("\u2013", "-"),
    ("\u00ad", ""),   # soft hyphen
    ("\u00a0", " "),  # non-breaking space
]

# For French, German, Italian: keep æ/œ as-is (or handle separately),
# same base set minus the ae/oe substitution for non-Latin
CHAR_REPLACEMENTS_BASE = [
    ("ꝙ", "que"), ("ꝗ", "que"),
    ("ꝑ", "per"), ("ꝓ", "pro"), ("ꝕ", "pre"),
    ("ƀ", "bus"),
    ("⁊", "et"),
    ("ſ", "s"),
    ("\ufb00", "ff"), ("\ufb01", "fi"), ("\ufb02", "fl"),
    ("\ufb03", "ffi"), ("\ufb04", "ffl"),
    ("ꝛ", "r"),
    ("\u2019", "'"), ("\u2018", "'"),
    ("\u201c", '"'), ("\u201d", '"'),
    ("\u2014", "—"), ("\u2013", "-"),
    ("\u00ad", ""),
    ("\u00a0", " "),
]

# French/Italian also expand abbreviation marks
CHAR_REPLACEMENTS_ROMANCE = CHAR_REPLACEMENTS_BASE + [
    ("ã", "an"), ("Ã", "An"),
    ("ẽ", "en"), ("Ẽ", "En"),
    ("ĩ", "in"), ("Ĩ", "In"),
    ("õ", "on"), ("Õ", "On"),
    ("ũ", "un"), ("Ũ", "Un"),
]

CHAR_REPLACEMENTS_GERMAN = CHAR_REPLACEMENTS_BASE + [
    # In German, tilde abbreviations are less standard; pass through
]


def expand_combining_tildes_latin(text: str) -> str:
    """Handle vowel + U+0303 (combining tilde) → nasal expansion for Latin."""
    TILDE_EXPAND = {
        "a": "am", "e": "em", "i": "in", "o": "on", "u": "um",
        "A": "Am", "E": "Em", "I": "In", "O": "On", "U": "Um",
    }
    COMBINING_TILDE  = "\u0303"
    COMBINING_MACRON = "\u0304"

    nfd = unicodedata.normalize("NFD", text)
    result = []
    i = 0
    while i < len(nfd):
        c = nfd[i]
        if i + 1 < len(nfd):
            nxt = nfd[i + 1]
            if nxt == COMBINING_TILDE:
                expansion = TILDE_EXPAND.get(c, c + "m")
                result.append(expansion)
                i += 2
                continue
            elif nxt == COMBINING_MACRON:
                MACRON_EXPAND = {
                    "a": "am", "e": "em", "i": "im", "o": "om", "u": "um",
                    "A": "Am", "E": "Em", "I": "Im", "O": "Om", "U": "Um",
                }
                expansion = MACRON_EXPAND.get(c, c)
                result.append(expansion)
                i += 2
                continue
        result.append(c)
        i += 1
    return unicodedata.normalize("NFC", "".join(result))


def apply_char_replacements(text: str, language: str) -> str:
    """Apply character-level replacements for the given language."""
    if language == "latin":
        text = expand_combining_tildes_latin(text)
        replacements = CHAR_REPLACEMENTS_LATIN
    elif language in ("french", "italian"):
        replacements = CHAR_REPLACEMENTS_ROMANCE
    elif language == "german":
        replacements = CHAR_REPLACEMENTS_GERMAN
    else:
        replacements = CHAR_REPLACEMENTS_BASE

    for bad, good in replacements:
        text = text.replace(bad, good)
    return text


# ─── Long-s correction ────────────────────────────────────────────────────────

# Exact-word substitutions for Latin (lowercase; caller preserves caps)
LONG_S_EXACT_LATIN = {
    "funt": "sunt", "eft": "est", "fint": "sint", "fit": "sit",
    "fub": "sub", "fuper": "super", "fine": "sine", "feu": "seu",
    "fed": "sed", "fi": "si", "fic": "sic", "ficut": "sicut",
    "fatis": "satis", "fatís": "satis",
    "fepe": "saepe", "fæpe": "saepe",
    "fcribit": "scribit", "fcripfit": "scripsit", "fcribunt": "scribunt",
    "fcriptum": "scriptum", "fcriptis": "scriptis",
    "fequitur": "sequitur", "fequuntur": "sequuntur",
    "fentit": "sentit", "fentiunt": "sentiunt", "fenfit": "sensit",
    "fubiicitur": "subiicitur", "fupponitur": "supponitur",
    "fupponit": "supponit", "fubiicit": "subiicit",
    "fimilis": "similis", "fimile": "simile", "fimilia": "similia",
    "fimiliter": "similiter",
    "feparatur": "separatur", "feparantur": "separantur",
    "folvit": "solvit", "folvuntur": "solvuntur",
    "folvere": "solvere",
    "fol": "sol", "fole": "sole", "folis": "solis", "folem": "solem",
    "fale": "sale", "falis": "salis", "falem": "salem", "falfa": "salsa",
    "falfo": "salso", "falfum": "salsum",
    "faxum": "saxum", "faxo": "saxo", "faxa": "saxa", "faxi": "saxi",
    "fpiritum": "spiritum", "fpiritus": "spiritus", "fpiritu": "spiritu",
    "fpirituum": "spirituum",
    "fuccum": "succum", "fuccus": "succus", "fucci": "succi",
    "fuccis": "succis",
    "fubterraneis": "subterraneis", "fubterranea": "subterranea",
    "fubterraneum": "subterraneum", "fubterraneam": "subterraneam",
    "folida": "solida", "folidum": "solidum", "folidi": "solidi",
    "ficca": "sicca", "ficcum": "siccum", "ficci": "sicci",
    "ficcitatem": "siccitatem", "ficcitas": "siccitas",
    "fapor": "sapor", "faporis": "saporis", "faporem": "saporem",
    "fapore": "sapore",
    "ftagnans": "stagnans", "ftagnum": "stagnum",
    "fpecies": "species", "fpeciem": "speciem",
    "ftillat": "stillat", "ftillans": "stillans",
    "fterilis": "sterilis",
    "fpiffa": "spissa", "fpiffam": "spissam", "fpiffo": "spisso",
    "fcorias": "scorias", "fcoria": "scoria", "fcoriae": "scoriae",
    "fulphur": "sulphur", "fulphuris": "sulphuris", "fulphure": "sulphure",
    "fulphurea": "sulphurea", "fulphureus": "sulphureus",
    "faepe": "saepe", "femel": "semel", "femper": "semper",
    "fimul": "simul", "ftatim": "statim",
    "fupra": "supra", "fubter": "subter",
    "infunt": "insunt", "infit": "insit",
    "lapidefcant": "lapidescant", "lapidefcat": "lapidescat",
    "calefcant": "calescant", "calefcat": "calescat",
    "putrefcant": "putrescant", "putrefcat": "putrescat",
    "fimplices": "simplices", "fimplicem": "simplicem",
    "fenfum": "sensum", "fenfus": "sensus",
    "fubftantia": "substantia", "fubftantiam": "substantiam",
    "fitum": "situm", "fitus": "situs", "fita": "sita",
    "faepius": "saepius", "faeculo": "saeculo",
    "fecandum": "secundum", "fecundum": "secundum",
    "fenfibus": "sensibus", "ferpit": "serpit",
    "fupereft": "superest", "fuperfunt": "supersunt",
    # Medial long-s (f between vowel and consonant, or consonant clusters)
    "peftilentes": "pestilentes", "peftilenti": "pestilenti",
    "peftilentis": "pestilentis", "peftilentiae": "pestilentiae",
    "difperfa": "dispersa", "difperfam": "dispersam",
    "difperfi": "dispersi", "difperfas": "dispersas",
    "difputat": "disputat", "difputant": "disputant",
    "confiderare": "considerare", "confiderat": "considerat",
    "confiderant": "considerant", "confiderans": "considerans",
    "obferuant": "observant", "obferuatio": "observatio",
    "obferuauit": "observavit", "obferuantur": "observantur",
    "confequitur": "consequitur", "confequuntur": "consequuntur",
    "defcribit": "describit", "defcribunt": "describunt",
    "defcriptum": "descriptum", "defcriptio": "descriptio",
    "infcribit": "inscribit", "infcriptum": "inscriptum",
    "expofuit": "exposuit", "propofuit": "proposuit",
    "compofuit": "composuit", "compofita": "composita",
    "compofitum": "compositum",
    "difponit": "disponit", "difponitur": "disponitur",
    "profeffio": "professio", "profeffor": "professor",
    "confeffio": "confessio",
    "expreffum": "expressum", "impreffum": "impressum",
    "collegerunt": "collegerunt",  # already correct — keep
    "diftinguit": "distinguit", "diftinguitur": "distinguitur",
    "inftitutum": "institutum", "inftituto": "instituto",
    "inftituta": "instituta", "inftitutis": "institutis",
    "confideratio": "consideratio", "confiderationem": "considerationem",
    # Missing long-s words
    "noftra": "nostra", "noftro": "nostro", "noftrum": "nostrum",
    "ufus": "usus", "ufui": "usui", "ufu": "usu",
    "cenferi": "censeri", "cenfeatur": "censeatur",
    "illuftrant": "illustrant", "illuftrare": "illustrare", "illuftrat": "illustrat",
    "excerpfit": "excerpsit",
    "poftulauit": "postulavit", "poftulat": "postulat",
    "copiofius": "copiosus", "copiofam": "copiosam",
    "hegefias": "hegesias",
}

# ff → ss table (ſs OCR artifact) for Latin
FF_TO_SS_LATIN = {
    "poffit": "possit", "poffunt": "possunt", "poffet": "posset",
    "poffem": "possem", "poffes": "posses", "poffint": "possint",
    "poffimus": "possimus",
    "craffitudo": "crassitudo", "craffitudinem": "crassitudinem",
    "craffa": "crassa", "craffum": "crassum", "craffus": "crassus",
    "miffum": "missum", "miffa": "missa", "miffi": "missi",
    "admiffum": "admissum", "deffunt": "desunt",
    "effent": "essent", "effet": "esset",
    "paffim": "passim", "paffus": "passus",
    "neceffarium": "necessarium", "neceffaria": "necessaria",
    "neceffario": "necessario", "neceffarius": "necessarius",
    "fufficit": "sufficit", "fufficiunt": "sufficiunt",
    "feciffe": "fecisse", "differui": "disserui",
}

# Known real Latin f-words (not long-s)
REAL_F_WORDS_LATIN = {
    "facit", "faciunt", "facere", "factum", "factus", "factis",
    "facio", "faciam", "faciemus", "faciet", "facient",
    "faciebat", "faciebant", "fecit", "fecerunt", "fecisse",
    "fiat", "fiant", "fiebat", "fiebant", "fiet", "fient",
    "fuit", "fuerunt", "fuere", "fuerat", "fuerant",
    "fuerit", "fuerint", "fuisse", "fuissem", "fuisset",
    "fuissent", "fuero", "fueris", "fuimus", "fuistis", "fuisti",
    "fons", "fontem", "fontes", "fontium", "fontis", "fonte",
    "fundit", "fundunt", "fundere", "fundat", "fundant",
    "fert", "ferunt", "ferre", "fertur", "feruntur",
    "fodit", "fodiunt", "fodere", "fodina", "fodinae",
    "fossa", "fossam", "fossae", "fossarum", "fossas",
    "flumen", "fluminis", "fluvius", "fluvii",
    "fluunt", "fluit", "fluere",
    "folia", "folium", "forma", "formam", "formae",
    "fortis", "forte", "fructus", "fructum",
    "frigidus", "frigidum", "frigida",
    "frangit", "franguntur", "fractum",
    "ferrum", "ferri", "ferro", "ferrea",
    "faber", "fabri",
    "fumus", "fumi", "fumo",
    "fraus", "fraudis", "frons", "frontis",
    "fissura", "fissurae",
}

# Long-s for French (word-medial/initial before consonant)
LONG_S_EXACT_FRENCH = {
    "fe": "se", "fi": "si", "fa": "sa",
    "fon": "son", "fes": "ses", "foit": "soit",
    "fens": "sens", "felon": "selon", "fans": "sans",
    "fous": "sous", "fur": "sur", "fon": "son",
    "femble": "semble", "fervir": "servir",
    "feroit": "seroit", "fujet": "sujet",
}

# Long-s for German
LONG_S_EXACT_GERMAN = {
    "ift": "ist", "fein": "sein", "fich": "sich",
    "fo": "so", "fehr": "sehr", "foll": "soll",
    "fchon": "schon", "fehr": "sehr",
}

# Long-s for Italian
LONG_S_EXACT_ITALIAN = {
    "fe": "se", "fi": "si", "fa": "sa",
    "fono": "sono", "fuo": "suo", "fua": "sua",
    "fenza": "senza", "fopra": "sopra",
    "fuoi": "suoi", "fotto": "sotto",
}


def correct_long_s(word: str, language: str) -> str:
    """Correct long-s OCR errors in a single word token."""
    if not word:
        return word

    lc = word.lower()

    def _restore_caps(original: str, corrected: str) -> str:
        if original[0].isupper() and corrected:
            return corrected[0].upper() + corrected[1:]
        return corrected

    if language == "latin":
        if lc in FF_TO_SS_LATIN:
            return _restore_caps(word, FF_TO_SS_LATIN[lc])
        if lc in LONG_S_EXACT_LATIN:
            return _restore_caps(word, LONG_S_EXACT_LATIN[lc])
        if lc in REAL_F_WORDS_LATIN:
            return word
        # Heuristic: word starts with 'f' + consonant (not fl/fr/fn)
        if len(lc) >= 3 and lc[0] == 'f':
            second = lc[1]
            if second not in 'aeiouæœlrfn':
                candidate = 's' + word[1:]
                if re.search(r'[aeiouæœ]', candidate, re.I):
                    words = get_latin_words()
                    if not words or candidate.lower() in words:
                        return candidate
        # Word-final 'f' → 's' (long-s never word-final in Latin)
        if lc.endswith('f') and len(lc) > 2 and lc[-2] not in 'aeiouæœ':
            candidate = word[:-1] + 's'
            words = get_latin_words()
            if not words or candidate.lower() in words:
                return candidate

    elif language == "french":
        if lc in LONG_S_EXACT_FRENCH:
            return _restore_caps(word, LONG_S_EXACT_FRENCH[lc])
        # Positional heuristic: word-initial f + consonant
        if len(lc) >= 3 and lc[0] == 'f' and lc[1] not in 'aeioulrn':
            candidate = 's' + word[1:]
            if re.search(r'[aeiou]', candidate, re.I):
                return candidate

    elif language == "german":
        if lc in LONG_S_EXACT_GERMAN:
            return _restore_caps(word, LONG_S_EXACT_GERMAN[lc])
        # fs → ss (ß sometimes OCR'd as fs)
        if 'fs' in lc:
            word = word.replace('fs', 'ss').replace('Fs', 'Ss')
        # Word-initial f + consonant heuristic
        if len(lc) >= 3 and lc[0] == 'f' and lc[1] not in 'aeioulr':
            candidate = 's' + word[1:]
            return candidate

    elif language == "italian":
        if lc in LONG_S_EXACT_ITALIAN:
            return _restore_caps(word, LONG_S_EXACT_ITALIAN[lc])
        if len(lc) >= 3 and lc[0] == 'f' and lc[1] not in 'aeioulr':
            candidate = 's' + word[1:]
            if re.search(r'[aeiou]', candidate, re.I):
                return candidate

    return word


# ─── Running header / catchword detection ─────────────────────────────────────

STRIP_LINE_PATTERNS = [
    r"^(?:AD\s+AVGVSTVM|GEORGII\s+AGRICOLAE|DE\s+(?:ORTU|RE\s+METALLICA)|LIBER\s+[IVX]+)\b.*$",
    r"^\d{1,3}\s*$",
    r"^[A-ZΑ-Ω]\s+\d+\s*$",
    r"^[A-Z\s,\.&\d]{20,}$",
]
STRIP_LINE_RE = [re.compile(p, re.IGNORECASE) for p in STRIP_LINE_PATTERNS]
MIXED_HEADER_RE = re.compile(r"^\d{1,3}\s+[A-Z][A-Z\s,\.&]{5,}$")


def is_strip_line(line: str) -> bool:
    """Return True if this line should be discarded (header, page number, catchword)."""
    s = line.strip()
    if not s:
        return False
    if MIXED_HEADER_RE.match(s):
        return True
    for rx in STRIP_LINE_RE:
        if rx.match(s):
            return True
    return False


def strip_running_headers(lines: list) -> list:
    """Strip running headers and catchwords from a page's lines."""
    if not lines:
        return lines

    # Only strip a CONSECUTIVE run of header/blank lines from the top.
    # Stop as soon as we hit a non-empty content line.
    start = 0
    for line in lines:
        if not line.strip():
            start += 1        # skip leading blank lines
            continue
        if is_strip_line(line):
            start += 1        # skip this header line
        else:
            break             # first real content line — stop

    # Strip catchword: last non-empty line if it's a short strip-worthy line
    end = len(lines)
    for i in range(len(lines) - 1, max(len(lines) - 3, -1), -1):
        if lines[i].strip():
            if len(lines[i].strip().split()) <= 2 and is_strip_line(lines[i]):
                end = i
            break

    result = lines[start:end]
    # Strip any remaining inline header lines (e.g. mid-page running heads)
    return ["" if is_strip_line(ln) else ln for ln in result]


# ─── Hyphenation rejoining ────────────────────────────────────────────────────

def rejoin_hyphenated(lines: list) -> list:
    """Rejoin lines broken by end-of-line hyphens or equals signs."""
    lines = list(lines)
    result = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.rstrip()
        if (stripped.endswith(("-", "="))
                and i + 1 < len(lines)
                and lines[i + 1].strip()):
            core = stripped[:-1]
            lines[i + 1] = core + lines[i + 1].lstrip()
            i += 1
        else:
            result.append(line)
            i += 1
    return result


# ─── Unhyphenated line-split detection ───────────────────────────────────────

def rejoin_unhyphenated(lines: list, language: str) -> list:
    """Detect and rejoin words split across lines without a hyphen.

    Conservative strategy: only joins when the last token of line N alone is
    NOT a valid Latin word AND the concatenation with the first token of line
    N+1 IS a valid Latin word. This prevents false positives like joining
    "in" + "ter" when "in" is already valid Latin.

    Only active when the Latin word list is available (non-empty frozenset).
    """
    if language != "latin":
        return lines

    words = get_latin_words()
    if not words:
        return lines

    lines = list(lines)
    result = []
    i = 0
    while i < len(lines):
        line = lines[i]
        # Only attempt join if this line has content and a next line exists
        if i + 1 < len(lines) and line.strip() and lines[i + 1].strip():
            tokens = line.rstrip().split()
            next_tokens = lines[i + 1].lstrip().split()
            if tokens and next_tokens:
                last = tokens[-1]
                first = next_tokens[0]
                # Strip leading/trailing punctuation for lookup
                last_word = last.strip('.,;:!?()\'"')
                first_word = first.strip('.,;:!?()\'"')
                if last_word and first_word:
                    joined = last_word + first_word
                    if (last_word.lower() not in words
                            and joined.lower() in words):
                        # Replace last token of current line with joined form,
                        # preserving capitalisation of the last token
                        if last_word[0].isupper():
                            joined_display = joined[0].upper() + joined[1:]
                        else:
                            joined_display = joined
                        tokens[-1] = joined_display
                        # Remove first token from next line
                        next_tokens = next_tokens[1:]
                        lines[i] = ' '.join(tokens)
                        lines[i + 1] = ' '.join(next_tokens)
        result.append(lines[i])
        i += 1
    return result


# ─── u/v and i/j normalization ────────────────────────────────────────────────

def normalize_uv_ij(word: str, language: str) -> str:
    """Apply u/v and i/j normalization for early modern texts."""
    if not word or len(word) < 2:
        return word

    lc = word.lower()

    if language == "latin":
        # u → v word-initially before a vowel (early modern convention):
        # "uenissent" → "venissent", "uero" → "vero", "uigilent" → "vigilent"
        if lc[0] == 'u' and len(lc) > 1 and lc[1] in 'aeiou':
            candidate = ('V' if word[0].isupper() else 'v') + word[1:]
            words = get_latin_words()
            if not words or candidate.lower() in words:
                word = candidate
        # Medial u → v when followed by a vowel (e.g. moueantur → moveantur)
        words = get_latin_words()
        if words:
            lc = word.lower()
            for i in range(1, len(lc) - 1):
                if lc[i] == 'u' and lc[i + 1] in 'aeiou':
                    candidate = word[:i] + 'v' + word[i + 1:]
                    if candidate.lower() in words:
                        word = candidate
                        lc = word.lower()
        # j → i (j was not used in classical Latin)
        word = word.replace('j', 'i').replace('J', 'I')

    elif language == "french":
        # u word-initial before consonant → v? Not generally; leave.
        # v word-initial before vowel → u in early French
        if lc[0] == 'v' and len(lc) > 1 and lc[1] in 'aeiou':
            word = ('U' if word[0].isupper() else 'u') + word[1:]
        # word-initial i before vowel may be j — leave for now

    elif language == "german":
        # Less common; leave
        pass

    elif language == "italian":
        # Similar to French
        if lc[0] == 'v' and len(lc) > 1 and lc[1] in 'aeiou':
            word = ('U' if word[0].isupper() else 'u') + word[1:]

    return word


# ─── German-specific corrections ─────────────────────────────────────────────

def correct_german(word: str) -> str:
    """Apply German-specific OCR corrections."""
    # ß sometimes OCR'd as 'fs' or 'ff' — handled in long_s
    # Round r already handled in char replacements
    # Umlaut normalization: oe→ö etc. would be lossy; skip auto-correction
    return word


# ─── Word-level cleaning ──────────────────────────────────────────────────────

def normalize_allcaps_vu(word: str, language: str) -> str:
    """Convert non-initial V→U in all-caps Latin words (e.g. NVNCVPATORIA → NUNCUPATORIA)."""
    if language != "latin":
        return word
    alpha = [c for c in word if c.isalpha()]
    if len(alpha) <= 1 or not all(c.isupper() for c in alpha):
        return word
    # Replace V→U at positions 1+ (keep initial letter)
    candidate = word[0] + word[1:].replace('V', 'U')
    words = get_latin_words()
    if not words or candidate.lower() in words:
        return candidate
    return word


def split_fused_word(word: str, words: frozenset) -> str:
    """Split a fused token into two valid words if possible (e.g. hocargumenti → hoc argumenti)."""
    if not words:
        return word
    lc = word.lower()
    if lc in words:
        return word
    for split_pos in range(2, len(lc) - 1):
        left, right = lc[:split_pos], lc[split_pos:]
        if left in words and right in words:
            return word[:split_pos] + ' ' + word[split_pos:]
    return word


def capitalize_sentences(text: str) -> str:
    """Capitalize the first letter after a sentence-ending period."""
    return re.sub(r'([.!?])\s+([a-z])',
                  lambda m: m.group(1) + ' ' + m.group(2).upper(),
                  text)


WORD_SUBSTITUTIONS_LATIN = {
    "atcp": "atque", "atcpue": "atque", "atp": "atque", "atq": "atque",
    "atop": "atque", "atop;": "atque",  # common OCR variant of atq́
    "q̃": "que", "qs": "quis", "qd": "quod",
}


def insert_missing_spaces(text: str) -> str:
    """Insert spaces after punctuation followed directly by letters."""
    text = re.sub(r'([.!?])([A-Za-zæœÆŒ\u00C0-\u024F])', r'\1 \2', text)
    text = re.sub(r'([,;:])([A-Za-zæœÆŒ\u00C0-\u024F])', r'\1 \2', text)
    # Space before & after ampersand (handles &word, word&, and word&word)
    text = re.sub(r'&([A-Za-z\u00C0-\u024F])', r'& \1', text)
    text = re.sub(r'([A-Za-z\u00C0-\u024F])&', r'\1 &', text)
    # Space before mid-word uppercase (e.g. "scriptaHip" → "scripta Hip")
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
    return text


def clean_word_token(word: str, language: str) -> str:
    """Apply all per-word corrections for the given language."""
    lc = word.lower()

    if language == "latin" and lc in WORD_SUBSTITUTIONS_LATIN:
        corrected = WORD_SUBSTITUTIONS_LATIN[lc]
        if word[0].isupper() and corrected:
            corrected = corrected[0].upper() + corrected[1:]
        return corrected

    if language == "latin":
        word = normalize_allcaps_vu(word, language)

    word = correct_long_s(word, language)
    word = normalize_uv_ij(word, language)

    if language == "german":
        word = correct_german(word)

    if language == "latin":
        word = split_fused_word(word, get_latin_words())

    return word


def clean_line(line: str, language: str) -> str:
    """Apply per-word corrections and normalise whitespace for one line."""
    tokens = re.split(r'(\W+)', line)
    out = []
    for tok in tokens:
        if re.match(r'[A-Za-zæœÆŒ\u00C0-\u024F]+', tok):
            out.append(clean_word_token(tok, language))
        else:
            out.append(tok)
    result = ''.join(out)
    result = insert_missing_spaces(result)
    result = re.sub(r'[ \t]+', ' ', result).strip()
    return result


# ─── Full page correction pipeline ───────────────────────────────────────────

def correct_page(raw_text: str, language: str) -> str:
    """
    Apply the full correction pipeline to a single page's text.

    Args:
        raw_text: Raw extracted/OCR'd text for the page
        language: 'latin', 'french', 'german', or 'italian'

    Returns:
        Corrected text string
    """
    # Split into lines
    lines = raw_text.split('\n')

    # 1. Character-level replacements
    lines = [apply_char_replacements(ln, language) for ln in lines]

    # 2. Strip running headers and catchwords
    lines = strip_running_headers(lines)

    # 3. Rejoin hyphenated line-breaks
    lines = rejoin_hyphenated(lines)

    # 3b. Rejoin unhyphenated line-splits (Latin only, word-list validated)
    lines = rejoin_unhyphenated(lines, language)

    # 4. Per-word corrections
    lines = [clean_line(ln, language) if ln.strip() else ln for ln in lines]

    text = '\n'.join(lines)

    # 5. Sentence-initial capitalization (Latin only)
    if language == "latin":
        text = capitalize_sentences(text)

    return text
