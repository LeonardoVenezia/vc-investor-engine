"""La lista de pendientes y la reanudación, sin red: se saltea lo ya hecho y respeta el orden."""
import csv
import json
from pathlib import Path

from vc_engine.ai_scrape import candidates_from_csv


def _csv(path: Path, rows):
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["firm_id", "firm_name", "url"])
        w.writerows(rows)


def test_skips_done_and_keeps_order(tmp_path):
    p = tmp_path / "pending.csv"
    _csv(p, [(1, "a", "https://a.example/team"), (2, "b", "https://b.example/"),
             (3, "c", "https://c.example/about")])
    assert candidates_from_csv(p, {"2"}, 10) == [(1, "https://a.example/team"),
                                                 (3, "https://c.example/about")]


def test_respects_limit_and_blank_rows(tmp_path):
    p = tmp_path / "pending.csv"
    _csv(p, [(1, "a", "https://a.example/"), ("", "", ""), (2, "b", "https://b.example/"),
             (3, "c", "https://c.example/")])
    assert candidates_from_csv(p, set(), 2) == [(1, "https://a.example/"),
                                                (2, "https://b.example/")]


def test_matches_the_jsonl_firm_id_type(tmp_path):
    """El JSONL guarda firm_id como número; la lista como texto. No debe reintentar una firma."""
    p = tmp_path / "pending.csv"
    _csv(p, [(7, "g", "https://g.example/")])
    out = tmp_path / "out.jsonl"
    out.write_text(json.dumps({"firm_id": 7, "status": "done"}) + "\n")
    done = {str(json.loads(line)["firm_id"]) for line in out.read_text().splitlines()}
    assert candidates_from_csv(p, done, 10) == []


def test_json_lines_skips_broken_rows(tmp_path):
    from vc_engine.ai_scrape import _json_lines
    p = tmp_path / "out.jsonl"
    p.write_text('{"firm_id": 1}\nno es json\n{"firm_id": 2}\n')
    assert [r["firm_id"] for r in _json_lines(p)] == [1, 2]
