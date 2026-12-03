from kt import phet_simulations


def test_simulation_is_available_only_when_complete_local_build_exists(tmp_path, monkeypatch):
    root = tmp_path / "simulations-html"
    entry = root / "simulations" / "masses-and-springs" / "index.html"
    license_file = root / "simulations" / "masses-and-springs" / "software-agreement.htm"
    entry.parent.mkdir(parents=True)
    entry.write_text("<html>simulation</html>", encoding="utf-8")
    license_file.write_text("license", encoding="utf-8")
    monkeypatch.setattr(phet_simulations, "HTML_ROOT", root.resolve())

    assert phet_simulations.available_simulations()[0]["id"] == "masses-and-springs"
    block = phet_simulations.clean_simulation_block({"sim_id": "masses-and-springs", "task": "观察弹簧"})
    assert block["src"] == "/phet/simulations/masses-and-springs/index.html?locale=zh-cn"
    assert phet_simulations.clean_simulation_block({"sim_id": "unlisted"}) is None


def test_physics_build_assets_cannot_escape_simulation_root(tmp_path, monkeypatch):
    root = tmp_path / "simulations-html"
    root.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    monkeypatch.setattr(phet_simulations, "HTML_ROOT", root.resolve())

    assert phet_simulations.resolve_asset("../secret.txt") is None
    assert phet_simulations.resolve_asset("missing.js") is None


def test_matching_lesson_includes_experiment_even_when_model_omits_it(tmp_path, monkeypatch):
    from kt.lesson_gen import _clean_lesson
    from kt.runtime import _compact_lesson
    root = tmp_path / "html"
    entry = root / "simulations/masses-and-springs/index.html"
    entry.parent.mkdir(parents=True)
    entry.write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr(phet_simulations, "HTML_ROOT", root.resolve())
    raw = {"pages": [{"title": "观察弹簧", "blocks": [{"type": "paragraph", "text": "观察伸长量"}]}]}
    lesson = _clean_lesson(raw, "力学", "弹力", "spring")
    sim = lesson["pages"][0]["blocks"][-1]
    assert sim["type"] == "simulation"
    assert sim["sim_id"] == "masses-and-springs"
    assert sim["task"]
    assert _compact_lesson(lesson)["pages"][0]["blocks"][-1]["sim_id"] == sim["sim_id"]
    phet_simulations.ensure_simulation(lesson["pages"], "弹力")
    assert sum(b["type"] == "simulation" for b in lesson["pages"][0]["blocks"]) == 1
    unrelated = _clean_lesson(raw, "光学", "光的折射", "refraction")
    assert all(b["type"] != "simulation" for b in unrelated["pages"][0]["blocks"])
    monkeypatch.setattr(phet_simulations, "HTML_ROOT", tmp_path / "missing")
    unavailable = _clean_lesson(raw, "力学", "弹力", "spring")
    assert all(b["type"] != "simulation" for b in unavailable["pages"][0]["blocks"])


def test_legacy_energy_entry_uses_local_source_loader_and_removes_tracking(tmp_path):
    from kt.phet_local import adapt_asset
    path = tmp_path / 'energy-skate-park' / 'index.html'
    path.parent.mkdir()
    path.write_text('''<html><body>
<script src="../../contrib/require-2.1.2.js"></script>
<script type="text/javascript" src="dist/release/require.js"></script>
<script src="../../common/phetcommon/js/analytics/google-analytics.js"></script>
</body></html>''', encoding='utf-8')
    text, mime = adapt_asset(path)
    assert 'data-main="js/config.js"' in text
    assert 'dist/release' not in text
    assert 'google-analytics' not in text
    assert mime == 'text/html'


def test_local_spring_labels_are_translated_without_changing_model(tmp_path):
    from kt.phet_local import adapt_asset
    path = tmp_path / 'index.html'
    path.write_text('<html><body><text>Show Help</text><text>KE</text></body></html>', encoding='utf-8')
    text, _ = adapt_asset(path)
    assert '>显示帮助<' in text and '>动能<' in text
    assert '/lab-zh.js' in text


