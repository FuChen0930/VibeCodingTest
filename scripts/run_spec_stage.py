import argparse
import json
import re
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import NamedTuple

if __package__:
    from .codex_runner import SOLUTION_ROOT, CodexRunError, run_codex
else:
    from codex_runner import SOLUTION_ROOT, CodexRunError, run_codex


ACCEPTANCE_PATH = SOLUTION_ROOT / "docs" / "acceptance.md"
CASE_ID = "BT-003"
EXPECTED_CASE = {
    "case_id": CASE_ID,
    "from_balance": 100,
    "to_balance": 200,
    "amount": 0,
    "expected_success": False,
    "expected_from_balance": 100,
    "expected_to_balance": 200,
}
PROMPT = (
    "請先用 Get-Content -LiteralPath 'docs/acceptance.md' -Encoding UTF8 讀取驗收文件。\n"
    "把下列需求轉成一個 JSON 物件。BT-003。A 原有 100，B 原有 200，"
    "A 嘗試轉帳 0 給 B。預期轉帳失敗，A 仍為 100，B 仍為 200。\n"
    f"欄位為 {', '.join(EXPECTED_CASE)}。"
    "case_id 使用字串，expected_success 使用布林值，餘額與金額使用整數。\n"
    "最終只回覆純 JSON，省略 Markdown 圍欄及說明。"
)
HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+)$", re.MULTILINE)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field {key!r}.")
        result[key] = value
    return result


def validate_spec(answer: str, expected_case: dict = EXPECTED_CASE) -> dict:
    try:
        case = json.loads(answer, object_pairs_hook=unique_object)
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON from Codex ({error}).") from error

    if not isinstance(case, dict):
        raise ValueError("Codex must return one JSON object.")
    missing = expected_case.keys() - case.keys()
    unexpected = case.keys() - expected_case.keys()
    if missing or unexpected:
        raise ValueError(f"JSON fields differ. Missing {sorted(missing)!r}. Unexpected {sorted(unexpected)!r}.")
    for field, expected in expected_case.items():
        actual = case[field]
        if type(actual) is not type(expected) or actual != expected:
            raise ValueError(f"Field {field!r} must be {expected!r}, got {actual!r}.")
    return case


def render_case(case: dict, title: str | None = None) -> str:
    outcome = "成功" if case["expected_success"] else "失敗"
    if title is None:
        title = f"轉帳金額為 {case['amount']} 時{outcome}"
        balance_description = "仍為"
    else:
        balance_description = "為" if case["expected_success"] else "仍為"
    return (
        f"## {case['case_id']} {title}\n\n"
        f"- **Given** 帳戶 A 餘額為 {case['from_balance']}，帳戶 B 餘額為 {case['to_balance']}。\n"
        f"- **When** 帳戶 A 嘗試轉帳 {case['amount']} 給帳戶 B。\n"
        f"- **Then** 轉帳{outcome}，帳戶 A 餘額{balance_description} {case['expected_from_balance']}，"
        f"帳戶 B 餘額{balance_description} {case['expected_to_balance']}。\n"
    )


def normalized_steps(body: str) -> list[str]:
    steps = []
    for line in body.splitlines():
        if not line.strip():
            continue
        line = re.sub(r"^\s*[-+*]\s+\*\*(Given|When|Then)\*\*\s*[:：]?", r"\1 ", line)
        line = " ".join(line.split())
        line = re.sub(r"(?<![0-9]) | (?![0-9])", "", line)
        line = line.replace("帳戶", "").replace("的餘額", "餘額").replace(",", "，")
        line = re.sub(r"([AB])原有", r"\1餘額為", line)
        line = re.sub(r"([AB])仍為", r"\1餘額仍為", line)
        line = re.sub(r"(?<=[0-9])元(?=[，。給]|$)", "", line)
        steps.append(line.rstrip("。."))
    return steps


def case_exists(document: bytes, scenario: str, case_id: str = CASE_ID) -> bool:
    case_in_heading = re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(case_id)}(?![A-Za-z0-9_-])")
    text = document.decode("utf-8-sig")
    expected_steps = normalized_steps(scenario.partition("\n")[2])
    headings = list(HEADING.finditer(text))
    found = False
    for index, heading in enumerate(headings):
        if not case_in_heading.search(heading[1]):
            continue
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        if normalized_steps(text[heading.end():end]) != expected_steps:
            raise ValueError(f"{case_id} already exists with conflicting Given / When / Then content.")
        found = True
    return found


