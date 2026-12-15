from app.engine.gitdiff import parse_name_status, parse_unified_diff

DIFF = """diff --git a/services/user_service/openapi.yaml b/services/user_service/openapi.yaml
index 1111111..2222222 100644
--- a/services/user_service/openapi.yaml
+++ b/services/user_service/openapi.yaml
@@ -42,7 +42,7 @@ components:
-      required: [user_id, name, email]
+      required: [id, name, email]
       properties:
-        user_id:
+        id:
diff --git a/docs/new.md b/docs/new.md
new file mode 100644
index 0000000..3333333
--- /dev/null
+++ b/docs/new.md
@@ -0,0 +1,2 @@
+hello
+world
diff --git a/old.txt b/old.txt
deleted file mode 100644
--- a/old.txt
+++ /dev/null
@@ -1 +0,0 @@
-bye
diff --git a/a/x.py b/a/y.py
similarity index 90%
rename from a/x.py
rename to a/y.py
"""


def test_unified_diff_statuses_and_counts():
    files = {f.path: f for f in parse_unified_diff(DIFF)}
    spec = files["services/user_service/openapi.yaml"]
    assert spec.status == "modified" and spec.additions == 2 and spec.deletions == 2
    assert files["docs/new.md"].status == "added" and files["docs/new.md"].additions == 2
    assert files["old.txt"].status == "deleted"
    assert files["a/y.py"].status == "renamed" and files["a/y.py"].old_path == "a/x.py"


def test_plain_diff_u_without_git_header():
    text = "--- a/f.txt\t2024\n+++ b/f.txt\t2024\n@@ -1 +1 @@\n-a\n+b\n"
    files = parse_unified_diff(text)
    assert [(f.path, f.status, f.additions, f.deletions) for f in files] == [("f.txt", "modified", 1, 1)]


def test_name_status():
    out = parse_name_status("M\tsrc/a.py\nA\tsrc/b.py\nD\tsrc/c.py\nR087\told/d.py\tnew/d.py\n")
    assert [(f.path, f.status, f.old_path) for f in out] == [
        ("src/a.py", "modified", None), ("src/b.py", "added", None), ("src/c.py", "deleted", None), ("new/d.py", "renamed", "old/d.py")]
