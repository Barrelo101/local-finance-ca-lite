#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sats Skillz - Local Finance Canada / Quebec  LITE (free).   100 % offline, Python 3 standard library only.

Usage:
  python3 analyze_lite.py samples/exemple_desjardins_fictif.csv --lang fr
  python3 analyze_lite.py my_export.csv --lang en --out summary.md

One CSV file at a time (Desjardins, RBC, TD, BMO, Scotiabank, CIBC or generic; FR/EN headers; ; or , delimiters;
UTF-8 / Latin-1; decimal commas). Prints a Markdown summary: monthly income / spending / net and top categories.
It never prints individual transactions. It opens no network connection. Pro adds more (see README).
"""
import argparse
import csv
import io
import os
import re
import sys
import unicodedata
import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

VERSION = "1.0.0"


# ----------------------------------------------------------------------------- text helpers


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(c))


def norm_text(s):
    """Upper-case, accent-free, punctuation -> single spaces (used for keyword matching)."""
    s = strip_accents(s).upper()
    s = re.sub(r"[^A-Z0-9&+]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_header(s):
    return re.sub(r"[^a-z0-9]", "", strip_accents(s).lower())


def read_bytes_text(raw):
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def read_text(path):
    with open(path, "rb") as fh:
        return read_bytes_text(fh.read())


def fmt_money(c, lang="fr", sign=False):
    neg = c < 0
    whole, frac = divmod(abs(int(c)), 100)
    g = f"{whole:,}".replace(",", "\u00a0")
    if lang == "fr":
        s = f"{g},{frac:02d}\u00a0$"
    else:
        s = "$" + f"{whole:,}.{frac:02d}"
    if neg:
        s = "-" + s
    elif sign and c > 0:
        s = "+" + s
    return s


def fmt_pct(x, lang="fr"):
    s = f"{x:.1f}"
    return (s.replace(".", ",") if lang == "fr" else s) + ("\u00a0%" if lang == "fr" else "%")


# ----------------------------------------------------------------------------- amounts and dates


def parse_amount(s):
    """'1 234,56 $' / '(45.10)' / '-12.5' / '45,10-' / '$1,234.56' -> integer cents. None if not an amount."""
    if s is None:
        return None
    t = str(s).strip()
    if not t:
        return None
    neg = False
    if t.startswith("(") and t.endswith(")"):
        neg = True
    if re.search(r"\b(DR|DB)\b", t.upper()):
        neg = True
    t = t.replace("\u2212", "-")
    t = re.sub(r"[^\d,.\-+]", "", t)
    if not re.search(r"\d", t):
        return None
    if t.endswith("-"):
        neg = True
        t = t[:-1]
    if t.startswith("-"):
        neg = True
    t = t.lstrip("+-")
    if "-" in t or "+" in t:
        return None
    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    elif "," in t:
        if re.fullmatch(r"\d{1,3}(,\d{3})+", t):
            t = t.replace(",", "")
        elif t.count(",") == 1:
            t = t.replace(",", ".")
        else:
            return None
    elif t.count(".") > 1:
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
            t = t.replace(".", "")
        else:
            return None
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    c = int((d * 100).to_integral_value(rounding=ROUND_HALF_UP))
    return -c if neg else c


MONTHS = [("janv", 1), ("jan", 1), ("fevr", 2), ("fev", 2), ("feb", 2), ("mars", 3), ("mar", 3), ("avr", 4), ("apr", 4),
          ("mai", 5), ("may", 5), ("juin", 6), ("jun", 6), ("juil", 7), ("jul", 7), ("aout", 8), ("aug", 8), ("sept", 9),
          ("sep", 9), ("oct", 10), ("nov", 11), ("dec", 12)]


def month_from_name(name):
    n = strip_accents(name).lower().strip(".")
    for prefix, num in MONTHS:
        if n.startswith(prefix):
            return num
    return None


def _mk(y, m, d):
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def parse_date(s, order="DMY"):
    """Returns datetime.date or None. order = DMY or MDY, used only for ambiguous 'nn/nn/yyyy' dates."""
    if s is None:
        return None
    s = str(s).strip().strip('"')
    if not s:
        return None
    m = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        return _mk(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.match(r"^(\d{4})(\d{2})(\d{2})(?:\d{6}(?:\.\d+)?)?(?!\d)", s)
    if m and s[:8].isdigit():
        return _mk(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})\b", s)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        return _mk(y, b, a) if order == "DMY" else _mk(y, a, b)
    m = re.match(r"^(\d{1,2})(?:er)?\s+([A-Za-z\u00c0-\u00ff]{3,10})\.?,?\s+(\d{4})", s)
    if m and month_from_name(m.group(2)):
        return _mk(int(m.group(3)), month_from_name(m.group(2)), int(m.group(1)))
    m = re.match(r"^([A-Za-z\u00c0-\u00ff]{3,10})\.?\s+(\d{1,2}),?\s+(\d{4})", s)
    if m and month_from_name(m.group(1)):
        return _mk(int(m.group(3)), month_from_name(m.group(1)), int(m.group(2)))
    return None


def infer_order(values, default="DMY"):
    a_big = b_big = False
    for v in values:
        m = re.match(r"^\s*(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})", str(v))
        if m:
            a_big = a_big or int(m.group(1)) > 12
            b_big = b_big or int(m.group(2)) > 12
    if a_big and not b_big:
        return "DMY"
    if b_big and not a_big:
        return "MDY"
    return default


# ----------------------------------------------------------------------------- data classes


@dataclass
class Account:
    key: str
    label: str
    bank: str
    type: str = "chequing"  # chequing | savings | credit
    number: str = ""
    last4: str = ""
    currency: str = "CAD"


@dataclass
class Tx:
    date: dt.date
    desc: str
    cents: int
    acct: str
    source: str
    fmt: str
    balance: object = None
    category: str = "other"
    cat0: str = "other"
    brand: object = None
    pair: object = None
    ref: str = ""


@dataclass
class SourceResult:
    path: str
    name: str
    fmt: str
    bank: str = ""
    txs: list = field(default_factory=list)
    accounts: dict = field(default_factory=dict)
    skipped: int = 0
    warnings: list = field(default_factory=list)
    statements: list = field(default_factory=list)


def make_account(bank, number, atype, name_hint, currency="CAD"):
    digits = re.sub(r"\D", "", number or "")
    last4 = digits[-4:] if len(digits) >= 4 else ""
    ident = last4 or re.sub(r"[^a-z0-9]+", "-", strip_accents(name_hint).lower()).strip("-")
    key = f"{bank}|{ident}"
    label = f"{bank} \u2026{last4}" if last4 else f"{bank} ({name_hint})"
    return Account(key=key, label=label, bank=bank, type=atype, number=number or "", last4=last4, currency=currency)


def guess_acct_type(*hints):
    t = norm_text(" ".join(h for h in hints if h))
    if re.search(r"\b(VISA|MASTERCARD|MC|CARTE|CARD|CREDIT|AMEX|CREDITLINE|MARGE)\b", t):
        return "credit"
    if re.search(r"\b(EPARGNE|SAVINGS|SAVING|CELI|REER|TFSA|RRSP|MONEYMRKT|MONEY MARKET)\b", t):
        return "savings"
    return "chequing"


# ----------------------------------------------------------------------------- banks


BANK_FILE_HINTS = [
    (r"desjardins|caisse", "Desjardins"), (r"\brbc\b|royal", "RBC"), (r"(^|[^a-z])td([^a-z]|$)", "TD"),
    (r"bmo|banque.?de.?montreal", "BMO"), (r"scotia", "Scotiabank"), (r"cibc", "CIBC"),
    (r"bncd?|nbc|banque.?nationale|national.?bank", "Banque Nationale"),
]
BANK_TEXT_HINTS = [
    (r"DESJARDINS", "Desjardins"), (r"ROYAL BANK|BANQUE ROYALE|\bRBC\b", "RBC"),
    (r"TORONTO.?DOMINION|\bTD\b", "TD"), (r"BANK OF MONTREAL|BANQUE DE MONTREAL|\bBMO\b", "BMO"),
    (r"SCOTIABANK|BANQUE SCOTIA|SCOTIA", "Scotiabank"), (r"\bCIBC\b", "CIBC"),
    (r"BANQUE NATIONALE|NATIONAL BANK|\bBNC\b|\bNBC\b", "Banque Nationale"),
]


def bank_from_filename(name):
    n = strip_accents(os.path.splitext(name)[0]).lower()
    for rx, b in BANK_FILE_HINTS:
        if re.search(rx, n):
            return b
    return None


def bank_from_text(text):
    t = norm_text(text)
    for rx, b in BANK_TEXT_HINTS:
        if re.search(rx, t):
            return b
    return None




# ----------------------------------------------------------------------------- categories (Lite: 9 basic categories)

CATS = {
    "income": ("Revenus", "Income"), "transfers": ("Transferts", "Transfers"), "groceries": ("\u00c9picerie", "Groceries"),
    "dining": ("Resto", "Dining"), "housing": ("Logement", "Housing"), "utilities": ("T\u00e9l\u00e9com et services", "Telecom & utilities"),
    "transport": ("Transport", "Transport"), "subscriptions": ("Abonnements", "Subscriptions"), "other": ("Autres", "Other"),
}

# (category, sign, keywords): first matching rule wins. Pro has ~15 categories, 150+ Quebec brands and custom rules.
RULES = [
    ("transfers", None, ["CELI", "REER", "TFSA", "RRSP", "VIREMENT", "TRANSFERT", "TRANSFER", "E TRANSFER", "PAIEMENT CARTE VISA",
                         "PAIEMENT VISA", "PAIEMENT MASTERCARD", "PAIEMENT MERCI", "PAYMENT THANK YOU", "CREDIT CARD PAYMENT"]),
    ("income", "+", ["PAIE", "PAYROLL", "SALAIRE", "SALARY", "DEPOT DIRECT", "DIRECT DEPOSIT", "REMBOURSEMENT IMPOT", "TAX REFUND",
                     "ALLOCATION", "ASSURANCE EMPLOI", "INTERET", "INTEREST"]),
    ("subscriptions", None, ["NETFLIX", "SPOTIFY", "DISNEY", "CRAVE", "APPLE COM BILL", "ICLOUD", "YOUTUBE PREMIUM", "AMAZON PRIME",
                             "MICROSOFT 365", "ADOBE", "DROPBOX", "OPENAI", "PATREON", "FITNESS", "GYM", "ENERGIE CARDIO", "ABONNEMENT", "SUBSCRIPTION"]),
    ("utilities", None, ["HYDRO", "VIDEOTRON", "BELL", "TELUS", "ROGERS", "FIDO", "KOODO", "COGECO", "FIZZ", "ENERGIR", "INTERNET", "TELEPHONE", "MOBILE"]),
    ("housing", None, ["LOYER", "RENT", "HYPOTHEQUE", "MORTGAGE", "CONDO", "SYNDICAT"]),
    ("dining", None, ["UBER EATS", "DOORDASH", "SKIPTHEDISHES", "TIM HORTONS", "STARBUCKS", "MCDONALD", "SUBWAY", "ST HUBERT", "RESTAURANT",
                      "RESTO", "PIZZA", "CAFE", "BISTRO", "SUSHI", "BRASSERIE"]),
    ("transport", None, ["STM", "OPUS", "RTC", "EXO", "UBER", "LYFT", "ESSO", "SHELL", "PETRO CANADA", "ULTRAMAR", "IRVING", "SAAQ", "STATIONNEMENT",
                         "PARKING", "TAXI", "AIR CANADA", "VIA RAIL"]),
    ("groceries", None, ["IGA", "METRO", "MAXI", "SUPER C", "PROVIGO", "ADONIS", "COSTCO", "SAQ", "LOBLAWS", "EPICERIE", "GROCERY", "MARCHE", "FRUITERIE", "BOUCHERIE"]),
]


def cat_label(cat, lang):
    return CATS.get(cat, (cat, cat))[0 if lang == "fr" else 1]


def _compile(rules):
    out = []
    for cat, sign, kws in rules:
        for kw in kws:
            k = norm_text(kw)
            out.append((cat, sign, re.compile(r"(?<![A-Z0-9])" + re.escape(k).replace(r"\ ", r"\s+") + r"(?![A-Z0-9])")))
    return out


_RULES = _compile(RULES)


def categorize(desc, cents):
    n = norm_text(desc)
    for cat, sign, rx in _RULES:
        if sign == "+" and cents <= 0:
            continue
        if rx.search(n):
            return cat
    return "other"



# ----------------------------------------------------------------------------- CSV ingestion

ALIASES = {
    "date": ["date", "transactiondate", "dateposted", "datedetransaction", "datedelatransaction", "datedeloperation",
             "dateoperation", "posteddate", "datecomptable", "postingdate", "datedecomptabilisation", "datedinscription"],
    "desc": ["description", "description1", "libelle", "details", "detail", "merchant", "payee", "memo", "nom",
             "descriptiondelatransaction", "beneficiaire", "transaction", "descriptiondoperation"],
    "desc2": ["description2", "subdescription", "memo2", "notes", "note"],
    "amount": ["amount", "montant", "transactionamount", "montantdelatransaction", "cad", "montantcad", "montanttransaction"],
    "usd": ["usd"],
    "debit": ["debit", "debits", "withdrawal", "withdrawals", "retrait", "retraits", "depenses", "depense", "sorties",
              "montantdebit", "chequesetdebits"],
    "credit": ["credit", "credits", "deposit", "deposits", "depot", "depots", "entrees", "montantcredit", "depotsetcredits"],
    "balance": ["balance", "solde", "runningbalance", "soldecourant", "soldeendate"],
    "account": ["accountnumber", "numerodecompte", "nodecompte", "nocompte", "compte", "folio", "cardnumber", "card",
                "numerodecarte", "nodecarte", "account", "accountno", "numerodefolio"],
    "acct_type": ["accounttype", "typedecompte"],
    "type": ["transactiontype", "typedetransaction", "typeoftransaction", "type"],
}
ROLE_OF = {}
for _role, _names in ALIASES.items():
    for _n in _names:
        ROLE_OF.setdefault(_n, _role)
FR_HINTS = {"montant", "libelle", "retrait", "retraits", "depot", "depots", "solde", "datedetransaction", "numerodecompte",
            "datedelatransaction", "datedeloperation", "nodecompte", "folio", "depenses", "sorties", "entrees"}


def role_for_header(h):
    n = norm_header(h)
    if n in ROLE_OF:
        return ROLE_OF[n]
    if n.startswith("date"):
        return "date"
    return None


def sniff_delimiter(text):
    lines = [ln for ln in text.splitlines() if ln.strip()][:40]
    best, best_score = ",", -1
    for cand in (",", ";", "\t", "|"):
        counts = []
        for ln in lines:
            try:
                counts.append(len(next(csv.reader([ln], delimiter=cand))))
            except Exception:
                counts.append(1)
        if not counts:
            continue
        modal = max(set(counts), key=counts.count)
        score = (counts.count(modal) * modal) if modal > 1 else 0
        if score > best_score:
            best, best_score = cand, score
    return best


def find_header(rows):
    for i, row in enumerate(rows[:25]):
        roles = [role_for_header(c) for c in row]
        if "date" in roles and any(r in roles for r in ("amount", "debit", "credit")) and len(row) >= 3:
            return i
    return None


def _cell(row, idx):
    if idx is None or idx >= len(row):
        return ""
    return row[idx].strip()


def parse_csv_file(path, invert_sign=False):
    name = os.path.basename(path)
    res = SourceResult(path=path, name=name, fmt="csv")
    text = read_text(path)
    delim = sniff_delimiter(text)
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delim) if any(c.strip() for c in r)]
    if not rows:
        res.warnings.append("empty file")
        return res
    hint_bank = bank_from_filename(name)
    hdr = find_header(rows)
    norms = set()
    auto_bank = None
    if hdr is not None:
        header = rows[hdr]
        cols = {}
        for i, h in enumerate(header):
            r = role_for_header(h)
            if r and r not in cols:
                cols[r] = i
        data = rows[hdr + 1:]
        norms = {norm_header(c) for c in header}
        french = bool(norms & FR_HINTS) or any(ch in "".join(header).lower() for ch in "\u00e9\u00e8\u00ea\u00e0\u00e7")
        default_order = "DMY" if french else "MDY"
        if "description1" in norms and "accounttype" in norms:
            auto_bank = "RBC"
        elif "dateposted" in norms and "transactionamount" in norms:
            auto_bank = "BMO"
        elif "subdescription" in norms or "typeoftransaction" in norms:
            auto_bank = "Scotiabank"
        elif french and ({"retrait", "depot"} & norms):
            auto_bank = "Desjardins"
        elif french and "datedetransaction" in norms and ({"debit", "credit"} & norms):
            auto_bank = "Banque Nationale"
    else:
        start = None
        for i, r in enumerate(rows[:12]):
            if len(r) >= 3 and parse_date(r[0], "MDY"):
                start = i
                break
        if start is None:
            res.warnings.append("unrecognized CSV layout (no date column found)")
            return res
        data = rows[start:]
        n = len(data[0])
        cols = {"date": 0, "desc": 1}
        if n >= 4:
            cols["debit"], cols["credit"] = 2, 3
        else:
            cols["amount"] = 2
        if n >= 5:
            cols["last"] = 4
        default_order = "MDY"
        auto_bank = "CIBC" if re.match(r"\d{4}-", data[0][0]) else "TD"
    bank = hint_bank or auto_bank or "G\u00e9n\u00e9rique"
    res.bank = bank
    order = infer_order([_cell(r, cols.get("date")) for r in data], default_order)
    accts = {}
    foreign = 0
    for r in data:
        d = parse_date(_cell(r, cols.get("date")), order)
        if d is None:
            res.skipped += 1
            continue
        amt = None
        if "amount" in cols:
            amt = parse_amount(_cell(r, cols["amount"]))
        if amt is None and ("debit" in cols or "credit" in cols):
            dv = parse_amount(_cell(r, cols.get("debit")))
            cv = parse_amount(_cell(r, cols.get("credit")))
            if dv is not None or cv is not None:
                amt = (abs(cv) if cv else 0) - (abs(dv) if dv else 0)
        if amt is None:
            if "usd" in cols and parse_amount(_cell(r, cols["usd"])) is not None:
                foreign += 1
            res.skipped += 1
            continue
        if invert_sign:
            amt = -amt
        desc = " ".join(x for x in (_cell(r, cols.get("desc")), _cell(r, cols.get("desc2"))) if x).strip()
        if not desc:
            desc = _cell(r, cols.get("type")) or "(sans description)"
        acct_raw = _cell(r, cols.get("account"))
        atype_raw = _cell(r, cols.get("acct_type"))
        balance = parse_amount(_cell(r, cols.get("balance"))) if "balance" in cols else None
        if "last" in cols:
            last = _cell(r, cols["last"])
            if "*" in last or (re.fullmatch(r"[\d ]{12,19}", last or "x")):
                acct_raw = acct_raw or last
            else:
                balance = parse_amount(last)
        ck = (acct_raw, atype_raw)
        if ck not in accts:
            stem = os.path.splitext(name)[0]
            atype = guess_acct_type(atype_raw, stem, bank if bank in ("Visa",) else "")
            accts[ck] = make_account(bank, acct_raw, atype, stem)
        acct = accts[ck]
        res.accounts[acct.key] = acct
        res.txs.append(Tx(date=d, desc=desc, cents=amt, acct=acct.key, source=name, fmt="csv", balance=balance))
    if foreign:
        res.warnings.append(f"{foreign} USD-only row(s) skipped (no FX conversion).")
    if not res.txs:
        res.warnings.append("no transaction recognised in this file")
    return res



# ----------------------------------------------------------------------------- report

L = {
    "title": ("R\u00e9sum\u00e9 financier local (Lite)", "Local finance summary (Lite)"),
    "privacy": ("G\u00e9n\u00e9r\u00e9 localement, hors ligne. Seul ce r\u00e9sum\u00e9 est fait pour \u00eatre lu par un agent IA.",
                "Generated locally, offline. Only this summary is meant to be read by an AI agent."),
    "file": ("Fichier", "File"), "bank": ("Format d\u00e9tect\u00e9", "Detected format"), "tx": ("Transactions lues", "Transactions read"),
    "skipped": ("Lignes ignor\u00e9es", "Lines ignored"), "period": ("P\u00e9riode", "Period"),
    "income": ("Revenus", "Income"), "expenses": ("D\u00e9penses", "Spending"), "net": ("Flux net", "Net cashflow"),
    "rate": ("Taux d'\u00e9pargne", "Savings rate"), "months": ("Par mois", "By month"), "month": ("Mois", "Month"),
    "cats": ("Principales cat\u00e9gories de d\u00e9penses", "Top spending categories"), "cat": ("Cat\u00e9gorie", "Category"),
    "amount": ("Montant", "Amount"), "share": ("Part", "Share"),
    "note": ("Les virements, paiements de carte et CELI/REER sont exclus des revenus et d\u00e9penses.",
             "Transfers, card payments and TFSA/RRSP lines are excluded from income and spending."),
    "pro": ("**Version Pro** : plusieurs comptes et fichiers (CSV + OFX + PDF avec r\u00e9conciliation), appariement automatique des virements, "
            "abonnements et hausses de prix, mode anonymis\u00e9, tableau de bord HTML, pont CELI/REER \u2014 payhip.com/satsskillz",
            "**Pro version**: multiple accounts and files (CSV + OFX + PDF with reconciliation), automatic transfer matching, subscriptions and "
            "price hikes, anonymized mode, HTML dashboard, TFSA/RRSP bridge \u2014 payhip.com/satsskillz"),
    "none": ("Aucune transaction exploitable.", "No usable transaction."),
}


def tr(lang, k):
    return L[k][0 if lang == "fr" else 1]


def summarize(res, lang, top=8):
    months, cats = {}, {}
    inc = 0
    for x in res.txs:
        c = categorize(x.desc, x.cents)
        if c == "transfers":
            continue
        m = months.setdefault(x.date.strftime("%Y-%m"), [0, 0])
        if c == "income" or (c == "other" and x.cents > 0):
            inc += x.cents
            m[0] += x.cents
        else:
            cats[c] = cats.get(c, 0) - x.cents
            m[1] += -x.cents
    exp = sum(cats.values())
    f = lambda c: fmt_money(c, lang)
    out = ["# " + tr(lang, "title"), "", "_" + tr(lang, "privacy") + "_", ""]
    if not res.txs:
        return "\n".join(out + [tr(lang, "none"), ""] + [("- " + w) for w in res.warnings]) + "\n"
    first, last = min(x.date for x in res.txs), max(x.date for x in res.txs)
    out.append(f"- **{tr(lang, 'file')}**: {res.name}  \u00b7  **{tr(lang, 'bank')}**: {res.bank}")
    out.append(f"- **{tr(lang, 'tx')}**: {len(res.txs)}  \u00b7  **{tr(lang, 'skipped')}**: {res.skipped}  \u00b7  **{tr(lang, 'period')}**: {first} \u2192 {last}")
    out += ["", f"| {tr(lang, 'income')} | {tr(lang, 'expenses')} | {tr(lang, 'net')} | {tr(lang, 'rate')} |", "|---|---|---|---|"]
    rate = fmt_pct((inc - exp) * 100.0 / inc, lang) if inc > 0 else "n/a"
    out.append(f"| {f(inc)} | {f(exp)} | {f(inc - exp)} | {rate} |")
    out += ["", "## " + tr(lang, "months"), "", f"| {tr(lang, 'month')} | {tr(lang, 'income')} | {tr(lang, 'expenses')} | {tr(lang, 'net')} |", "|---|---|---|---|"]
    for k in sorted(months):
        i, e = months[k]
        out.append(f"| {k} | {f(i)} | {f(e)} | {f(i - e)} |")
    out += ["", "## " + tr(lang, "cats"), "", f"| {tr(lang, 'cat')} | {tr(lang, 'amount')} | {tr(lang, 'share')} |", "|---|---|---|"]
    for c, v in sorted(cats.items(), key=lambda kv: -kv[1])[:top]:
        out.append(f"| {cat_label(c, lang)} | {f(v)} | {fmt_pct(v * 100.0 / exp if exp > 0 else 0, lang)} |")
    out += ["", "_" + tr(lang, "note") + "_", ""]
    for w in res.warnings:
        out.append("- warning: " + w)
    out += ["", "---", tr(lang, "pro")]
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sats Skillz Local Finance CA - LITE (offline, one CSV file)")
    ap.add_argument("files", nargs="+", help="ONE bank CSV file")
    ap.add_argument("--lang", choices=["fr", "en"], default="fr")
    ap.add_argument("--out", help="write the summary to this file instead of stdout")
    ap.add_argument("--top", type=int, default=8, help="number of categories to show")
    ap.add_argument("--invert-sign", action="store_true", help="use if purchases are positive in your file")
    ap.add_argument("--version", action="version", version="local-finance-ca lite " + VERSION)
    a = ap.parse_args(argv)
    if len(a.files) > 1:
        print("Lite reads ONE file at a time. Multi-file / multi-account (CSV + OFX + PDF) is in Pro: payhip.com/satsskillz\n"
              "Lite lit UN fichier \u00e0 la fois. Multi-fichiers / multi-comptes (CSV + OFX + PDF) : version Pro.", file=sys.stderr)
        return 2
    p = a.files[0]
    ext = os.path.splitext(p)[1].lower()
    if os.path.isdir(p) or ext in (".ofx", ".qfx", ".pdf"):
        print("Lite handles one .csv file. OFX/QFX, PDF and folders are in Pro: payhip.com/satsskillz\n"
              "Lite g\u00e8re un seul fichier .csv. OFX/QFX, PDF et dossiers : version Pro.", file=sys.stderr)
        return 2
    if not os.path.isfile(p):
        print("File not found / fichier introuvable: " + p, file=sys.stderr)
        return 2
    res = parse_csv_file(p, invert_sign=a.invert_sign)
    md = summarize(res, a.lang, a.top)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(md)
        print("Summary written to " + a.out, file=sys.stderr)
    else:
        sys.stdout.write(md)
    return 0 if res.txs else 1


if __name__ == "__main__":
    sys.exit(main())
