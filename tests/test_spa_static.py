"""The SPA catch-all must never serve a file from outside the static dir."""

from app.main import _safe_static_file


def _tree(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("spa")
    (static / "favicon.ico").write_text("ico")
    (tmp_path / "secret.txt").write_text("secret")
    return static


def test_file_inside_static_dir_is_served(tmp_path):
    static = _tree(tmp_path)
    assert _safe_static_file(static, "favicon.ico") == (static / "favicon.ico").resolve()


def test_dotdot_traversal_is_refused(tmp_path):
    static = _tree(tmp_path)
    assert _safe_static_file(static, "../secret.txt") is None
    assert _safe_static_file(static, "a/../../secret.txt") is None


def test_absolute_path_is_refused(tmp_path):
    static = _tree(tmp_path)
    assert _safe_static_file(static, str(tmp_path / "secret.txt")) is None


def test_symlink_out_of_static_dir_is_refused(tmp_path):
    static = _tree(tmp_path)
    (static / "link").symlink_to(tmp_path / "secret.txt")
    assert _safe_static_file(static, "link") is None


def test_empty_directory_and_null_byte_fall_back(tmp_path):
    static = _tree(tmp_path)
    assert _safe_static_file(static, "") is None
    assert _safe_static_file(static, "nope") is None
    assert _safe_static_file(static, "favicon.ico\x00") is None
