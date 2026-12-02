import argparse
import json
from pathlib import Path

from .pipeline import DEFAULT_CORPUS, Pipeline, collect


def main():
    parser = argparse.ArgumentParser(description="Busca trechos de legislação brasileira.")
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("pergunta")
    args = parser.parse_args()
    try:
        result = Pipeline(collect(args.corpus)).answer(args.pergunta)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
