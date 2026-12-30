"""The models are rendered once per run, several at a time and never more than the jobs allow."""

from hwcheck import cad, runner

# Stand-in for OpenSCAD: notes how many renders run at the same time, then writes a cube.
STUB_OPENSCAD = """
    import os
    import sys
    import time
    from pathlib import Path

    import trimesh

    args = sys.argv[1:]
    out, model = Path(args[args.index("-o") + 1]), Path(args[-1])
    marks = model.parent.parent / "running"
    marks.mkdir(exist_ok=True)
    mine = marks / f"{os.getpid()}.run"
    mine.write_text("x")
    time.sleep(0.8)
    (model.parent.parent / "seen").mkdir(exist_ok=True)
    (model.parent.parent / "seen" / f"{model.stem}-{os.getpid()}").write_text(str(len(list(marks.glob("*.run")))))
    mine.unlink()
    trimesh.creation.box(extents=(20, 20, 20)).export(out)
"""
EXPECT = """
    material: test
    density_g_cm3: 1.25
    process: bought
    tolerance_mm: 0.5
    expect:
      watertight: true
      bodies: 1
      enclosed_voids: 0
      bounding_box_mm: [20.0, 20.0, 20.0]
      mass_g: [9.5, 10.5]
    bom: {waived: test part}
"""
NAMES = ("a", "b", "c", "d", "e")


def repo(make_repo):
    files = {}
    for name in NAMES:
        files[f"cad/parts/{name}.scad"] = "cube(20, center = true);\n"
        files[f"cad/parts/{name}.expect.yaml"] = EXPECT
    return make_repo(files)


def seen(root) -> dict[str, list[int]]:
    """``{model: [how many renders ran while it rendered, per render]}``."""
    found: dict[str, list[int]] = {}
    for note in (root / "cad/seen").iterdir():
        found.setdefault(note.name.split("-")[0], []).append(int(note.read_text()))
    return found


def test_every_model_is_rendered_once_and_several_at_a_time(make_repo, context, stub_tool):
    root = repo(make_repo)
    ctx = context(
        root, openscad=stub_tool("openscad", STUB_OPENSCAD)
    )  # the self-tests run with 2 jobs
    outcomes = runner.run([c for c in cad.collect(root) if c.id.endswith("::bodies")], ctx, {})
    assert [o.status for o in outcomes] == [runner.PASS] * len(NAMES), [o.detail for o in outcomes]
    counts = seen(root)
    assert sorted(counts) == list(NAMES) and all(len(renders) == 1 for renders in counts.values())
    together = [renders[0] for renders in counts.values()]
    assert max(together) == 2, (
        "two renders at a time with two jobs: no more, and not one after the other"
    )


def test_never_more_than_four_renders_run_at_once(make_repo, context, stub_tool):
    root = repo(make_repo)
    ctx = context(root, openscad=stub_tool("openscad", STUB_OPENSCAD))
    ctx.jobs = 16  # asked for more than the gate allows
    cad.render_all(ctx, cad.scad_models(root))
    assert max(renders[0] for renders in seen(root).values()) <= 4


def test_with_a_selection_only_the_model_asked_for_is_rendered(make_repo, context, stub_tool):
    root = repo(make_repo)
    ctx = context(root, openscad=stub_tool("openscad", STUB_OPENSCAD))
    ctx.render_ahead = False  # what the command line sets with -k
    case = next(c for c in cad.collect(root) if c.id == "cad/parts/c.scad::bodies")
    assert runner.evaluate(case, ctx, {}).status == runner.PASS
    assert sorted(seen(root)) == ["c"]
