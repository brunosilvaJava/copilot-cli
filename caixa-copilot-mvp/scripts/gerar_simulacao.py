"""Gera os dados fictícios da simulação e o relatório de resultados (simulacao/RESULTADOS.md)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from caixa_mvp.simulacao import BASE_DIR, build_all, render  # noqa: E402

build_all(BASE_DIR)
out = ROOT / "simulacao" / "RESULTADOS.md"
out.write_text(render(BASE_DIR), encoding="utf-8")
print(out)
