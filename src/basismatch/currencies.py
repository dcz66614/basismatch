"""Static set of 178 current ISO 4217 alphabetic codes (SIX List One).

The list basis is the SIX ISO 4217 List One (current currencies and
funds, Table A.1) including amendments through Amendment 180
(effective 2026-01-01). ANG (Amendment 176, withdrawn 2025-03-31,
replaced by XCG) and BGN (Amendment 180, withdrawn 2026-01-01 on
Bulgaria's euro adoption) are excluded as historic List Three codes,
as is CUC (Cuban convertible peso, withdrawn 2021-06). XAD (Arab
Accounting Dinar, numeric 396), added by Amendment 179, is included.

The set includes fund codes (BOV, CHE, CHW, CLF, COU, MXV, USN, UYI,
UYW), precious metals (XAU, XAG, XPT, XPD), and special codes (XAD,
XDR, XBA-XBD, XSU, XUA, XTS, and XXX). XXX denotes "no currency": it
is accepted as a code, but it carries no currency semantics, so an
all-XXX declaration does not establish a common monetary
denomination. Historic and withdrawn codes from List Three (Table
A.3), such as ANG, BGN, CUC, SLL, ZWL, and HRK, are excluded.
Membership checks use the frozen table without network access. The
pinned reference list is tests/fixtures/iso4217_list_one_2026-01-01.txt.
"""

__all__ = ["ISO_4217_CODES", "is_iso4217_code"]

ISO_4217_CODES: frozenset[str] = frozenset((
    "AED", "AFN", "ALL", "AMD", "AOA", "ARS", "AUD", "AWG", "AZN", "BAM",
    "BBD", "BDT", "BHD", "BIF", "BMD", "BND", "BOB", "BOV", "BRL", "BSD",
    "BTN", "BWP", "BYN", "BZD", "CAD", "CDF", "CHE", "CHF", "CHW", "CLF",
    "CLP", "CNY", "COP", "COU", "CRC", "CUP", "CVE", "CZK", "DJF", "DKK",
    "DOP", "DZD", "EGP", "ERN", "ETB", "EUR", "FJD", "FKP", "GBP", "GEL",
    "GHS", "GIP", "GMD", "GNF", "GTQ", "GYD", "HKD", "HNL", "HTG", "HUF",
    "IDR", "ILS", "INR", "IQD", "IRR", "ISK", "JMD", "JOD", "JPY", "KES",
    "KGS", "KHR", "KMF", "KPW", "KRW", "KWD", "KYD", "KZT", "LAK", "LBP",
    "LKR", "LRD", "LSL", "LYD", "MAD", "MDL", "MGA", "MKD", "MMK", "MNT",
    "MOP", "MRU", "MUR", "MVR", "MWK", "MXN", "MXV", "MYR", "MZN", "NAD",
    "NGN", "NIO", "NOK", "NPR", "NZD", "OMR", "PAB", "PEN", "PGK", "PHP",
    "PKR", "PLN", "PYG", "QAR", "RON", "RSD", "RUB", "RWF", "SAR", "SBD",
    "SCR", "SDG", "SEK", "SGD", "SHP", "SLE", "SOS", "SRD", "SSP", "STN",
    "SVC", "SYP", "SZL", "THB", "TJS", "TMT", "TND", "TOP", "TRY", "TTD",
    "TWD", "TZS", "UAH", "UGX", "USD", "USN", "UYI", "UYU", "UYW", "UZS",
    "VED", "VES", "VND", "VUV", "WST", "XAD", "XAF", "XAG", "XAU", "XBA",
    "XBB", "XBC", "XBD", "XCD", "XCG", "XDR", "XOF", "XPD", "XPF", "XPT",
    "XSU", "XTS", "XUA", "XXX", "YER", "ZAR", "ZMW", "ZWG",
))


def is_iso4217_code(value: str) -> bool:
    return value in ISO_4217_CODES
