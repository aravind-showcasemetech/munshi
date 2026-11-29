from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def pins(path: Path) -> set[str]:
    lines = (line.split("#")[0].strip() for line in path.read_text().splitlines())
    return {line for line in lines if line}


def test_the_agent_runtime_requirements_use_the_same_pins_as_the_server():
    agent = pins(ROOT / "munshi" / "requirements.txt")
    assert {"google-adk", "google-cloud-firestore", "python-dotenv"} <= {
        p.split("==")[0] for p in agent
    }
    assert agent <= pins(ROOT / "requirements.txt")


def test_deploy_settings_files_stay_out_of_git():
    ignored = (ROOT / ".gitignore").read_text().splitlines()
    assert ".env.*" in ignored and "!.env.example" in ignored
