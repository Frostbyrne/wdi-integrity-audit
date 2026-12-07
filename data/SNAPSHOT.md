# WDI snapshot

- **Source:** World Bank, World Development Indicators bulk CSV
  - Requested: https://databank.worldbank.org/data/download/WDI_CSV.zip (HTTP 301 ->)
  - Served from: https://databankfiles.worldbank.org/public/ddpext_download/WDI_CSV.zip
  - Catalog: https://datacatalog.worldbank.org/search/dataset/0037712
- **Downloaded:** 2026-12-07 15:08 UTC
- **Release date:** WDI database `lastupdated` = **2026-11-11** (API `https://api.worldbank.org/v2/sources/2`);
  zip `Last-Modified: Mon, 16 Nov 2026 01:08:49 GMT`, ETag `0x8DF437E2C4EA4A9`; member files dated 2026-11-16.
- **Zip:** 282,495,540 bytes, sha256 `abbe23673c4e33387e8a7bd02fe31ca26fff841377fa5ce855c18094b1ec52af`

| member | bytes | sha256 |
|---|---:|---|
| WDICSV.csv | 199,054,065 | 3e01fdccb7561feae938b893c0fa7c75a89550ec7582df160af02efbecf5e197 |
| WDICountry.csv | 157,319 | f812f25d0576e48433937713417c9d50b4c325b4c7950e4afc1a52c2711f60e8 |
| WDISeries.csv | 5,961,314 | 701d3fc76a3a1f39fd8b1cfe56d332c4fbe5a783a0f83775e1b736c765a5189d |
| WDIcountry-series.csv | 1,362,729 | a3a6a27a4a6708e6cb8cddf1a480b02c9f3b7efe46cd1cd35c89355a2b0903ef |
| WDIfootnote.csv | 75,901,357 | 189a8ee756ac3af1bf24eaefa2074085608a8d141f86b15459b36188b028f210 |
| WDIseries-time.csv | 14,895 | 34842bf3e14050cd34f6792ba63d64fc559a7ab83eafaab68fad1ae8e8901dc8 |

- **Contents after conversion:** 9,053,064 non-empty values; 1,498 series; 265 economies+aggregates
  (217 economies, 48 aggregates); years 1960-2025.
- Raw zip deleted after conversion (`scripts/convert.py`); CSVs were read directly from the zip, never extracted.

## Derived files
- `data/wdi.parquet` long: country_code, series_code, year, value (float64 parsed from the published string),
  decimals (digits after the decimal point in the published string; used for precision-aware tolerances).
- `data/series.csv` code, name, unit (Unit of measure, else the trailing parenthetical of the name),
  unit_from_name, source, topic, aggregation_method, periodicity.
- `data/countries.csv` code, name, iso2, region, income_group, lending_category, is_aggregate, member_of
  (`;`-joined aggregate codes from the API /v2 region, incomelevel and lendingtype endpoints; WLD = all economies).
- `data/footnotes.parquet`, `data/country_series_notes.parquet`, `data/series_time_notes.csv`: WDI notes,
  used only for post-hoc annotation of flags.
