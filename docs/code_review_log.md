# Code Review Log

**Date:** 2026-12-17
**Scope:** `app/leave.py`, `app/models.py`, `app/settings.py`, `app/main.py`, `loader.py`, `document_report.py`, and the tests in `tests/`.
**Method:** I read the code and compared it with the business requirements and the existing tests. I reproduced every finding by running the code against synthetic temporary files or inputs. No application code was changed.
**Baseline:** `pytest` 43 passed, 1 xfailed. `ruff check .` and `mypy app loader.py` are clean.
**Fixes (Day 8 branch, 2026-12-23):** all findings fixed with regression tests (see Status column). After the fixes: `pytest` 277 passed, `ruff check .` clean, `mypy .` clean. F5 assumes JSON policies keep their text in a `content` field (no JSON policies exist yet). F7 limit (1,000 characters) chosen by the trainee; confirm with the product owner.

## Summary

| # | Severity | File | Issue | Category | Status | Regression test |
|---|---|---|---|---|---|---|
| F1 | High | `loader.py` | Mixed `doc_id` types crash the whole load | Edge case / crash | Fixed: non-text `doc_id` skipped with reason | `test_f1_*` |
| F2 | Medium | `loader.py` | Files saved with a UTF-8 BOM are skipped as "Missing front matter" | Edge case | Fixed: read with `utf-8-sig` | `test_f2_*` |
| F3 | Medium | `loader.py` | JSON `"version": null` becomes the string `"None"` | Silent failure | Fixed: null `version` skipped as missing | `test_f3_*` |
| F4 | Medium | `loader.py` | Missing `doc_id`/`title`/`owner`/`version` are loaded as `None` without warning | Silent failure | Fixed: missing/blank required fields skipped with reason | `test_f4_*` (5 cases) |
| F5 | Medium | `loader.py` | JSON with no `content`, or non-text `content`, gives a misleading `char_count` | Silent failure | Fixed: JSON needs text `content` | `test_f5_*` (3 cases) |
| F6 | Medium | `app/settings.py` | `.env` and `policy_dir` are relative to the current folder | Edge case | Fixed: paths based on project folder | `tests/test_settings.py` (`test_f6_*`) |
| F7 | Medium | `app/models.py` | `Question.text` has no maximum length | Missing validation / insecure pattern | Fixed: max 1,000 characters (`MAX_QUESTION_LENGTH`) | `test_models.py`, `test_api.py` |
| F8 | Low | `app/settings.py` | Whitespace-only API key and model accepted; unclear empty-key message | Missing validation | Fixed: blank key/model rejected, value never in message | `test_f8_*` |
| F9 | Low | `loader.py` | Trailing apostrophe stripped from front matter values | Edge case | Fixed: only matching quote pairs removed | `test_f9_*` (5 cases) |
| F10 | Low | `app/leave.py` | NumPy/pandas integers rejected as "not an int" | Edge case (decision needed) | Fixed (decision: accept any integer type via `operator.index`) | `test_accrual_*numpy*` |
| F11 | Open | `app/models.py` | Citation `doc_id` + `section` rule not implemented | Missing validation (known) | Fixed Day 8: `Citation(doc_id, section)` model | `test_models.py`, xfail removed |

---

## F1: Mixed `doc_id` types crash the loader (High)

**File and issue:** `loader.py:94`, `sorted(records, key=lambda record: record["doc_id"] or "")`. A JSON file can hold a numeric `doc_id`, for example `"doc_id": 123`. That record is sorted alongside the string IDs from the other files.

**Reproduced:** a folder with `a.md` (`doc_id: POL-A-001`) and `b.json` (`"doc_id": 123`):
```
TypeError: '<' not supported between instances of 'int' and 'str'
```
The exception is raised outside the `try/except`, so the whole run stops and no documents are returned.

**Why it is incorrect:** the loader requirement is to report and skip bad files and never crash. One bad file stops every valid file from loading.

**Expected behaviour:** the file with a non-text `doc_id` is skipped with a reason, and all other files still load in `doc_id` order.

**Suggested fix:** in `load_document()` or `build_record()`, raise `ValueError("doc_id must be a string")` when `doc_id` is present but not a `str`. The existing `except` then skips the file. Alternatively, sort with `key=lambda r: str(r["doc_id"] or "")`, but that hides the bad data rather than reporting it.

