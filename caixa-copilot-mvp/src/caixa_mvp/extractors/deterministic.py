"""Parsers puros (sem rede, sem float): CSV/Excel PT-BR, OFX 1.x/2.x, JSON de gaveta."""
from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from collections import OrderedDict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..models import (CashMovement, CashMovementKind, Category, Comanda, ComandaStatus,
                      DrawerDay, LineItem, Payment, PaymentMethod, Settlement,
                      SettlementSource)


class ParseError(ValueError):
    pass


# ---------- valores e datas ----------

def parse_money_cents(raw: object) -> int:
    """'R$ 1.234,56' | '45,00' | '45.00' | '(12,00)' | '-3,5' | Decimal/int -> centavos."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        raise ParseError("valor vazio")
    if isinstance(raw, float):
        d = Decimal(str(raw))
    elif isinstance(raw, (int, Decimal)):
        d = Decimal(raw)
    else:
        s = str(raw).strip().replace("R$", "").replace(" ", "").replace("\xa0", "")
        neg = s.startswith("(") and s.endswith(")") or s.startswith("-")
        s = s.strip("()-+")
        if "," in s:  # vírgula decimal; pontos são milhar
            s = s.replace(".", "").replace(",", ".")
        elif s.count(".") > 1:  # 1.234.567 sem decimais
            s = s.replace(".", "")
        try:
            d = Decimal(s)
        except InvalidOperation as e:
            raise ParseError(f"valor inválido: {raw!r}") from e
        d = -d if neg else d
    cents = d * 100
    if cents != cents.to_integral_value():
        raise ParseError(f"mais de 2 casas decimais: {raw!r}")
    return int(cents)


_DT_FORMATS = ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S",
               "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%d/%m/%Y", "%Y-%m-%d")


def parse_datetime(raw: object) -> datetime:
    if isinstance(raw, datetime):
        return raw
    s = str(raw).strip()
    for f in _DT_FORMATS:
        try:
            return datetime.strptime(s, f)
        except ValueError:
            continue
    raise ParseError(f"data inválida: {raw!r}")


# ---------- leitura tabular ----------

def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ParseError("encoding não reconhecido")


def read_table(path: str | Path) -> list[dict[str, object]]:
    p = Path(path)
    if p.suffix.lower() in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook
        ws = load_workbook(p, read_only=True, data_only=True).active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        head = [str(h).strip().lower() for h in rows[0]]
        return [dict(zip(head, r)) for r in rows[1:] if any(c is not None for c in r)]
    text = _decode(p.read_bytes())
    sample = text[:2048]
    delim = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    return [{(k or "").strip().lower(): (v.strip() if isinstance(v, str) else v)
             for k, v in row.items()} for row in reader if any((v or "").strip() for v in row.values() if isinstance(v, str))]


def _need(row: dict, *cols: str) -> list[object]:
    missing = [c for c in cols if c not in row]
    if missing:
        raise ParseError(f"colunas ausentes: {missing}")
    return [row[c] for c in cols]


# ---------- relatório operacional ----------

def parse_system_report(path: str | Path) -> list[Comanda]:
    """Formato longo: tipo=ITEM|PAGAMENTO. Colunas:
    tipo, comanda_id, data_hora, status, item_id, profissional, categoria, valor, forma_pagamento, nsu."""
    groups: OrderedDict[str, dict] = OrderedDict()
    for n, row in enumerate(read_table(path), start=2):
        try:
            tipo, cid, dh = _need(row, "tipo", "comanda_id", "data_hora")
            g = groups.setdefault(str(cid), {"at": parse_datetime(dh), "status": ComandaStatus.PAID,
                                             "items": [], "pays": []})
            status = str(row.get("status") or "PAID").upper()
            if status in {"CANCELLED", "CANCELADA", "CANCELADO"}:
                g["status"] = ComandaStatus.CANCELLED
            if str(tipo).upper() == "ITEM":
                item_id, prof, cat, val = _need(row, "item_id", "profissional", "categoria", "valor")
                g["items"].append(LineItem(item_id=str(item_id), professional_id=str(prof),
                                           category=Category(str(cat).upper()),
                                           gross_cents=parse_money_cents(val)))
            elif str(tipo).upper() == "PAGAMENTO":
                forma, val = _need(row, "forma_pagamento", "valor")
                g["pays"].append(Payment(method=PaymentMethod(str(forma).upper()),
                                         amount_cents=parse_money_cents(val),
                                         nsu=(str(row["nsu"]) if row.get("nsu") else None)))
            else:
                raise ParseError(f"tipo desconhecido: {tipo!r}")
        except (ParseError, ValueError) as e:
            raise ParseError(f"{path}: linha {n}: {e}") from e
    return [Comanda(comanda_id=cid, opened_at=g["at"], status=g["status"],
                    items=tuple(g["items"]), payments=tuple(g["pays"]))
            for cid, g in groups.items()]


# ---------- adquirente ----------

def parse_acquirer_report(path: str | Path) -> list[Settlement]:
    """Colunas: nsu, data_hora, modalidade, valor_bruto, valor_liquido."""
    out = []
    for n, row in enumerate(read_table(path), start=2):
        try:
            nsu, dh, mod, bruto, liq = _need(row, "nsu", "data_hora", "modalidade",
                                             "valor_bruto", "valor_liquido")
            out.append(Settlement(source=SettlementSource.ACQUIRER, settlement_id=str(nsu),
                                  occurred_at=parse_datetime(dh),
                                  method=PaymentMethod(str(mod).upper()),
                                  gross_cents=parse_money_cents(bruto),
                                  net_cents=parse_money_cents(liq)))
        except (ParseError, ValueError) as e:
            raise ParseError(f"{path}: linha {n}: {e}") from e
    return out


# ---------- OFX ----------

_TAG = r"<{0}>\s*([^<\r\n]*)"


def _ofx_field(block: str, tag: str) -> str | None:
    m = re.search(_TAG.format(tag), block, re.I)
    return m.group(1).strip() if m else None


def _ofx_dt(raw: str) -> datetime:
    m = re.match(r"(\d{8})(\d{6})?", raw)
    if not m:
        raise ParseError(f"DTPOSTED inválido: {raw!r}")
    return datetime.strptime(m.group(1) + (m.group(2) or "000000"), "%Y%m%d%H%M%S")


def parse_ofx(path: str | Path) -> list[Settlement]:
    """OFX 1.x (SGML sem fechamento) e 2.x (XML). Só créditos viram liquidações; débitos
    entram com valor negativo para permitir estornos."""
    text = _decode(Path(path).read_bytes())
    blocks = re.findall(r"<STMTTRN>(.*?)(?=</STMTTRN>|<STMTTRN>|</BANKTRANLIST>|$)", text, re.I | re.S)
    if not blocks and "<OFX" not in text.upper():
        raise ParseError(f"{path}: não parece um OFX")
    out = []
    for b in blocks:
        fitid, amt, dt = _ofx_field(b, "FITID"), _ofx_field(b, "TRNAMT"), _ofx_field(b, "DTPOSTED")
        if not (fitid and amt and dt):
            raise ParseError(f"{path}: transação OFX incompleta: {b[:80]!r}")
        cents = parse_money_cents(amt)
        out.append(Settlement(source=SettlementSource.BANK, settlement_id=fitid,
                              occurred_at=_ofx_dt(dt), method=PaymentMethod.PIX,
                              gross_cents=cents, net_cents=cents,
                              raw_memo=_ofx_field(b, "MEMO")))
    return out


# ---------- gaveta ----------

def parse_drawer(path: str | Path) -> DrawerDay:
    d = json.loads(_decode(Path(path).read_bytes()))
    moves = tuple(CashMovement(kind=CashMovementKind(m["tipo"].upper()),
                               amount_cents=parse_money_cents(m["valor"]),
                               at=parse_datetime(m["hora"]) if m.get("hora") else None,
                               note=m.get("obs"))
                  for m in d.get("movimentos", []))
    return DrawerDay(troco_inicial_cents=parse_money_cents(d["troco_inicial"]),
                     movements=moves,
                     contagem_fisica_cents=parse_money_cents(d["contagem_fisica"]))


# ---------- extrato bancário em CSV ----------

def _norm(h: object) -> str:
    t = unicodedata.normalize("NFKD", str(h or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t).strip()


_COLS = {
    "data": ("data/hora", "data hora", "datahora", "data", "data lancamento", "dt"),
    "hora": ("hora",),
    "hist": ("historico", "descricao", "memo", "lancamento", "detalhe"),
    "doc": ("documento", "id", "fitid", "identificador", "n documento", "nr documento", "protocolo"),
    "valor": ("valor", "valor (r$)", "valor r$"),
    "dc": ("d/c", "dc", "tipo", "natureza", "c/d"),
}


def _pick(row: dict, key: str) -> str:
    for alias in _COLS[key]:
        if alias in row and str(row[alias] or "").strip():
            return str(row[alias]).strip()
    return ""


def _bank_rows(path: Path) -> list[dict]:
    if path.suffix.lower() in {".xlsx", ".xlsm"}:
        return [{_norm(k): v for k, v in r.items()} for r in read_table(path)]
    lines = _decode(path.read_bytes()).splitlines()
    for i, ln in enumerate(lines):  # pula linhas de abertura (agência, conta, período)
        n = _norm(ln)
        if "valor" in n and "data" in n:
            head = i
            break
    else:
        raise ParseError(f"{path}: cabeçalho com 'Data' e 'Valor' não encontrado")
    delim = ";" if lines[head].count(";") >= lines[head].count(",") else ","
    reader = csv.DictReader(io.StringIO("\n".join(lines[head:])), delimiter=delim)
    return [{_norm(k): (v or "").strip() for k, v in r.items() if k} for r in reader]


def parse_bank_csv(path: str | Path) -> list[Settlement]:
    """Extrato bancário em CSV/Excel. Créditos viram valor positivo; débitos, negativo (a conciliação os ignora).
    Sinal: coluna D/C, sufixo C/D no valor ou valor negativo. Sem hora na data => has_time=False."""
    out: list[Settlement] = []
    for n, row in enumerate(_bank_rows(Path(path)), start=1):
        raw_val = _pick(row, "valor")
        if not raw_val:  # linhas de saldo/total sem valor
            continue
        try:
            v = str(raw_val).strip()
            sign_dc = ""
            m = re.search(r"\s*([CD])\s*$", v, re.I)
            if m:
                sign_dc, v = m.group(1).upper(), v[:m.start()]
            cents = parse_money_cents(v)
            sign_dc = sign_dc or _pick(row, "dc").upper()[:1]
            if sign_dc == "D" and cents > 0:
                cents = -cents
            raw_date = _pick(row, "data")
            hora = _pick(row, "hora")
            has_time = bool(re.search(r"\d{1,2}:\d{2}", raw_date + " " + hora))
            when = parse_datetime(f"{raw_date} {hora}".strip() if hora and ":" not in raw_date else raw_date)
            hist = _pick(row, "hist")
            out.append(Settlement(
                source=SettlementSource.BANK, settlement_id=_pick(row, "doc") or f"CSV-{n}", occurred_at=when,
                method=PaymentMethod.PIX if "PIX" in hist.upper() else None,
                gross_cents=cents, net_cents=cents, raw_memo=hist or None, has_time=has_time))
        except (ParseError, ValueError) as e:
            raise ParseError(f"{path}: linha {n}: {e}") from e
    return out


def parse_bank_statement(path: str | Path) -> list[Settlement]:
    """Escolhe o parser pela extensão: OFX ou CSV/Excel."""
    return parse_ofx(path) if Path(path).suffix.lower() == ".ofx" else parse_bank_csv(path)