def read_acceptance(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return b""


def append_case(path: Path, scenario: str, case_id: str = CASE_ID) -> bool:
    original = read_acceptance(path)
    if case_exists(original, scenario, case_id):
        return False

    newline = b"\r\n" if b"\r\n" in original else b"\n"
    trailing_breaks = original[len(original.rstrip(b"\r\n")):].count(b"\n")
    separator = newline * max(0, 2 - trailing_breaks) if original.removeprefix(b"\xef\xbb\xbf") else b""
    addition = scenario.encode("utf-8").replace(b"\n", newline)

    stream = NamedTemporaryFile(mode="wb", dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(original)
            stream.write(separator)
            stream.write(addition)
        if path.exists():
            shutil.copymode(path, temporary)
        current = read_acceptance(path)
        if current != original:
            if case_exists(current, scenario, case_id):
                return False
            raise OSError(f"{path.name} changed during the update. Run the spec stage again.")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return True



class CaseFile(NamedTuple):
    title: str
    expected: dict
    artifacts: dict[str, Path]
    steps: dict
    test_name: str
    document: dict


def read_case(path: Path) -> CaseFile:
    case = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)
    if not isinstance(case, dict):
        raise ValueError("Case file must contain one JSON object.")

    for field in ("case_id", "title", "test_fully_qualified_name"):
        value = case.get(field)
        if not isinstance(value, str) or not value.strip() or len(value.splitlines()) != 1 or value != value.strip():
            raise ValueError(f"{field} must be a non-empty single-line string without surrounding whitespace.")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", case["case_id"]):
        raise ValueError("case_id may only contain ASCII letters, digits, underscores and hyphens.")
    if not re.fullmatch(r"[^\W\d]\w*(?:\.[^\W\d]\w*)+", case["test_fully_qualified_name"]):
        raise ValueError("test_fully_qualified_name must be a dot-qualified test name.")

    schema = {
        "given": {"from_balance": int, "to_balance": int},
        "when": {"amount": int},
        "then": {"success": bool, "from_balance": int, "to_balance": int},
    }
    steps = {}
    for section, fields in schema.items():
        values = case.get(section)
        if not isinstance(values, dict) or values.keys() != fields.keys():
            raise ValueError(f"{section} must contain exactly {', '.join(fields)}.")
        for field, expected_type in fields.items():
            if type(values[field]) is not expected_type:
                raise ValueError(f"{section}.{field} must be {expected_type.__name__}.")
        steps[section] = values

    artifacts = case.get("artifacts")
    required_artifacts = {"acceptance_spec", "tests", "implementation"}
    if not isinstance(artifacts, dict) or not required_artifacts <= artifacts.keys():
        raise ValueError("artifacts must contain acceptance_spec, tests and implementation.")
    root = SOLUTION_ROOT.resolve()
    paths = {}
    for field, value in artifacts.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"artifacts.{field} must be a non-empty path.")
        resolved = (root / value).resolve()
        if resolved == root or not resolved.is_relative_to(root) or resolved.is_dir():
            raise ValueError(f"artifacts.{field} must resolve to a file path inside the solution root.")
        paths[field] = resolved

    expected = {
        "case_id": case["case_id"],
        **steps["given"],
        **steps["when"],
        "expected_success": steps["then"]["success"],
        "expected_from_balance": steps["then"]["from_balance"],
        "expected_to_balance": steps["then"]["to_balance"],
    }
    return CaseFile(case["title"], expected, paths, steps, case["test_fully_qualified_name"], case)


def case_prompt(case: CaseFile) -> str:
    acceptance_path = case.artifacts["acceptance_spec"].relative_to(SOLUTION_ROOT.resolve()).as_posix()
    context = json.dumps({
        "case_id": case.expected["case_id"],
        **case.steps,
        "artifacts": {"acceptance_spec": acceptance_path},
    }, ensure_ascii=False, indent=2)
    return (
        "請使用 $bank-transfer-workflow。當前階段為規格階段。\n"
        "依照 .agents/skills/bank-transfer-workflow/SKILL.md 的 SOP，只讀取對應的階段參考檔，"
        "並依其指引處理下方案例資料。\n"
        f"{context}"
    )


def run_case_file(path: Path) -> int:
    case_id = str(path)
    try:
        case_file = read_case(path)
        title, expected = case_file.title, case_file.expected
        acceptance_path = case_file.artifacts["acceptance_spec"]
        case_id = expected["case_id"]
        scenario = render_case(expected, title)
        if not case_exists(read_acceptance(acceptance_path), scenario, case_id):
            case = validate_spec(run_codex(case_prompt(case_file)), expected)
            acceptance_path.parent.mkdir(parents=True, exist_ok=True)
            append_case(acceptance_path, render_case(case, title), case_id)
    except (CodexRunError, OSError, ValueError, RuntimeError) as error:
        print(f"SPEC FAIL {case_id}\n{error}")
        return 1

    print(f"SPEC PASS {case_id}")
    return 0



def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the acceptance spec stage.")
    parser.add_argument("--case-file", type=Path, help="Path to a JSON case file.")
    args = parser.parse_args(argv)
    if args.case_file is not None:
        return run_case_file(args.case_file)

    try:
        exists = case_exists(ACCEPTANCE_PATH.read_bytes(), render_case(EXPECTED_CASE))
        if not exists:
            case = validate_spec(run_codex(PROMPT))
            exists = not append_case(ACCEPTANCE_PATH, render_case(case))
    except (CodexRunError, OSError, ValueError) as error:
        print(f"SPEC FAIL {CASE_ID}\n{error}")
        return 1

    if exists:
        print(f"{CASE_ID} 已存在。")
    print(f"SPEC PASS {CASE_ID}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
