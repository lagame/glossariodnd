"""Export the public glossary from an editorial TSV without modifying its source."""

import argparse
import csv
from html import escape
from itertools import groupby
from pathlib import Path, PureWindowsPath
import re
from urllib.parse import urlsplit


TERM_FIELDS = (
    "id", "categoria", "ingles", "portugues_atual", "portugues_proposto",
    "validacao", "aprovacao",
)
PUBLIC_FIELDS = (*TERM_FIELDS, "referencia_bibliografica", "estado_referencia")
SOURCE_FIELDS = (*TERM_FIELDS, "fonte", "pagina_impressa", "verificacao_fonte")
REVIEW_STATES = {"conferido", "divergente", "sem fonte localizada"}
APPROVAL_STATES = {"aprovado anteriormente pelo usuário", "aprovado pelo usuário", "pendente"}
PAGE = re.compile(r"\d{1,4}(?:\s*[-–]\s*\d{1,4})?(?:\s*,\s*\d{1,4}(?:\s*[-–]\s*\d{1,4})?)*")
PRIVATE_TEXT = re.compile(
    r"(?i)(?:[a-z]:[\\/]|\\\\|(?:https?|file)://|"
    r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|"
    r"\b(?:github_pat_|gh[pousr]_)[a-z0-9_]{15,}|"
    r"\bAKIA[A-Z0-9]{16}|BEGIN [A-Z ]*PRIVATE KEY|[\x00-\x1f])"
)

# Bibliographic labels are explicitly named. Filenames and links only serve as lookup keys.
TITLE_ALIASES = {
    "Player’s Handbook (Premium Edition)": (
        "Player's Handbook (Premium Edition)",
        "Player_s Handbook (Premium Edition)",
        "Player’s Handbook Premium Edition — D&D 3.5, inglês",
        "Player's Handbook Premium Edition — D&D 3.5",
        "Player’s Handbook Premium Edition — inglês",
    ),
    "Dungeon Master’s Guide (Premium Edition)": (
        "Dungeon Master's Guide (Premium Edition)",
        "Dungeon Master_s Guide (Premium Edition)",
    ),
    "Monster Manual I (Premium Edition)": (
        "Monster Manual I (Premium Edition)",
        "Monster Manual I Premium Edition — D&D 3.5, inglês",
        "Monster Manual I Premium Edition — inglês",
    ),
    "Spell Compendium (Premium Edition)": ("Spell Compendium Premium Edition — inglês",),
    "Livro do Jogador (revisão PT-BR v1.1.1)": (
        "D&D 3.5 - Livro do Jogador - Última versão Lagame - v1.1.1",
    ),
    "Tabela de Traduções (Aventureiros dos Reinos)": ("Tabela de Traduções – Aventureiros dos Reinos",),
    "Forgotten Realms Campaign Setting": ("Forgotten_Realms_Campaign_Setting",),
    "Champions of Valor": ("Forgotten Realms - Champions of Valor - D&D 3.5",),
    "Champions of Valor (PT-BR)": ("Forgotten Realms - Champions of Valor - D&D 3.5 (PTBR)",),
    "Magic of Faerûn": ("DnD-Forgotten Realms - Magic of Faerun - OCR",),
    "Races of Faerûn": ("Races of Faerun [OEF]",),
    "Dragons of Faerûn": ("Dragons of Faerun",),
    "Lost Empires of Faerûn": ("Lost Empires of Faerun",),
    "Player’s Guide to Faerûn": ("Player's Guide to Faerun",),
    "Errata de Spell Compendium": ("SpellComp_Errata",),
    "Rules Compendium": ("Rules Compendium 3.5",),
    "The Forgotten Realms Timeline": ("THE FORGOTTEN REALMS TIMELINE",),
    "Monster Manual II": ("[D&D_3.5]_Monster Manual II",),
    "Complete Warrior": ("Complete Warrior para exemplo de uso",),
    "D&D System Reference Document (v1.1)": ("SRD-OGL_V1.1",),
    "Sage Advice Compendium": ("SA-Compendium",),
    "Wizards of the Coast — Perguntas de regras de D&D 3ª, 3.5 e 4ª edições": (
        "360000962623-Dungeons-Dragons-3rd-3-5-and-4th-Edition-Rules-Questions",
    ),
}
DIRECT_TITLES = (
    "Livro do Mestre (Premium, PT-BR)",
    "Expanded Psionics Handbook", "Complete Psionic", "Serpent Kingdoms",
    "Faiths & Pantheons", "Drow of the Underdark", "Frostburn",
    "City of the Spider Queen", "Champions of Ruin", "Underdark",
    "Magic Item Compendium (Premium Edition)", "Mysteries of the Moonsea",
    "Unapproachable East", "Dragonlance Campaign Setting", "Unearthed Arcana",
    "Sword & Fist", "Complete Divine", "Expedition to the Demonweb Pits",
    "Monster Manual IV", "Planar Handbook", "Song & Silence", "Monster Manual V",
    "Tome of Magic", "Sandstorm", "Dragon Magazine #232",
)


def source_key(value):
    value = value.strip()
    if "://" in value:
        url = urlsplit(value)
        if url.scheme != "https" or url.hostname not in {"media.wizards.com", "dnd-support.wizards.com"}:
            return ""
        value = url.path
    name = PureWindowsPath(value).name.casefold().removesuffix(".pdf").replace("’", "'")
    return re.sub(r"^(?:dnd|d&d) 3(?:\.5)?e? - ", "", name)


