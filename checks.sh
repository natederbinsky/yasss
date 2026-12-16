intro () {
    echo "===================="
    echo ""
    echo ">> $@"
    echo ""
    "$@"
}

afterword() {
    echo ""
    echo "===================="
    echo ""
    echo ""
}

success_or_die () {
    intro $@

    if [ $? -ne 0 ]; then
        afterword
        exit 1
    fi

    afterword
}

#####

success_or_die mypy src
success_or_die pylint src
success_or_die ruff check src
success_or_die black --check src

success_or_die validate-pyproject pyproject.toml

afterword
