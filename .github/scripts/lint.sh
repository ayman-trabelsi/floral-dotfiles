#!/usr/bin/env bash
# Lint tracked shell scripts and byte-compile tracked Python, found by extension or shebang.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)" || exit 1
shell=() python=()
while IFS= read -r f; do
  [[ -f $f && ! -L $f ]] || continue
  first=$(head -c 128 -- "$f" 2>/dev/null | tr -d '\0' | head -n1)
  case $f in
    *.py) python+=("$f"); continue ;;
    *.sh) shell+=("$f"); continue ;;
  esac
  if [[ $first =~ ^#!.*[/\ ](ba)?sh([[:space:]]|$) ]]; then shell+=("$f")
  elif [[ $first =~ ^#!.*python ]]; then python+=("$f"); fi
done < <(git ls-files)

fail=0
echo "shellcheck: ${#shell[@]} scripts"
shellcheck --severity=warning -- "${shell[@]}" || fail=1
echo "py_compile: ${#python[@]} files"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
# Compile into a temp prefix so the checkout gets no __pycache__ dirs.
PYTHONPYCACHEPREFIX=$tmp python3 -m py_compile "${python[@]}" || fail=1
exit $fail
