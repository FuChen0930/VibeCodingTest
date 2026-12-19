import subprocess
import sys
from pathlib import Path


SOLUTION_ROOT = Path(__file__).resolve().parents[1]
CASE_ID = "BT-003"
TEST_PATH = SOLUTION_ROOT / "tests" / "BankTransfer.Tests" / "ZeroAmountTransferTests.cs"
TEST_NAME = "BankTransfer.Tests.ZeroAmountTransferTests.BT003_RejectsZeroAmountTransfer"


class StageError(RuntimeError):
    """A required Lab 03 stage did not succeed."""


def run_stage(script_name: str, *arguments: str) -> None:
    script = SOLUTION_ROOT / "scripts" / script_name
    result = subprocess.run(
        [sys.executable, str(script), *arguments], cwd=SOLUTION_ROOT, check=False
    )
    if result.returncode != 0:
        raise StageError(f"{script_name} exited with code {result.returncode}.")


def filtered_test_passes() -> bool:
    try:
        result = subprocess.run(
            [
                "dotnet", "test", "BankTransfer.sln", "--no-restore",
                "--filter", f"FullyQualifiedName={TEST_NAME}",
                "--", "RunConfiguration.TreatNoTestsAsError=true",
            ],
            cwd=SOLUTION_ROOT,
            check=False,
        )
    except OSError as error:
        reason = f"could not start the filtered test ({error})"
    else:
        if result.returncode == 0:
            return True
        reason = f"filtered test exited with code {result.returncode}"

    print(f"{CASE_ID} {reason}. Running the implementation stage.", flush=True)
    return False


def main() -> int:
    try:
        run_stage("run_spec_stage.py")
        if TEST_PATH.is_file() and filtered_test_passes():
            print(f"{CASE_ID} already GREEN", flush=True)
            run_stage("run_workflow.py", "--case", CASE_ID)
        else:
            run_stage("run_implementation_stage.py")
    except (StageError, OSError) as error:
        print(f"LAB 03 FAIL {CASE_ID}\n{error}")
        return 1

    print(f"LAB 03 PASS {CASE_ID}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
