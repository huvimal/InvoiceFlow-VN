"""Use invoice arithmetic to point at the number most likely misread.

A suggestion is offered only when changing exactly one printed value makes every check pass.
It is never applied automatically: an invoice can be printed with a genuine mistake.
"""
from invoice import issues


def _checks(inv):
    """(left side, right side) pairs that should be equal, skipping incomplete ones."""
    pairs = [(("line", i), line.quantity * line.unit_price, line.amount) for i, line in enumerate(inv.lines)
             if None not in (line.quantity, line.unit_price, line.amount)]
    if inv.lines and inv.subtotal is not None and all(line.amount is not None for line in inv.lines):
        pairs.append((("subtotal",), sum(line.amount for line in inv.lines), inv.subtotal))
    if None not in (inv.subtotal, inv.tax, inv.total):
        pairs.append((("total",), inv.subtotal + inv.tax, inv.total))
    return pairs


def _complete(inv):
    return (inv.lines and None not in (inv.subtotal, inv.tax, inv.total)
            and all(None not in (x.quantity, x.unit_price, x.amount) for x in inv.lines))


def _candidates(inv):
    total_lines = sum(x.amount for x in inv.lines)
    yield "subtotal", None, total_lines
    yield "subtotal", None, inv.total - inv.tax
    yield "tax", None, inv.total - inv.subtotal
    yield "total", None, inv.subtotal + inv.tax
    for i, line in enumerate(inv.lines):
        yield "amount", i, line.quantity * line.unit_price
        yield "amount", i, inv.subtotal - (total_lines - line.amount)
        if line.unit_price and line.amount % line.unit_price == 0:
            yield "quantity", i, line.amount // line.unit_price
        if line.quantity and line.amount % line.quantity == 0:
            yield "unit_price", i, line.amount // line.quantity


def _one_character_apart(a, b):
    a, b = str(a), str(b)
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b, strict=True)) == 1


def suggest(inv):
    """Return [{field, line, current, suggested}]; more than one item means the evidence is ambiguous."""
    if not _complete(inv) or all(left == right for _, left, right in _checks(inv)):
        return []
    found = {}
    for field, i, value in _candidates(inv):
        holder = inv if i is None else inv.lines[i]
        current = getattr(holder, field)
        if value is None or value < (1 if field == "quantity" else 0) or value == current:
            continue
        trial = inv.model_copy(deep=True)
        setattr(trial if i is None else trial.lines[i], field, value)
        if all(left == right for _, left, right in _checks(trial)):
            found[field, i] = {"field": field, "line": i, "current": current, "suggested": value}
    # OCR usually swaps one character, so a one-character fix outranks a rewritten number.
    close = [x for x in found.values() if _one_character_apart(x["current"], x["suggested"])]
    return close or list(found.values())


def needs_review(inv):
    return bool(issues(inv))
