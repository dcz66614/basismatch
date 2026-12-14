"""FIX-R2-02c: fragmented single-case letter stacks (license-key shape)
mask even when a short segment carries a vowel or y.

The FIX-R2-02b confirmation found that hyphenated, dotted and
underscore stacks such as QZA-KMW-JVB-NDF-GTY and
QZAK-MEJV-BNDF-GTYA survived because any segment of three or more
letters containing a vowel (or four or more containing y) bore the
whole stack. A segment now bears word shape only when it is a tech
piece, a year-shaped digit segment, or carries a letter run of
five or more wordlike letters, and the bearing segments must carry
at least a third of the stack's letters and digits. The consonant
cluster bound for wordlike runs tightens from ten to six, with an
acronym-stack exception for runs such as XMLHTTPREQUESTAPI.
Synthetic values only."""

import json
from pathlib import Path
from urllib.parse import unquote

import pytest

from basismatch.io import _letter_run_is_wordlike, _segment_bears, report_to_json, run_audit

PRESET = Path(__file__).resolve().parents[2] / "examples" / "BM-F"
HOST = "https://example.test"
MARKER = "[redacted-path]"


def _exported_url(url: str, field: str = "methodology_url") -> tuple[str, str, dict]:
    returns = (PRESET / "returns.csv").read_text(encoding="utf-8")
    contract = json.loads((PRESET / "contract.json").read_text(encoding="utf-8"))
    contract["series"]["strategy"][field] = url
    _, report, _ = run_audit(returns, json.dumps(contract))
    return report["contracts"]["strategy"][field], report_to_json(report), report


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("QZA-KMW-JVB-NDF-GTY", id="stack-5x3-vowel"),
        pytest.param("QZAK-MEJV-BNDF-GTYA", id="stack-4x4"),
        pytest.param("QZAK-MEJV-BNDF-GTYA-XKQW-PLMK", id="stack-6x4"),
        pytest.param("QZX-KMW-JVB-NDF-GTYA", id="stack-5x3-y4"),
        pytest.param("QZXK-MWJV-BNDF-GTYX", id="stack-y-only-4x4"),
        pytest.param("QZA-KMW-JVB-NDF-GTY-XKQ-PLM", id="stack-7x3-vowel"),
        pytest.param("qza-kmw-jvb-ndf-gtya-xkq", id="stack-lower-20"),
        pytest.param("QZA.KMW.JVB.NDF.GTY", id="stack-dotted-vowel"),
        pytest.param("QZAK.MEJV.BNDF.GTYA", id="stack-dotted-4x4"),
        pytest.param("QZAK.MEJV.BNDF.GTYA.XKQW.PLMK", id="stack-dotted-6x4"),
        pytest.param("qza.kmw.jvb.ndf.gtya.xkq.plm", id="stack-lower-dotted-22"),
        pytest.param("QZA_KMW_JVB_NDF_GTY", id="stack-underscore"),
        pytest.param("QZAK_MEJV_BNDF_GTYA", id="stack-underscore-4x4"),
        pytest.param("qza_kmw_jvb_ndf_gtya_xkq", id="stack-lower-underscore-20"),
        pytest.param("REPORT-QZX-KMW-JVB-NDF-GTY", id="mixed-share-below-third"),
        pytest.param("REPORT.QZX.KMW.JVB.NDF.GTY", id="mixed-share-below-third-dotted"),
        pytest.param("MEJA-KOWA-JVBA-NDFA", id="all-vowel-4seg"),
        pytest.param("QZ9-KM8-JV7-ND6-GT5", id="digit-serial-segments"),
        pytest.param("QZA.KMW.JVB.NDF.GTY.html", id="stack-html-suffix"),
        pytest.param("Qza-Kmw-Jvb-Ndf-Gty-Xkq-Plm-Wbn", id="title-case-8seg"),
        pytest.param("QZXKMWAMEJVBNDFGTY", id="cluster6-unsegmented"),
        pytest.param("QZAKMEJVBNDFGTYA", id="cluster8-unsegmented"),
        pytest.param("QZAKMEJVBNDF2025", id="cluster8-letters-year"),
    ],
)
@pytest.mark.parametrize("prefix", [f"{HOST}/reset/", f"{HOST}/method?q="], ids=["path", "query"])
def test_fragmented_stacks_are_redacted(prefix, token):
    exported, rendered, _ = _exported_url(prefix + token)
    assert exported == prefix + MARKER
    assert token not in rendered
    assert unquote(token) not in rendered