TITLES = {source_key(title): title for title in DIRECT_TITLES}
for canonical_title, aliases in TITLE_ALIASES.items():
    TITLES[source_key(canonical_title)] = canonical_title
    for alias in aliases:
        TITLES[source_key(alias)] = canonical_title


def public_reference(row):
    sources = [value for value in row["fonte"].split(";") if value.strip()]
    titles = [TITLES.get(source_key(value)) for value in sources]
    known_titles = "; ".join(dict.fromkeys(title for title in titles if title))
    if not sources:
        return "", "Sem fonte registrada"
    if not all(titles) or row["verificacao_fonte"].strip() != "verificado":
        return known_titles, "Em revisão"

    page_text = row["pagina_impressa"].strip()
    if page_text.casefold().startswith("não aplicável"):
        return known_titles, "Sem página impressa"
    pages = [part.strip() for part in page_text.split(";")]
    if not all(PAGE.fullmatch(part) for part in pages):
        return known_titles, "Página em revisão"

    if len(titles) == 1:
        pages = [", ".join(pages)]
    elif len(titles) != len(pages):
        return known_titles, "Páginas em revisão"
    citations = [format_citation(title, page) for title, page in zip(titles, pages, strict=True)]
    return "; ".join(dict.fromkeys(citations)), "Com página impressa"


def format_citation(title, page):
    page = re.sub(r"\s*[-–]\s*", "–", page)
    prefix = "p." if page.isdecimal() else "pp."
    return f"{title}, {prefix} {page}"


def read_terms(source):
    terms = []
    ids = set()
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        headings = reader.fieldnames or ()
        if len(set(headings)) != len(headings) or not set(SOURCE_FIELDS) <= set(headings):
            raise ValueError("O TSV de origem não tem as colunas esperadas.")
        for row in reader:
            if None in row or any(row[field] is None for field in SOURCE_FIELDS):
                raise ValueError("Há uma linha incompleta no TSV de origem.")
            term = {field: row[field].strip() for field in TERM_FIELDS}
            entry_id = term["id"]
            if not re.fullmatch(r"[A-Z]\d+", entry_id) or entry_id in ids:
                raise ValueError(f"ID inválido ou repetido na linha {reader.line_num}.")
            if term["validacao"] not in REVIEW_STATES or term["aprovacao"] not in APPROVAL_STATES:
                raise ValueError(f"Estado editorial desconhecido no verbete {entry_id}.")
            if not term["categoria"] or not term["portugues_atual"]:
                raise ValueError(f"Categoria ou termo PT-BR ausente em {entry_id}.")
            reference, status = public_reference(row)
            term.update(referencia_bibliografica=reference, estado_referencia=status)
            if any(PRIVATE_TEXT.search(value) or value.startswith(("=", "+", "-", "@")) for value in term.values()):
                raise ValueError(f"Valor impróprio para exportação no verbete {entry_id}.")
            ids.add(entry_id)
            terms.append(term)
    if not terms:
        raise ValueError("O TSV de origem está vazio.")
    return terms


def markdown_cell(value):
    value = escape(value, quote=False)
    return re.sub(r"([\\|*_`\[\]])", r"\\\1", value) or "—"


def render_markdown(terms):
    approved = sum(term["aprovacao"] != "pendente" for term in terms)
    lines = [
        "# Glossário D&D — revisão pública",
        "",
        f"{len(terms)} verbetes com ID. Aprovação editorial em {approved} registros. "
        f"Os demais {len(terms) - approved} estão pendentes.",
        "",
        "PT-BR vigente indica o termo registrado na base de revisão. "
        "O estado de aprovação indica quais termos já foram aprovados. "
        "Uma proposta continua em revisão enquanto sua aprovação estiver pendente.",
        "",
        "O traço indica campo sem valor disponível.",
        "",
    ]
    headings = (
        "ID", "EN", "PT-BR vigente", "Proposta PT-BR", "Validação", "Aprovação",
        "Referência", "Estado da referência",
    )
    for category, group in groupby(terms, key=lambda term: term["categoria"]):
        lines.extend((
            f"## {markdown_cell(category)}",
            "",
            "| " + " | ".join(headings) + " |",
            "| " + " | ".join("---" for _ in headings) + " |",
        ))
        for term in group:
            values = (term[field] for field in PUBLIC_FIELDS if field != "categoria")
            lines.append("| " + " | ".join(map(markdown_cell, values)) + " |")
        lines.append("")
    return "\n".join(lines)


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=root / "privado" / "controle.tsv")
    parser.add_argument("--output", type=Path, default=root, help="Diretório dos dois arquivos públicos")
    args = parser.parse_args()

    paths = (args.output / "termos.tsv", args.output / "glossario-revisao.md")
    if args.input.resolve() in {path.resolve() for path in paths}:
        parser.error("A origem não pode coincidir com um arquivo de saída.")
    terms = read_terms(args.input)
    markdown = render_markdown(terms)
    args.output.mkdir(parents=True, exist_ok=True)
    with paths[0].open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=PUBLIC_FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(terms)
    paths[1].write_text(markdown, encoding="utf-8", newline="\n")
    print(f"{len(terms)} verbetes exportados.")


if __name__ == "__main__":
    main()