**Regression test:** `tests/test_load_documents.py`: write a valid `.md` and a `.json` with `"doc_id": 123` to `tmp_path`. Assert that only the `.md` record is returned and that stderr contains `Skipped b.json: doc_id must be a string`.

---

## F2: UTF-8 BOM files skipped as "Missing front matter" (Medium)

**File and issue:** `loader.py:40` reads with `encoding="utf-8"`. A file that starts with a byte-order mark (BOM) then has `"﻿---"` as its first line, which does not equal `---`.

**Reproduced:** a valid policy saved with a BOM gives `Skipped a.md: Missing front matter`.

**Why it is incorrect:** the front matter is present. Windows tools often add a BOM; Windows PowerShell 5.1 `Out-File -Encoding utf8` does, for example. The file is rejected, and the reason given is wrong.

**Expected behaviour:** a BOM-prefixed file loads exactly like the same file without a BOM.

**Suggested fix:** read with `encoding="utf-8-sig"` in `load_markdown()` and `load_json()`. This removes a leading BOM if there is one and is otherwise identical to `utf-8`.

**Regression test:** write `b"\xef\xbb\xbf---\ndoc_id: POL-BOM-001\n...---\nbody"` to `tmp_path` and assert that the record loads with `doc_id == "POL-BOM-001"`. Add the same case for `.json`.

---

## F3: JSON `"version": null` becomes `"None"` (Medium)

**File and issue:** `loader.py:62`, `str(fields["version"]) if "version" in fields else None`. The key is present with the value `None`, so the code produces `str(None)`, which is `"None"`.

**Reproduced:** `{"doc_id": "POL-N-001", ..., "version": null}` gives `'version': 'None'`. `Document` then accepts `"None"` as a valid version, so validation does not catch it either.

**Why it is incorrect:** a missing version turns into a believable-looking value. It is not reported anywhere.

**Expected behaviour:** `version` is `None`, so `Document` validation rejects it, or the file is skipped with a reason.

**Suggested fix:** `version = fields.get("version"); "version": str(version) if version is not None else None`.

**Regression test:** a JSON file with `"version": null` should give a record with `version is None`. A second case should check that `Document.model_validate` on that record raises an error on `version`.

---

## F4: Missing required fields loaded as `None` without warning (Medium)

**File and issue:** `loader.py:56-65`, `build_record()` uses `fields.get(...)` for `doc_id`, `title`, `owner` and `version`. A file without these fields is still "loaded".

**Reproduced:** a `.md` file containing only `title` and `owner` gives `{'doc_id': None, ..., 'version': None}`. Nothing is printed to stderr, and the record sorts first.

**Why it is incorrect:** this is a silent failure. Every other bad-file case (empty file, invalid JSON, missing front matter) is skipped with a reason, but an incomplete file is passed on as if valid. Only `tests/test_load_documents.py` catches it later, through `Document` validation. `document_report.py` would count the file without any warning.

**Expected behaviour:** a file missing `doc_id` is skipped with `Skipped a.md: Missing doc_id`, consistent with the other skip reasons. The same could apply to `title`, `owner` and `version`.

**Suggested fix:** in `build_record()`, collect the required keys that are missing or blank, and raise `ValueError(f"Missing {', '.join(missing)}")`. Alternatively, validate each record with `Document` inside the loader. That needs `type` from the file extension, the gap noted in `tests/test_load_documents.py:add_type`.

**Regression test:** a `.md` file without `doc_id` in `tmp_path` should give an empty result, and stderr should contain `Skipped a.md: Missing doc_id`.

---

## F5: JSON `content` missing or not text gives a misleading `char_count` (Medium)

**File and issue:** `loader.py:53`, `str(data.get("content", ""))`.

**Reproduced:**
- With no `content` key: `char_count: 0`, and no warning.
- With `"content": ["a", "b"]`: `char_count: 10`, which is the length of the string `"['a', 'b']"`.

**Why it is incorrect:** `char_count` is meant to be the length of the document text. A JSON policy with no text is reported as a valid 0-character document. A list is converted to its Python representation and counted.

