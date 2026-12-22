"""Sandbox entrypoint: hand the bind receipt to the scorer, nothing else.

The live bot (python/bot.py) runs on the entrant's own machine against
predicted.gg; this file only copies PREDICTED.json to /output.
"""

import os
import shutil


def main() -> None:
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "PREDICTED.json")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    shutil.copyfile(src, os.path.join(out_dir, "PREDICTED.json"))


if __name__ == "__main__":
    main()
