"""Run with Python 3, PyYAML and Helm 3 from the repository root."""

import shutil
import subprocess
import tempfile
from pathlib import Path

import yaml


def render(*args, chart="charts/shenyu"):
    return subprocess.run(
        ["helm", "template", "sy", str(chart), *args],
        capture_output=True, text=True, check=True,
    ).stdout


def deployments(manifest):
    return {
        obj["metadata"]["name"]: obj["spec"]["template"]["spec"]
        for obj in yaml.safe_load_all(manifest)
        if obj and obj["kind"] == "Deployment"
    }


def check(manifest, readonly, admin_limit="256Mi", bootstrap_limit="256Mi"):
    pods = deployments(manifest)
    assert len(pods) == 2
    for pod in pods.values():
        container = pod["containers"][0]
        admin = container["name"] == "shenyu-admin"
        if admin:
            assert container["imagePullPolicy"] == ("IfNotPresent" if readonly else "Always")
        else:
            assert "imagePullPolicy" not in container
        volumes = {v["name"]: v for v in pod["volumes"]}
        mounts = {m["mountPath"]: m["name"] for m in container["volumeMounts"]}
        env = {e["name"]: e.get("valueFrom") for e in container["env"]}
        if not readonly:
            assert "securityContext" not in container
            assert "tmp" not in volumes and "/tmp" not in mounts
            assert not any(env.values())
            continue
        assert container["securityContext"]["readOnlyRootFilesystem"] is True
        limit = admin_limit if admin else bootstrap_limit
        assert volumes[mounts["/tmp"]]["emptyDir"]["sizeLimit"] == limit
        assert env["SHENYU_SYNC_WEBSOCKET_TOKEN"] == {
            "secretKeyRef": {"name": "shenyu-sync", "key": "token"}}
        if admin:
            assert env["SHENYU_JWT_SECRETKEY"] == {
                "secretKeyRef": {"name": "shenyu-admin", "key": "signing-key"}}
        else:
            assert "SHENYU_JWT_SECRETKEY" not in env
        for init in pod.get("initContainers", []):
            assert all(m["name"] != "tmp" for m in init["volumeMounts"])


def check_upgrade(chart):
    # --reuse-values takes defaults from the installed chart. Remove the new
    # defaults from a copy, since -f alone would still merge in the new keys.
    shutil.copytree("charts/shenyu", chart)
    path = chart / "values.yaml"
    values = yaml.safe_load(path.read_text())
    for component in ("admin", "bootstrap"):
        for key in ("securityContext", "tmpSizeLimit", "imagePullPolicy"):
            values[component].pop(key)
    values["admin"].pop("jwtSecret")
    values.pop("syncTokenSecret")
    path.write_text(yaml.safe_dump(values))

    def upgrade(*args):
        return render("--is-upgrade", *args, chart=chart)

    check(upgrade(), False)
    example = ("-f", "test/readonly.yaml")
    check(upgrade(*example), True)
    limits = "admin.tmpSizeLimit=64Mi,bootstrap.tmpSizeLimit=128Mi"
    check(upgrade(*example, "--set", limits), True,
          admin_limit="64Mi", bootstrap_limit="128Mi")
    for component in ("admin", "bootstrap"):
        key = component + ".tmpSizeLimit"
        try:
            upgrade(*example, "--set-string", key + "=")
        except subprocess.CalledProcessError as err:
            assert key + " is required" in err.stderr, err.stderr
        else:
            raise AssertionError(key + " accepted an empty limit")
    print("0.6.3 defaults, read-only upgrade, overrides and empty limits OK")


if __name__ == "__main__":
    check(render(), False)
    for db in ("h2", "mysql", "pg", "oracle"):
        settings = f"dataSource.active={db},dataSource.{db}.ip=127.0.0.1,dataSource.{db}.password=test"
        check(render("-f", "test/readonly.yaml", "--set", settings), True)
        print(db, "OK")
    for ref in ("admin.jwtSecret", "syncTokenSecret"):
        try:
            render("--set", ref + ".name=incomplete")
        except subprocess.CalledProcessError as err:
            assert ref + ".key is required" in err.stderr
        else:
            raise AssertionError(ref + " accepted a missing key")
        print(ref, "rejects missing key")
    with tempfile.TemporaryDirectory() as directory:
        check_upgrade(Path(directory) / "shenyu")
