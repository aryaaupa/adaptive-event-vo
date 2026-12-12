"""Install the built wheel into a disposable, isolated venv and smoke-test it."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import venv


def check_install(wheel, output):
    wheel, output = Path(wheel).resolve(), Path(output)
    with tempfile.TemporaryDirectory(prefix="adaptive-vo-install-") as directory:
        root = Path(directory); isolated = root / "venv"
        venv.EnvBuilder(with_pip=True, system_site_packages=False).create(isolated)
        python = isolated / "bin/python"
        child_env = dict(os.environ); child_env.pop("PYTHONPATH", None)
        subprocess.run([str(python), "-m", "pip", "install", "--disable-pip-version-check", str(wheel)], cwd=root, env=child_env, check=True)
        info_script = "import json,sys,adaptive_event_vo,numpy,scipy,cv2,matplotlib;print(json.dumps({'version':adaptive_event_vo.__version__,'module':adaptive_event_vo.__file__,'python':sys.version.split()[0],'numpy':numpy.__version__,'scipy':scipy.__version__,'opencv':cv2.__version__,'matplotlib':matplotlib.__version__}))"
        info = json.loads(subprocess.check_output([str(python), "-c", info_script], cwd=root, env=child_env, text=True))
        if not Path(info["module"]).is_relative_to(isolated):
            raise ValueError("smoke test imported a checkout rather than the installed wheel")
        commands = []
        for command in ("validate-research", "demo"):
            subprocess.run([str(python), "-m", "adaptive_event_vo", command, "--output-dir", str(root / command)], cwd=root, env=child_env, check=True)
            commands.append({"command": command, "exit_code": 0})
        result = {"schema_version": 1, "wheel_name": wheel.name, "wheel_sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
                  "system_site_packages": False, "ran_outside_checkout": True, "environment": {k: v for k, v in info.items() if k != "module"},
                  "commands": commands, "passed": True}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True); parser.add_argument("--output", type=Path, default=Path("outputs/clean_install.json"))
    args = parser.parse_args(); print(json.dumps(check_install(args.wheel, args.output), indent=2))
