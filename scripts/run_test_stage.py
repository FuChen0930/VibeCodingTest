import argparse
import json
import re
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from xml.etree import ElementTree

if __package__:
    from .codex_runner import SOLUTION_ROOT, CodexRunError, run_codex
    from .run_spec_stage import EXPECTED_CASE, CaseFile, read_case, unique_object
else:
    from codex_runner import SOLUTION_ROOT, CodexRunError, run_codex
    from run_spec_stage import EXPECTED_CASE, CaseFile, read_case, unique_object


CASE_ID = "BT-003"
TEST_CLASS = "BankTransfer.Tests.ZeroAmountTransferTests"
TEST_METHOD = "BT003_RejectsZeroAmountTransfer"
TEST_NAME = f"{TEST_CLASS}.{TEST_METHOD}"
TEST_PATH = SOLUTION_ROOT / "tests" / "BankTransfer.Tests" / "ZeroAmountTransferTests.cs"
PROMPT = (
    "請讀取 docs/acceptance.md 的 BT-003、src/BankTransfer.Core/TransferService.cs，"
    "以及 tests/BankTransfer.Tests 中現有的 xUnit 測試。\n"
    "為 BT-003 產生一個 xUnit 測試，使用 namespace BankTransfer.Tests、"
    f"類別 ZeroAmountTransferTests 與 [Fact] 方法 {TEST_METHOD}。\n"
    "用 var result 接收 TransferService.Transfer(100m, 200m, 0m) 的結果。"
    "先執行 Assert.False(result.Success)，再用 Assert.Equal 檢查 "
    "result.FromBalance 為 100m、result.ToBalance 為 200m。\n"
    "最終只回覆一個 JSON 物件，包含 case_id 與 source。"
    "case_id 為 BT-003，source 為完整 C# 原始碼字串，省略 Markdown 圍欄與說明。"
)
EXPECTED_FAILURE = re.compile(r"Assert\.False\(\) Failure\s+Expected:\s*False\s+Actual:\s*True")


def case_prompt(case: CaseFile) -> str:
    context = json.dumps({
        "case_id": case.expected["case_id"],
        "test_fully_qualified_name": case.test_name,
        "artifacts": {
            name: case.artifacts[name].relative_to(SOLUTION_ROOT.resolve()).as_posix()
            for name in ("acceptance_spec", "tests", "implementation")
        },
        **case.steps,
    }, ensure_ascii=False, indent=2)
    return (
        "請使用 $bank-transfer-workflow。當前階段為測試階段。\n"
        "依照 .agents/skills/bank-transfer-workflow/SKILL.md 的 SOP，只讀取對應的階段參考檔，"
        "並依其指引處理下方案例資料。\n"
        f"{context}"
    )


def validate_source(source: str, test_name: str, expected: dict) -> None:
    test_class, method = test_name.rsplit(".", 1)
    namespace, _, class_name = test_class.rpartition(".")
    namespace_start = rf"namespace \s+ {re.escape(namespace)} \s* (?: ; | (?P<block>\{{) ) \s*" if namespace else ""
    namespace_end = r"(?(block) \} ) \s*" if namespace else ""
    success_assertion = "True" if expected["expected_success"] else "False"
    pattern = rf"""
    (?: using \s+ (?: BankTransfer\.Core | Xunit ) \s* ; \s* )*
    {namespace_start}
    public \s+ (?: sealed \s+ )? class \s+ {re.escape(class_name)} \s* \{{ \s*
    \[ \s* Fact \s* \] \s*
    public \s+ void \s+ {re.escape(method)} \s* \( \s* \) \s* \{{ \s*
    var \s+ result \s* = \s* (?: BankTransfer\.Core\. )? TransferService \. Transfer
        \s* \( \s* {expected['from_balance']}[mM] \s* , \s* {expected['to_balance']}[mM] \s* ,
        \s* {expected['amount']}[mM] \s* \) \s* ; \s*
    Assert\.{success_assertion} \s* \( \s* result\.Success \s* \) \s* ; \s*
    Assert\.Equal \s* \( \s* {expected['expected_from_balance']}[mM] \s* , \s* result\.FromBalance \s* \) \s* ; \s*
    Assert\.Equal \s* \( \s* {expected['expected_to_balance']}[mM] \s* , \s* result\.ToBalance \s* \) \s* ; \s*
    \}} \s* \}} \s* {namespace_end}
    """
    without_comments = re.sub(r"//[^\r\n]*|/\*[\s\S]*?\*/", " ", source).strip()
    if not re.fullmatch(pattern, without_comments, re.VERBOSE):
        raise ValueError(f"Source does not match the required {test_name} test and assertion order.")


