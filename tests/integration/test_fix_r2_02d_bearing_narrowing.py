"""FIX-R2-02d: narrow digit-bearing and generalize the dotted
bearing-share check, closing the two bearing-rule holes the
FIX-R2-02c confirmation reproduced.

Digit-bearing was too broad: any segment with at most four digits
and a digit run of two or more bore a stack, so license-key serial
groups such as AB12-CD34-EF56-GH78 and QZ99-KM88-JV77-ND66 survived.
A pure digit segment now bears only when it is a true year (four
digits, 1900-2099); a letter-plus-digit segment bears on digits
only when its letter part is a technology piece or a lowercase
identifier shape (one letter run and one digit run of two to four
digits: a single letter as in x86, or at least three letters with
a digit run of at least three as in rfc9110 and sha256), with
every digit run at most four digits. Serial groups such as AB12,
QZ99, 1234, 5678 and QZ9 do not bear. A letter run of five or
more wordlike letters still bears on its own (report2024,
section2025).

Dotted bearing was too narrow: the bearing-share check ran only
when every piece was a short pure-letter piece, so one long word
or digit piece exempted a whole fragment stack
(QZA.KMW.JVB.NDF.GTYA.XKQW.PLMK.reference.html,
QZA.KMW.JVB.NDF.2024.GTYA). The check now applies to every
separator stack of three or more pieces totalling at least
sixteen letters and digits, as well as to all-short stacks as
before, with a trailing filename extension not bearing the stack.

The acronym-stack exception tightens: technology pieces must
cover at least half of a run (was a third), so
XMLQZAKMHTTPEJVBNAPIQZAKM masks while XMLHTTPREQUESTAPI, whose
tech pieces cover ten of seventeen letters, survives. Synthetic
values only."""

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
        # Digit-bearing serial groups (02c confirmation section 2a).
        pytest.param("AB12-CD34-EF56-GH78", id="license-2x2-groups"),
        pytest.param("AB12-CD34-EF56-GH78-IJ90", id="license-2x2-groups-5"),
        pytest.param("QZ12-KM34-JV56-ND78", id="license-2x2-variant"),
        pytest.param("QZ99-KM88-JV77-ND66", id="license-high-digits"),
        pytest.param("ab12-cd34-ef56-gh78-ij90", id="license-lower-5-groups"),
        pytest.param("AB12.CD34.EF56.GH78", id="license-dotted"),
        pytest.param("QZX-1234-KMW-5678-JVB-NDF", id="non-year-digit-segments"),
        pytest.param("QZX-9999-KMW-8888-JVB-NDF", id="non-year-9999-segments"),
        pytest.param("1234-5678-ABCD-EFGH", id="digit-led-groups"),
        # Dotted bearing escape (02c confirmation section 2b).
        pytest.param(
            "QZA.KMW.JVB.NDF.GTYA.XKQW.PLMK.reference.html",
            id="dotted-word-piece-exemption",
        ),
        pytest.param(
            "QZA.KMW.JVB.NDF.GTYA.XKQW.PLMK.ZXQW.reference.html",
            id="dotted-word-piece-exemption-long",
        ),
        pytest.param("QZA.KMW.JVB.NDF.2024.GTYA", id="dotted-year-piece-exemption"),
        pytest.param("QZA.KMW.JVB.NDF.1234.GTYA", id="dotted-digit-piece-exemption"),
        # Hyphen twins of the dotted escapes keep masking.
        pytest.param(
            "QZA-KMW-JVB-NDF-GTYA-XKQW-PLMK-REFERENCE", id="hyphen-word-twin"
        ),
        pytest.param("QZA-KMW-JVB-NDF-2024-GTYA", id="hyphen-year-twin"),
        # Acronym-stack tightening (02c confirmation section 2c).
        pytest.param("XMLQZAKMHTTPEJVBNAPIQZAKM", id="acronym-fake-chunks"),
        pytest.param("XMLQZAKMHTTPEJVBN", id="acronym-fake-chunks-short"),
    ],
)
@pytest.mark.parametrize("prefix", [f"{HOST}/reset/", f"{HOST}/method?q="], ids=["path", "query"])
def test_serial_and_dotted_escape_stacks_are_redacted(prefix, token):
    exported, rendered, _ = _exported_url(prefix + token)
    assert exported == prefix + MARKER
    assert token not in rendered
    assert unquote(token) not in rendered