**Expected behaviour:** a JSON file without a text `content` field is skipped with a reason, for example `Missing or invalid content`.

**Suggested fix:** `content = data.get("content"); if not isinstance(content, str): raise ValueError("Missing or invalid content")`. Note that the `content` key was an assumption made when `loader.py` was written. Confirm the agreed JSON format before fixing.

**Regression test:** JSON files with (a) no `content` and (b) `"content": ["a"]` should both be skipped, and stderr should show the reason.

---

## F6: `.env` and `policy_dir` depend on the current folder (Medium)

**File and issue:** `app/settings.py:13` uses `env_file=".env"`, and `app/settings.py:17` uses `policy_dir = Path("data/policies")`. Both paths are relative to the folder the program is started from, not to the project.

**Reproduced:** with `ANTHROPIC_API_KEY` set only in a `.env` file, starting Python from a subfolder gives `ValidationError: anthropic_api_key Field required`. The `.env` file is not found. The terminal history shows the tests are often run from `tests/`.

**Why it is incorrect:** settings that are valid in `.env` fail, or point at the wrong policy folder, depending on where the command is run.

**Expected behaviour:** settings load the same way from any working folder.

**Suggested fix:** define `PROJECT_ROOT = Path(__file__).resolve().parent.parent`. Then use `env_file=PROJECT_ROOT / ".env"` and `policy_dir: Path = PROJECT_ROOT / "data" / "policies"`. A relative `POLICY_DIR` in the environment could also be resolved against `PROJECT_ROOT`.

**Regression test:** use `monkeypatch.chdir(tmp_path)`, unset `ANTHROPIC_API_KEY`, and create `Settings()` with `_env_file` pointed at a temporary `.env`. Alternatively, assert that `Settings.model_config["env_file"]` is absolute. Also assert that `Settings().policy_dir.is_absolute()`.

---

## F7: `Question.text` has no maximum length (Medium)

**File and issue:** `app/models.py:45`. `text` has a minimum of 3 characters but no maximum.

**Reproduced:** `POST /ask` with a 1,000,000-character question returns `200`.

**Why it is incorrect:** no business requirement sets a limit yet, so this is a forward-looking risk rather than a broken rule. When `/ask` calls Claude, an unlimited question can cost a large number of tokens per request, and it can be used to overload the service. It also makes prompt-injection payloads easier to send.

**Expected behaviour:** questions over an agreed limit return `422`, for example 1,000 characters.

**Suggested fix:** add a `_max_length(1000)` check next to `_min_length(3)`, checked after trimming, with the limit as a named constant. Agree the limit with the product owner.

**Regression test:** `tests/test_models.py` should check that a 1,001-character question raises one `value_error` on `text`, and that exactly 1,000 characters is accepted. `tests/test_api.py` should check that the same over-limit request to `POST /ask` returns `422`.

---

## F8: Whitespace-only API key and model accepted; unclear empty-key message (Low)

**File and issue:** `app/settings.py:15-16`. `min_length=1` counts spaces, and `SecretStr` is not stripped.

**Reproduced:**
- `ANTHROPIC_API_KEY="   "` is accepted.
- `CLAUDE_MODEL="   "` is accepted.
- `ANTHROPIC_API_KEY=""` gives `Value should have at least 1 item after validation`, which is a confusing message.

This was already logged on Day 3 as "Noted, not fixed".

**Why it is incorrect:** a blank key passes startup and fails only on the first Claude call, which is harder to diagnose. The models reject whitespace-only strings everywhere else.

**Expected behaviour:** blank or whitespace-only `ANTHROPIC_API_KEY` or `CLAUDE_MODEL` fails at startup with `must not be empty or whitespace only`.

**Suggested fix:** add a `field_validator("anthropic_api_key", "claude_model")` that strips the value and raises `ValueError("must not be empty or whitespace only")`. For `SecretStr`, check `value.get_secret_value().strip()`. Do not include the key's value in the error message.

**Regression test:** use `monkeypatch.setenv` with `""` and `"   "` for each variable. Assert that a `ValidationError` names the field, and that the raw key value is not in `str(error)`.

---

## F9: Trailing apostrophe stripped from front matter values (Low)