def ensure_test_file(test_path: Path, test_name: str, expected: dict, prompt: str) -> None:
    try:
        existing = test_path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        existing = None
    if existing is not None:
        validate_source(existing, test_name, expected)
        return

    try:
        answer = json.loads(run_codex(prompt), object_pairs_hook=unique_object)
    except json.JSONDecodeError as error:
        raise ValueError(f"Test Agent returned invalid JSON ({error}).") from error
    if not isinstance(answer, dict) or answer.keys() != {"case_id", "source"}:
        raise ValueError("Test Agent must return an object with case_id and source.")
    case_id = expected["case_id"]
    if answer["case_id"] != case_id:
        raise ValueError(f"Expected case_id {case_id}, got {answer['case_id']!r}.")
    source = answer["source"]
    if not isinstance(source, str):
        raise ValueError("Test Agent source must be a C# string.")
    validate_source(source, test_name, expected)
    test_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with test_path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(source.strip() + "\n")
    except FileExistsError:
        validate_source(test_path.read_text(encoding="utf-8-sig"), test_name, expected)


def verify_red(trx_path: Path, test_name: str) -> None:
    test_class, test_method = test_name.rsplit(".", 1)
    root = ElementTree.parse(trx_path).getroot()
    if root.tag.rsplit("}", 1)[-1] != "TestRun":
        raise ValueError("TRX does not contain a TestRun.")
    results = root.findall("./{*}Results/{*}UnitTestResult")
    if len(results) != 1:
        raise ValueError(f"Expected one test result for {test_name}, found {len(results)}.")
    result = results[0]

    test_id = result.get("testId")
    definitions = root.findall("./{*}TestDefinitions/{*}UnitTest")
    matching = [test for test in definitions if test_id and test.get("id") == test_id]
    method = matching[0].find("{*}TestMethod") if len(matching) == 1 else None
    if (
        result.get("testName") != test_name
        or method is None
        or method.get("className") != test_class
        or method.get("name") != test_method
    ):
        raise ValueError(f"TRX result does not identify the requested test {test_name}.")

    outcome = result.get("outcome")
    if outcome != "Failed":
        raise ValueError(f"{test_name} outcome was {outcome!r}, expected 'Failed'.")
    counters = root.find("./{*}ResultSummary/{*}Counters")
    if counters is None or any(counters.get(key) != "1" for key in ("total", "executed", "failed")):
        raise ValueError("TRX counters do not confirm exactly one executed and failed test.")

    error_info = result.find("./{*}Output/{*}ErrorInfo/{*}Message")
    message = "" if error_info is None else "".join(error_info.itertext()).strip()
    if not EXPECTED_FAILURE.fullmatch(message):
        raise ValueError(f"Expected Assert.False() with Expected: False and Actual: True. TRX message was {message!r}.")


def save_report(trx_path: Path, report_path: Path) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(mode="wb", dir=report_path.parent, delete=False)
    temporary_path = Path(stream.name)
    try:
        with stream:
            stream.write(trx_path.read_bytes())
        temporary_path.replace(report_path)
    finally:
        temporary_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the test stage and verify RED.")
    parser.add_argument("--case-file", type=Path, help="Path to a JSON case file.")
    args = parser.parse_args(argv)

    case_id = CASE_ID if args.case_file is None else str(args.case_file)
    try:
        test_path, test_name, expected, prompt = TEST_PATH, TEST_NAME, EXPECTED_CASE, PROMPT
        if args.case_file is not None:
            case = read_case(args.case_file)
            expected = case.expected
            case_id = expected["case_id"]
            test_path = case.artifacts["tests"]
            test_name = case.test_name
            prompt = case_prompt(case)
        ensure_test_file(test_path, test_name, expected, prompt)

        trx_filename = f"{case_id.lower()}-red.trx"
        with TemporaryDirectory(prefix=f"{case_id.lower()}-red-") as results_directory:
            result = subprocess.run(
                [
                    "dotnet", "test", "BankTransfer.sln", "--no-restore",
                    "--filter", f"FullyQualifiedName={test_name}",
                    "--logger", f"trx;LogFileName={trx_filename}",
                    "--results-directory", results_directory,
                ],
                cwd=SOLUTION_ROOT,
                check=False,
            )
            trx_path = Path(results_directory) / trx_filename
            if not trx_path.is_file():
                raise ValueError(f"dotnet test exited with code {result.returncode} without producing {trx_filename}.")
            verify_red(trx_path, test_name)
            if result.returncode != 1:
                raise ValueError(f"dotnet test exited with code {result.returncode}, expected 1 for a failed test.")
            save_report(trx_path, SOLUTION_ROOT / "workflow" / f"{case_id}-red.trx")
    except (CodexRunError, OSError, ValueError, ElementTree.ParseError) as error:
        print(f"RED NOT CONFIRMED {case_id}\n{error}")
        return 1

    print(f"RED CONFIRMED {case_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
