"""Test de fumée du LLM configuré dans .env.

Usage :  python -m aitest.llm.hello
"""

import sys

from aitest.llm.factory import create_llm


def main() -> int:
    try:
        llm = create_llm(run_id="hello")
    except ValueError as exc:
        print(exc)
        return 1

    response = llm.complete("Réponds uniquement par le mot : OK", max_tokens=50)
    print(f"{llm.name}/{llm.model} -> {response.text}")
    print(f"tokens : {response.input_tokens} entrée, {response.output_tokens} sortie")
    return 0


if __name__ == "__main__":
    sys.exit(main())