@pytest.mark.parametrize(
    "suffix",
    [
        "/api/XML-HTTP-REQUEST-API",
        "/api/XMLHTTPREQUESTAPI",
        "/files/XML-HTTP-REQUEST-API.html",
        "/files/html.css.xml.http.reference.html",
        "/returns-2024/annual-report-2024",
        "/method?q=annual-report-2024",
        "/files/chapter.2024.section.2025.html",
        "/docs/rfc9110.section.15.5.1.1.1.1.1",
        "/files/getting.started.en.gb.guide.html",
        "/method/~sam/returns-2024",
        "/files/how-to-read-the-report.html",
        "/files/css.html.xml.http.js",
        "/files/xml.http.requests.documentation.html",
        "/files/Getting.Started.With.The.Guide.html",
        "/p/REPORT-QZX-KMW-JVB-NDF",
        "/p/strengths-rhythm-schwarzenegger",
        "/p/STRENGTHSRHYTHM",
        "/p/SCHWARZENEGGER2025",
        "/reset/ANNUALREPORT2025",
        "/p/qza-kmw-jvb",
        "/p/qza-kmw-jvb-ndf-gty",
        "/p/qza.kmw.jvb.ndf.gtya.xkq",
        "/p/MEJAVBNODFGTYAXKQW",
        "/p/mejavbnodfgtyaxkqwpa",
        "/p/VOKAZEBUXOQIWAKEMZ42",
        "/p/Qza-Kmw-Jvb-Ndf-Gty",
    ],
    ids=[
        "acronym-slug", "acronym-concat", "acronym-stem-file",
        "dotted-acronym-file", "slugs", "slug-query", "chapter-years",
        "rfc-sections", "locale-file", "tilde-user",
        "hyphenated-filename", "tech-dotted", "dotted-words",
        "title-dotted", "mixed-share-exactly-third", "strengths-slug",
        "strengths-concat", "schwarzenegger-year", "word-year",
        "short-slug", "lower-stack-below-threshold",
        "lower-dotted-19-residual", "vowel-letters-residual",
        "vowel-letters-residual-lower", "pronounceable-residual",
        "title-case-stack-residual",
    ],
)
def test_benign_stacks_keep_original_spelling(suffix):
    exported, _, _ = _exported_url(HOST + suffix)
    assert exported == HOST + suffix


@pytest.mark.parametrize(
    "segment,bears",
    [
        ("QZA", False),
        ("MEJV", False),
        ("GTYA", False),
        ("GTY", False),
        ("REQUEST", True),
        ("report", True),
        ("returns", True),
        ("http", True),
        ("XML", True),
        ("2024", True),
        ("rfc9110", True),
        ("x86", True),
        ("QZ9", False),
        ("v2", False),
        ("oauth", True),
        ("strengths", True),
        ("rhythm", True),
        ("schwarzenegger", True),
    ],
)
def test_segment_bearing(segment, bears):
    assert _segment_bears(segment) is bears


@pytest.mark.parametrize(
    "run,wordlike",
    [
        ("strengths", True),
        ("rhythm", True),
        ("schwarzenegger", True),
        ("XMLHTTPREQUESTAPI", True),
        ("XMLHTTPREQUEST", True),
        ("QZXKMWAMEJVBNDFGTY", False),
        ("QZAKMEJVBNDFGTYA", False),
        ("MEJAVBNODFGTYAXKQW", True),
        ("ANNUALREPORT", True),
    ],
)
def test_letter_run_wordlike_cluster_bound(run, wordlike):
    assert _letter_run_is_wordlike(run) is wordlike


def test_stack_masking_does_not_change_verdict():
    _, _, benign = _exported_url(f"{HOST}/returns-2024/annual-report-2024")
    _, _, stacked = _exported_url(f"{HOST}/reset/QZAK-MEJV-BNDF-GTYA-XKQW-PLMK")
    assert stacked["verdict"] == benign["verdict"]
    assert stacked["cumulative"] == benign["cumulative"]
    assert stacked["reconciliation"] == benign["reconciliation"]
