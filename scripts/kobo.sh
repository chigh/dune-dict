#!/usr/bin/env bash

# Modify these variables for your environment
REPO_DIR="${HOME}/src/dune-dict"
OUT_DIR="${REPO_DIR}/dist"
TAGGED="${OUT_DIR}/dune-tagged.txt"
VENV_DIR="${HOME}/.venv/kobo"

# INPUT="${REPO_DIR}/dune-dict.txt"     # Default = dune-dict.txt
INPUT="${REPO_DIR}/dune-dict-mod.txt"   # I made some minor modifications for
                                        #   myself. So, that is my starting
                                        #   point.

[[ -d "$OUT_DIR" ]] || mkdir -p "${OUT_DIR}"

cd "${REPO_DIR}"  || { 
    printf '%s\n' "error: unable to chage to repo directory"
    exit 1; 
}

if [[ $(type -P python3) != "${VENV_DIR}/bin/python3" ]]; then
    . "${VENV_DIR}/bin/activate"
fi

# Tag each line, stating "Dune glossary". 
awk -F'\t' 'BEGIN{OFS="\t"} {print $1, $2 "<p><i>Dune glossary</i></p>"}' \
    "${INPUT}" > "${TAGGED}"

# Build the dictionary zip file from the tagged source file
pyglossary "${TAGGED}" "${OUT_DIR}/dicthtml-du.zip" \
    --read-format=Tabfile --write-format=Kobo