**File and issue:** `loader.py:34`, `value.strip().strip("\"'")`. This removes any leading or trailing quote character, even when the quotes are not a matching pair.

**Reproduced:** `title: Managers'` gives `'title': 'Managers'`. The possessive apostrophe is lost.

**Why it is incorrect:** the value is changed without warning. None of the current 12 policies are affected.

**Expected behaviour:** only a matching pair of surrounding quotes is removed (`"x"` or `'x'`). Other characters are kept.

**Suggested fix:** remove one character from each end only if `len(value) >= 2` and `value[0] == value[-1]` and `value[0]` is a quote character.

**Regression test:** a `.md` file with `title: Managers'` should load with `title == "Managers'"`, and `version: "3.2"` should still give `"3.2"`.

---

## F10: NumPy/pandas integers rejected by `annual_accrual` (Low, decision needed)

**File and issue:** `app/leave.py:13`, `isinstance(months_worked, int)`. NumPy integer types, which are what pandas returns, are not subclasses of `int`.

**Reproduced:** `annual_accrual(np.int64(6))` gives `TypeError: months_worked must be an int, got int64`.

**Why it may be incorrect:** the project uses pandas (`document_report.py`). Month values taken from a DataFrame would be rejected even though they are whole numbers. The requirement "invalid input types must be rejected" does not say whether NumPy integers are valid.

**Expected behaviour:** to be decided. Either accept any integer type, or keep rejecting NumPy integers and document that callers must convert with `int(...)`.

**Suggested fix (if they should be accepted):** check `isinstance(months_worked, numbers.Integral) and not isinstance(months_worked, bool)`, then use `int(months_worked)`.

**Regression test:** add a test that `annual_accrual(np.int64(6)) == 9.0`. If they stay rejected, add a test that it raises `TypeError` instead, so the decision is recorded in the tests.

---

## F11: Citation `doc_id` + `section` rule not implemented (Open, known)

**File and issue:** `app/models.py:53`. `Answer.citations` is `list[NonBlankStr]`, so any non-blank text is accepted.

**Reproduced:** `citations=["anything at all"]` and `citations=["POL-HR-001", "POL-HR-001"]` are both accepted.

**Why it is incorrect:** the business rule requires each citation to contain `doc_id` and `section`. This is already tracked by `tests/test_models.py::test_invalid_citation_missing_section` (strict xfail).

**Expected behaviour:** each citation is an object with a non-blank `doc_id` and `section`. A citation missing either field raises a `missing` error.

**Suggested fix:** add `class Citation(BaseModel): doc_id: NonBlankStr; section: NonBlankStr` and change the field to `citations: list[Citation]`. Then update the stub in `app/main.py` and the string citations in `tests/test_models.py`.

**Regression test:** remove the `xfail` mark from the existing test. Add tests that a citation missing `doc_id` is rejected, and that `{"doc_id": "POL-HR-001", "section": "1.1"}` is accepted.

---

## Checked, no issue found

- **Hallucinated function calls:** none. Every import and API used resolves and runs under the test suite, including `AfterValidator`, `model_validator`, `SecretStr`, `SettingsConfigDict`, pandas named aggregation (`.agg(documents=(...))`) and `TestClient`. The default model ID `claude-sonnet-5-5` is a valid model ID.
- **`app/leave.py` against the business requirements:** 1.5 days per month, a cap of 18 days, zero months returning 0, negative months raising `ValueError`, and `TypeError` for floats, `bool`, `str`, `None` and `list` all hold. Inputs over 12 months, including `10**30`, give 18.0, which the tests expect.
- **`app/main.py`:** `/health` and the `/ask` stub match the contract and their tests. The unused `question` parameter is expected for a stub.
- **Secrets and logging:** the API key is a `SecretStr` and shows as `**********` in `repr`. `.env` is in `.gitignore`. Skip messages print file names and reasons, not file contents.
- **Non-UTF-8 files:** these are skipped with the decode error as the reason, not a crash, because `UnicodeDecodeError` is a subclass of `ValueError`.
- **`document_report.py`:** results are correct for the current data. Records without an owner would be grouped under a blank or NaN owner because of `dropna=False`. This is acceptable, but it would be fixed as a side effect of F4.
