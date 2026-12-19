import argparse
import re
import subprocess
from pathlib import Path


def case_id(value: str) -> str:
    if re.fullmatch(r"BT-[0-9]{3}", value) is None:
        raise argparse.ArgumentTypeError("expected BT- followed by three digits")
    return value


def run_quality_gate(test_filter: str) -> int:
    solution_root = Path(__file__).resolve().parents[1]
    test_command = ["dotnet", "test", "BankTransfer.sln", "--no-restore"]
    run_settings = ["--", "RunConfiguration.TreatNoTestsAsError=true"]
    commands = (
        [*test_command, "--filter", test_filter, *run_settings],
        [*test_command, *run_settings],
    )

    for command in commands:
        result = subprocess.run(command, cwd=solution_root, check=False)
        if result.returncode != 0:
            print("FAIL")
            return result.returncode

    print("PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the BankTransfer quality gate.")
    parser.add_argument("--case", type=case_id, default="BT-001", help="case ID (default: BT-001)")
    arguments = parser.parse_args()
    test_name = arguments.case.replace("-", "")
    return run_quality_gate(f"FullyQualifiedName~{test_name}")


if __name__ == "__main__":
    raise SystemExit(main())
