from .solver import Line, total
from .spec import Spec


def markdown(spec: Spec, lines: list[Line]) -> str:
    out = [f"# {spec.summary}", "", f"Boards: {spec.quantity}"
           + (f" · Budget: ${spec.budget_usd:.2f}" if spec.budget_usd is not None else ""), "",
           "| Role | Part | Supplier | Qty | Unit | Total |", "|---|---|---|---|---|---|"]
    for l in lines:
        p = l.part
        out.append(f"| {l.role} | {p.mpn if p else '—'} ({p.sku if p else ''}) | {p.supplier if p else '—'} | "
                   f"{l.qty} | ${l.unit:.4f} | ${l.total:.2f} |")
    out += ["", f"**Total: ${total(lines):.2f}**", "", "## Risks and flags"]
    flags = [f"- **{l.role}**: {f}" for l in lines for f in l.flags]
    out += flags or ["- none"]
    out += ["", "## Alternates"] + [f"- {l.role}: " + ", ".join(f"{a.mpn} ({a.supplier})" for a in l.alternates)
                                  for l in lines if l.alternates]
    return "\n".join(out) + "\n"
