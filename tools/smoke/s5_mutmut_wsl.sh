set -e
D=$(mktemp -d ~/mt4plc_s5_XXXX); trap "cd ~; rm -rf $D" EXIT
cd $D
echo "dir=$D"
uv --version
mkdir -p toy/src/toy toy/tests
cd toy
cat > pyproject.toml <<'EOT'
[project]
name = "toy"
version = "0.0.1"
requires-python = ">=3.12"
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
[tool.hatch.build.targets.wheel]
packages = ["src/toy"]
[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
[tool.mutmut]
source_paths = ["src/toy"]
pytest_add_cli_args_test_selection = ["tests"]
EOT
touch src/toy/__init__.py
cat > src/toy/calc.py <<'EOT'
def add(a: int, b: int) -> int:
    return a + b


def is_adult(age: int) -> bool:
    return age >= 18


def sign(x: int) -> int:
    return 1 if x > 0 else 0
EOT
cat > tests/test_calc.py <<'EOT'
from toy.calc import add, is_adult, sign


def test_add():
    assert add(2, 3) == 5


def test_is_adult():
    assert is_adult(18)
    assert not is_adult(17)


def test_sign():
    assert sign(5) == 1  # deliberately weak: leaves a survivor
EOT
uv venv --python 3.12 -q
uv pip install -q mutmut pytest -e . 
.venv/bin/mutmut --version || uv pip list | grep -i mutmut
time .venv/bin/mutmut run 2>&1 | tail -20
echo "--- results"; .venv/bin/mutmut results || true; echo "--- show"; .venv/bin/mutmut show toy.calc.x_sign__mutmut_1 || true
echo "cleanup $D"
cd ~ && rm -rf "$D"