@pytest.mark.parametrize(
    "suffix",
    [
        "/returns-2024/annual-report-2024",
        "/method?q=annual-report-2024",
        "/files/chapter.2024.section.2025.html",
        "/docs/rfc9110.section.15.5.1.1.1.1.1",
        "/files/html.css.xml.http.reference.html",
        "/files/getting.started.en.gb.guide.html",
        "/files/chapter.100.section.200.html",
        "/files/annual-report2024.html",
        "/files/section2025-notes.html",
        "/releases/1.2.3",
        "/files/version.1.2.3.html",
        "/p/2025-01-03",
        "/files/2025-01-03-report.html",
        "/api/XMLHTTPREQUESTAPI",
        "/api/XMLHTTPREQUEST",
        "/api/XML-HTTP-REQUEST-API",
        # Disclosed literal-retention envelope: bearing share at or
        # above a third survives by design (KNOWN_LIMITATIONS).
        "/p/REPORT-ANNUAL-QZX-KMW-JVB-NDF-GTY-XKQW",
        "/p/QZX-2024-KMW-2025-JVB-NDF",
        "/p/HTML-HTTP-QZX-KMW-JVB",
        "/p/QZA.KMW.JVB.NDF.2024.2025.GTYA",
    ],
    ids=[
        "slugs", "slug-query", "chapter-years", "rfc-sections",
        "dotted-acronym-file", "locale-file", "chapter-numbers",
        "word-year-file", "section-year-file", "version", "version-file",
        "date", "date-file", "acronym-concat", "acronym-concat-no-api",
        "acronym-slug", "two-words-envelope", "two-years-envelope",
        "two-tech-envelope", "dotted-two-years-envelope",
    ],
)
def test_benign_stacks_keep_original_spelling(suffix):
    exported, _, _ = _exported_url(HOST + suffix)
    assert exported == HOST + suffix


@pytest.mark.parametrize(
    "segment,bears",
    [
        # Serial groups and non-year digit segments do not bear.
        ("AB12", False),
        ("CD34", False),
        ("QZ99", False),
        ("ab12", False),
        ("QZ9", False),
        ("1234", False),
        ("5678", False),
        ("9999", False),
        ("99", False),
        ("15", False),
        ("100", False),
        ("1899", False),
        ("2100", False),
        ("AB1234", False),
        ("v2", False),
        # True years bear.
        ("2024", True),
        ("1900", True),
        ("2099", True),
        # Word-plus-year and wordlike runs bear.
        ("report2024", True),
        ("section2025", True),
        ("REPORT2024", True),
        # Technology letter parts bear with digit runs up to four.
        ("api2024", True),
        ("xml2024", True),
        ("api20245", False),
        # Lowercase identifier shapes bear (rfc9110, sha256, x86).
        ("rfc9110", True),
        ("sha256", True),
        ("x86", True),
        ("h264", True),
    ],
)
def test_segment_bearing_narrowed(segment, bears):
    assert _segment_bears(segment) is bears


@pytest.mark.parametrize(
    "run,wordlike",
    [
        ("XMLHTTPREQUESTAPI", True),
        ("XMLHTTPREQUEST", True),
        ("XMLQZAKMHTTPEJVBNAPIQZAKM", False),
        ("XMLQZAKMHTTPEJVBN", False),
    ],
)
def test_acronym_stack_tech_coverage(run, wordlike):
    assert _letter_run_is_wordlike(run) is wordlike


def test_serial_stack_masking_does_not_change_verdict():
    _, _, benign = _exported_url(f"{HOST}/returns-2024/annual-report-2024")
    _, _, stacked = _exported_url(f"{HOST}/reset/AB12-CD34-EF56-GH78")
    assert stacked["verdict"] == benign["verdict"]
    assert stacked["cumulative"] == benign["cumulative"]
    assert stacked["reconciliation"] == benign["reconciliation"]
