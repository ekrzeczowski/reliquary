import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "reliquary"))
import importlib.util, pathlib

def load(name):
    p = pathlib.Path(__file__).parent.parent / "reliquary" / name
    spec = importlib.util.spec_from_file_location(name.replace(".py", ""), p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

emb = load("embed.py")
mem = load("memory.py")

def test_chunk_text_splits_and_caps():
    txt = "\n\n".join("para %d %s" % (i, "x" * 50) for i in range(40))
    chunks = emb.chunk_text(txt)
    assert 1 <= len(chunks) <= emb.MAXC
    assert all(len(c) >= 60 for c in chunks)

def test_chunk_text_strips_wikilinks():
    out = emb.chunk_text(
        "See [[Some Note|alias]] and ![[image.png]] here in the long paragraph about vault structure and memory lanes and their construction\n\n" + "y" * 200)
    assert "Some Note" in out[0]
    assert "image.png" not in out[0]
    assert "[[" not in out[0]

def test_parse_llm_json_tolerates_fences():
    raw = '```json\n{"relationships": [{"a": "A", "b": "B"}], "patterns": []}\n```'
    data = mem._parse_llm_json(raw)
    assert data["relationships"][0]["a"] == "A"

def test_already_linked_detects_existing():
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
        fh.write("note body\n\n## Related threads\n- [[Target Note]] — extends\n")
        p = fh.name
    assert mem._already_linked(p, "Target Note") is True
    assert mem._already_linked(p, "Unlinked Note") is False
    os.unlink(p)

def test_env_overrides_paths():
    os.environ["RELIQUARY_VAULT"] = "/tmp/example-vault"
    os.environ["RELIQUARY_DATA"] = "/tmp/example-data"
    try:
        idx = load("index.py")
        assert idx.VAULT == "/tmp/example-vault"
        assert idx.DATA == "/tmp/example-data"
        assert idx.INDEX == "/tmp/example-data/index.json"
    finally:
        os.environ.pop("RELIQUARY_VAULT", None)
        os.environ.pop("RELIQUARY_DATA", None)
