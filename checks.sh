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

success_or_die mypy src tests
success_or_die pylint src tests
success_or_die ruff check src tests
success_or_die black --check src tests

success_or_die coverage run -m unittest discover -s tests -t .
success_or_die coverage report

success_or_die validate-pyproject pyproject.toml

afterword
